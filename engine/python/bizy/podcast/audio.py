"""Concurrent cached TTS rendering and natural-rhythm MP3 mastering via FFmpeg."""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import subprocess
import wave
from array import array
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from bizy.core.config import BizyConfig
from bizy.core.openrouter import PCM_BYTES_PER_SEC, PCM_RATE, OpenRouter

MAX_CHUNK_CHARS = 850
GAP_CHUNK = 0.11
GAP_BREAK = 0.28
SPONSOR_STYLE = "warm, upbeat, friendly sponsor read"

SFX_SOURCES = {
    "intro": (1151, "Intro sting"),
    "bed": (2674, "Soft bed under sponsor"),
    "whoosh": (1490, "Fast whoosh transition"),
    "break": (166, "Subtle transition sweep"),
    "outro": (2628, "Closing sting"),
}
SFX_LEVEL = {"intro": -22, "whoosh": -27, "break": -31, "outro": -24}
BED_UNDER_SPEECH = 17


def split_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?؟؛…])\s+", text)
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > limit:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    return chunks


def _key(*parts: str) -> str:
    return hashlib.sha1("\x1f".join(parts).encode()).hexdigest()[:16]


def apply_pronounce(text: str, rules: dict[str, str]) -> str:
    for written, spoken in rules.items():
        text = text.replace(written, spoken)
    return text


def plan_jobs(episodes: list[dict], cfg: BizyConfig) -> list[dict]:
    jobs: list[dict] = []
    sponsor = cfg.sponsor.strip()
    for ep in episodes:
        opening = ep.get("intro_end") or 0
        turns = list(enumerate(ep["turns"]))
        if sponsor:
            turns.insert(0, (-1, {"speaker": "guide", "text": sponsor, "style": SPONSOR_STYLE, "pause_after": 0.3}))
        for ti, t in turns:
            voice = cfg.voices.get(t["speaker"], cfg.guide_voice)
            for ci, chunk in enumerate(split_text(apply_pronounce(t["text"], cfg.pronounce))):
                style = t.get("style", "") if cfg.use_style else ""
                jobs.append(
                    {
                        "episode": ep["index"],
                        "turn": ti,
                        "chunk": ci,
                        "text": chunk,
                        "voice": voice,
                        "style": style,
                        "pause_after": float(t.get("pause_after", 0.26)),
                        "opening": 0 <= ti < opening,
                        "break": bool(t.get("break")) and ci == 0,
                        "file": f"{_key(cfg.tts_model, voice, style, chunk)}.pcm",
                    }
                )
    return jobs


def render_jobs(client: OpenRouter, cfg: BizyConfig, jobs: list[dict], cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    todo = [j for j in jobs if not (cache / j["file"]).exists()]
    if not todo:
        print("  all TTS segments already cached")
        return
    print(f"  rendering {len(todo)} TTS clips ({len(jobs) - len(todo)} cached)...")

    def run(job: dict) -> float:
        pcm = client.tts(cfg.tts_model, job["text"], job["voice"], job["style"] or None)
        tmp = cache / (job["file"] + ".part")
        tmp.write_bytes(pcm)
        tmp.rename(cache / job["file"])
        return len(pcm) / PCM_BYTES_PER_SEC

    done, secs = 0, 0.0
    with ThreadPoolExecutor(cfg.concurrency) as ex:
        futs = [ex.submit(run, j) for j in todo]
        for f in as_completed(futs):
            secs += f.result()
            done += 1
            if done % 10 == 0 or done == len(todo):
                print(f"  [{done}/{len(todo)}] {secs / 60:.1f} min audio, ~${client.spent:.3f}")
            if done % 40 == 0:
                client.check_remote()


def fetch_sfx(sfx_dir: Path, force: bool = False) -> None:
    import requests

    sfx_dir.mkdir(parents=True, exist_ok=True)
    for name, (mid, label) in SFX_SOURCES.items():
        if not force and any(sfx_dir.glob(f"{name}.*")):
            print(f"  {name}: kept existing file")
            continue
        url = f"https://assets.mixkit.co/active_storage/sfx/{mid}/{mid}-preview.mp3"
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        (sfx_dir / f"{name}.mp3").write_bytes(r.content)
        print(f"  {name}: «{label}»")


def _silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(PCM_RATE * max(0.0, seconds))


def _trim(pcm: bytes, threshold: int = 280) -> bytes:
    n = len(pcm) // 2
    samples = memoryview(pcm).cast("h")
    a, b = 0, n
    while a < n and abs(samples[a]) < threshold:
        a += 1
    while b > a and abs(samples[b - 1]) < threshold:
        b -= 1
    pad = int(PCM_RATE * 0.04)
    return pcm[max(0, a - pad) * 2 : min(n, b + pad) * 2]


def _rms_db(pcm: bytes) -> float:
    s = array("h", pcm)
    if not s:
        return -120.0
    step = max(1, len(s) // 200_000)
    sub = s[::step]
    return 10 * math.log10(max(1e-9, sum(x * x for x in sub) / len(sub) / 32768**2))


def _scale(pcm: bytes, gain: float) -> bytes:
    s = array("h", pcm)
    return array("h", (max(-32768, min(32767, int(x * gain))) for x in s)).tobytes()


def _gain_to(pcm: bytes, target_db: float) -> bytes:
    s = array("h", pcm)
    peak = max((abs(x) for x in s), default=0) or 1
    gain = min(10 ** ((target_db - _rms_db(pcm)) / 20), 0.89 * 32767 / peak)
    return _scale(pcm, gain)


def _fit(pcm: bytes, seconds: float, fade_in: float, fade_out: float) -> bytes:
    n = int(PCM_RATE * seconds)
    s = array("h", pcm[: n * 2])
    s.extend([0] * (n - len(s)))
    fi, fo = int(PCM_RATE * fade_in), int(PCM_RATE * fade_out)
    for i in range(min(fi, n)):
        s[i] = int(s[i] * i / max(1, fi))
    for i in range(min(fo, n)):
        s[n - 1 - i] = int(s[n - 1 - i] * i / max(1, fo))
    return s.tobytes()


def _mix(a: bytes, b: bytes) -> bytes:
    x, y = array("h", a), array("h", b)
    if len(y) > len(x):
        x, y = y, x
    out = array("h", x)
    for i, v in enumerate(y):
        out[i] = max(-32768, min(32767, out[i] + v))
    return out.tobytes()


def load_sfx(sfx_dir: Path | None) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    if not sfx_dir or not sfx_dir.is_dir():
        return out
    for name in SFX_SOURCES:
        src = next(
            (p for p in sorted(sfx_dir.glob(f"{name}.*")) if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a")),
            None,
        )
        if not src:
            continue
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(PCM_RATE), "-f", "s16le", "-"],
            capture_output=True,
        )
        if r.returncode == 0 and r.stdout:
            pcm = r.stdout[: len(r.stdout) // 2 * 2]
            out[name] = _gain_to(pcm, SFX_LEVEL[name]) if name in SFX_LEVEL else pcm
    return out


def _stitch_speech(jobs: list[dict], cache: Path, sfx: dict[str, bytes]) -> bytes:
    buf = bytearray()
    prev_turn: int | None = None
    prev_pause = 0.26
    for j in jobs:
        if j["break"] and prev_turn is not None and "break" in sfx:
            buf += _silence(GAP_BREAK) + sfx["break"] + _silence(GAP_BREAK)
        elif prev_turn is not None:
            gap = GAP_CHUNK if j["turn"] == prev_turn else prev_pause
            buf += _silence(gap)
        buf += _trim((cache / j["file"]).read_bytes())
        prev_turn = j["turn"]
        prev_pause = j["pause_after"]
    return bytes(buf)


def assemble_episodes(
    episodes: list[dict],
    jobs: list[dict],
    cache: Path,
    dest: Path,
    album: str,
    cfg: BizyConfig,
) -> list[Path]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found (brew install ffmpeg)")
    dest.mkdir(parents=True, exist_ok=True)
    sfx = {} if cfg.no_sfx else load_sfx(cfg.sfx_dir)
    by_ep: dict[int, list[dict]] = {}
    for j in jobs:
        by_ep.setdefault(j["episode"], []).append(j)

    written: list[Path] = []
    for ep in episodes:
        ej = by_ep.get(ep["index"])
        if not ej or not all((cache / j["file"]).exists() for j in ej):
            continue
        sponsor_pcm = b"".join(_trim((cache / j["file"]).read_bytes()) for j in ej if j["turn"] < 0)
        opening = [j for j in ej if j["opening"]]
        body = [j for j in ej if j["turn"] >= 0 and not j["opening"]]

        buf = bytearray()
        if "intro" in sfx:
            buf += sfx["intro"] + _silence(0.25)
        if opening:
            buf += _stitch_speech(opening, cache, sfx)
        if sponsor_pcm:
            voiced = _silence(0.4) + sponsor_pcm + _silence(1.0)
            if "bed" in sfx:
                bed = _fit(sfx["bed"], len(voiced) / PCM_BYTES_PER_SEC, 0.35, 1.2)
                voiced = _mix(voiced, _gain_to(bed, _rms_db(sponsor_pcm) - BED_UNDER_SPEECH))
            buf += _silence(GAP_BREAK) + voiced
            if "whoosh" in sfx:
                buf += sfx["whoosh"] + _silence(0.25)
        elif opening:
            buf += _silence(0.35)
        buf += _stitch_speech(body, cache, sfx)
        if "outro" in sfx:
            buf += _silence(0.6) + sfx["outro"]

        out_path = dest / f"{ep['index']:02d} - {safe_name(ep['title'])}.mp3"
        encode_pcm(bytes(buf), out_path, title=ep["title"], album=album, track=ep["index"], bitrate=cfg.bitrate)
        written.append(out_path)
        print(f"  ✓ {out_path}")
    return written


def encode_pcm(pcm: bytes, dest: Path, *, title: str, album: str, track: int, bitrate: str = "96k") -> None:
    wav = dest.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(PCM_RATE)
        w.writeframes(pcm)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
        "-af", "highpass=f=60,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "44100", "-c:a", "libmp3lame", "-b:a", bitrate,
        "-metadata", f"title={title}", "-metadata", f"album={album}", "-metadata", f"track={track}",
        "-id3v2_version", "3", str(dest),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    wav.unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-600:]}")


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", name).strip()[:80]
