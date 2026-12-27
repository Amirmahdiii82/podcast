"""Concurrent cached TTS rendering and natural-rhythm MP3 mastering via FFmpeg."""

from __future__ import annotations

import hashlib
import json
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
MAX_DIALOGUE_TURNS = 6
MAX_DIALOGUE_CHARS = 1800
GAP_CHUNK = 0.11
GAP_BREAK = 0.34
MICRO_FADE_SEC = 0.015  # 15ms anti-click micro-fade on every clip edge
INTRO_OVERLAP_SEC = 1.6  # Smooth radio-style intro music tail ducked under opening speech
SPONSOR_STYLE = "warm, upbeat, friendly sponsor read"

SFX_SOURCES = {
    "intro": (1151, "Intro sting"),
    "bed": (2674, "Soft bed under sponsor"),
    "whoosh": (1490, "Fast whoosh transition"),
    "break": (166, "Subtle transition sweep"),
    "outro": (2628, "Closing sting"),
}
SFX_LEVEL = {"intro": -21, "whoosh": -28, "break": -29, "outro": -23}
BED_UNDER_SPEECH = 21  # dB below sponsor speech (broadcast standard -20 to -25 dB)

# Broadcast vocal mastering chain (rumble cut -> mud cut -> presence/air -> gentle glue compression -> limiter)
BROADCAST_VOCAL_CHAIN = (
    "highpass=f=80,"
    "equalizer=f=280:t=q:w=1.2:g=-2.2,"
    "equalizer=f=3200:t=q:w=1.1:g=1.6,"
    "equalizer=f=9500:t=h:w=0.8:g=1.0,"
    "acompressor=threshold=-20dB:ratio=2.6:attack=8:release=110:makeup=1.5,"
    "alimiter=limit=-1.5dB:attack=5:release=50"
)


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


def _plan_multispeaker_segment(
    ep_idx: int,
    turns: list[tuple[int, dict]],
    cfg: BizyConfig,
    *,
    opening: bool,
) -> list[dict]:
    """Group turns into cohesive 4-6 turn multi-speaker dialogue scenes for Gemini TTS."""
    model = cfg.guide_tts_model
    jobs: list[dict] = []
    group: list[dict] = []
    group_chars = 0
    first_ti: int | None = None
    group_break = False
    last_pause = 0.34

    def flush() -> None:
        nonlocal group, group_chars, first_ti, group_break
        if not group or first_ti is None:
            return
        sig_parts = [model]
        for g in group:
            sig_parts.extend([g["voice"], g.get("instructions", ""), g["text"]])
        jobs.append(
            {
                "episode": ep_idx,
                "turn": first_ti,
                "chunk": 0,
                "multispeaker": True,
                "model": model,
                "turns": group,
                "pause_after": last_pause,
                "opening": opening,
                "break": group_break,
                "file": f"ms_{_key(*sig_parts)}.pcm",
            }
        )
        group = []
        group_chars = 0
        first_ti = None
        group_break = False

    for ti, t in turns:
        is_break = bool(t.get("break"))
        voice = cfg.voices.get(t["speaker"], cfg.guide_voice)
        style = t.get("style", "") if cfg.use_style else ""
        chunks = split_text(apply_pronounce(t["text"], cfg.pronounce))
        for ci, chunk in enumerate(chunks):
            need_split = (
                (is_break and ci == 0 and group)
                or len(group) >= MAX_DIALOGUE_TURNS
                or (group and group_chars + len(chunk) > MAX_DIALOGUE_CHARS)
            )
            if need_split:
                flush()
            if not group:
                first_ti = ti
                group_break = is_break and ci == 0
            item: dict = {"text": chunk, "voice": voice}
            if style:
                item["instructions"] = style
            group.append(item)
            group_chars += len(chunk)
            last_pause = float(t.get("pause_after", 0.34))
    flush()
    return jobs


def plan_jobs(episodes: list[dict], cfg: BizyConfig) -> list[dict]:
    jobs: list[dict] = []
    sponsor = cfg.sponsor.strip()
    use_ms = (
        getattr(cfg, "tts_multispeaker", False)
        and cfg.guide_tts_model == cfg.skeptic_tts_model
        and "gemini" in cfg.guide_tts_model.lower()
    )
    for ep in episodes:
        opening = ep.get("intro_end") or 0
        turns = list(enumerate(ep["turns"]))
        if sponsor:
            sponsor_turn = (-1, {"speaker": "guide", "text": sponsor, "style": SPONSOR_STYLE, "pause_after": 0.3})
            if use_ms:
                for ci, chunk in enumerate(split_text(apply_pronounce(sponsor, cfg.pronounce))):
                    jobs.append(
                        {
                            "episode": ep["index"],
                            "turn": -1,
                            "chunk": ci,
                            "text": chunk,
                            "model": cfg.guide_tts_model,
                            "voice": cfg.guide_voice,
                            "style": SPONSOR_STYLE if cfg.use_style else "",
                            "pause_after": 0.3,
                            "opening": False,
                            "break": False,
                            "file": f"{_key(cfg.guide_tts_model, cfg.guide_voice, SPONSOR_STYLE if cfg.use_style else '', chunk)}.pcm",
                        }
                    )
            else:
                turns.insert(0, sponsor_turn)

        if use_ms:
            open_turns = [(ti, t) for ti, t in turns if 0 <= ti < opening]
            body_turns = [(ti, t) for ti, t in turns if ti >= opening]
            if open_turns:
                jobs.extend(_plan_multispeaker_segment(ep["index"], open_turns, cfg, opening=True))
            if body_turns:
                jobs.extend(_plan_multispeaker_segment(ep["index"], body_turns, cfg, opening=False))
            continue

        for ti, t in turns:
            speaker = t["speaker"]
            voice = cfg.voices.get(speaker, cfg.guide_voice)
            model = cfg.tts_models.get(speaker, cfg.tts_model)
            for ci, chunk in enumerate(split_text(apply_pronounce(t["text"], cfg.pronounce))):
                style = t.get("style", "") if (cfg.use_style and "gemini" in model.lower()) else ""
                jobs.append(
                    {
                        "episode": ep["index"],
                        "turn": ti,
                        "chunk": ci,
                        "text": chunk,
                        "model": model,
                        "voice": voice,
                        "style": style,
                        "pause_after": float(t.get("pause_after", 0.34)),
                        "opening": 0 <= ti < opening,
                        "break": bool(t.get("break")) and ci == 0,
                        "file": f"{_key(model, voice, style, chunk)}.pcm",
                    }
                )
    return jobs


def render_jobs(client: OpenRouter, cfg: BizyConfig, jobs: list[dict], cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    todo = [j for j in jobs if not (cache / j["file"]).exists()]
    if not todo:
        print("  all TTS segments already cached")
        return
    ms_count = sum(1 for j in todo if j.get("multispeaker"))
    label = f"{len(todo)} multi-speaker scene(s)" if ms_count == len(todo) else f"{len(todo)} TTS clips"
    print(f"  rendering {label} ({len(jobs) - len(todo)} cached)...")

    def run(job: dict) -> float:
        model = job.get("model") or cfg.tts_model
        if job.get("multispeaker"):
            pcm = client.tts_dialogue(model, job["turns"])
        else:
            pcm = client.tts(model, job["text"], job["voice"], job["style"] or None)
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
    trimmed = pcm[max(0, a - pad) * 2 : min(n, b + pad) * 2]
    return _micro_fade(trimmed, MICRO_FADE_SEC)


def _micro_fade(pcm: bytes, fade_sec: float = MICRO_FADE_SEC) -> bytes:
    """Apply smooth cosine micro-fades to clip edges so dialogue edits never click or pop."""
    s = array("h", pcm)
    n = len(s)
    f = min(int(PCM_RATE * fade_sec), n // 4)
    if f <= 1:
        return pcm
    for i in range(f):
        w = 0.5 * (1.0 - math.cos(math.pi * i / f))
        s[i] = int(s[i] * w)
        s[n - 1 - i] = int(s[n - 1 - i] * w)
    return s.tobytes()


def _log_fade(pcm: bytes, fade_in: float, fade_out: float) -> bytes:
    """Apply perceptual (quadratic/exponential-like) fade-in and fade-out for natural music tails."""
    s = array("h", pcm)
    n = len(s)
    fi, fo = min(int(PCM_RATE * fade_in), n), min(int(PCM_RATE * fade_out), n)
    for i in range(fi):
        t = i / max(1, fi)
        s[i] = int(s[i] * (t * t))
    for i in range(fo):
        t = i / max(1, fo)
        s[n - 1 - i] = int(s[n - 1 - i] * (t * t))
    return s.tobytes()


def _overlap_mix(prefix: bytes, tail: bytes, overlap_sec: float) -> bytes:
    """Smoothly overlap the fading tail of music (prefix) underneath the start of speech (tail)."""
    ov_samples = min(int(PCM_RATE * overlap_sec), len(prefix) // 2, len(tail) // 2)
    if ov_samples <= 0:
        return prefix + tail
    ov_bytes = ov_samples * 2
    head_part = prefix[:-ov_bytes]
    # Duck & logarithmically fade out the overlapped music tail under speech
    music_ov = _log_fade(_scale(prefix[-ov_bytes:], 0.45), 0.0, overlap_sec)
    speech_ov = tail[:ov_bytes]
    mixed_ov = _mix(speech_ov, music_ov)
    return head_part + mixed_ov + tail[ov_bytes:]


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
    return _log_fade(s.tobytes(), fade_in, fade_out)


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
        # Carve a subtle 1.8kHz voice-clarity pocket out of background bed music
        af = ["-af", "equalizer=f=1800:t=q:w=1.2:g=-3.5"] if name == "bed" else []
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src), *af, "-ac", "1", "-ar", str(PCM_RATE), "-f", "s16le", "-"],
            capture_output=True,
        )
        if r.returncode == 0 and r.stdout:
            pcm = r.stdout[: len(r.stdout) // 2 * 2]
            pcm = _log_fade(pcm, 0.03, 0.25 if name in ("break", "whoosh") else 0.08)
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

        speech_part = bytearray()
        if opening:
            speech_part += _stitch_speech(opening, cache, sfx)
        if sponsor_pcm:
            voiced = _silence(0.45) + sponsor_pcm + _silence(1.1)
            if "bed" in sfx:
                bed = _fit(sfx["bed"], len(voiced) / PCM_BYTES_PER_SEC, 0.45, 1.4)
                voiced = _mix(voiced, _gain_to(bed, _rms_db(sponsor_pcm) - BED_UNDER_SPEECH))
            speech_part += _silence(GAP_BREAK) + voiced
            if "whoosh" in sfx:
                speech_part += sfx["whoosh"] + _silence(0.28)
        elif opening:
            speech_part += _silence(0.38)
        speech_part += _stitch_speech(body, cache, sfx)

        # Smooth radio-style intro music overlap ducked under the opening speech
        if "intro" in sfx and speech_part:
            buf = bytearray(_overlap_mix(sfx["intro"], bytes(speech_part), INTRO_OVERLAP_SEC))
        else:
            buf = speech_part

        if "outro" in sfx:
            buf = bytearray(_overlap_mix(bytes(buf), _silence(0.45) + _log_fade(sfx["outro"], 0.25, 0.9), 0.35))

        out_path = dest / f"{ep['index']:02d} - {safe_name(ep['title'])}.mp3"
        encode_pcm(bytes(buf), out_path, title=ep["title"], album=album, track=ep["index"], bitrate=cfg.bitrate)
        written.append(out_path)
        print(f"  ✓ {out_path}")
    return written


def encode_pcm(pcm: bytes, dest: Path, *, title: str, album: str, track: int, bitrate: str = "128k") -> None:
    """Apply studio broadcast vocal mastering + two-pass EBU R128 (-16 LUFS) loudness normalization."""
    wav = dest.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(PCM_RATE)
        w.writeframes(pcm)

    # Pass 1: measure true broadcast loudness after vocal EQ/compression
    pass1 = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(wav),
            "-af", f"{BROADCAST_VOCAL_CHAIN},loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    loud_filter = "loudnorm=I=-16:TP=-1.5:LRA=11"
    if pass1.returncode == 0 and pass1.stderr:
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", pass1.stderr, re.S)
        if m:
            try:
                stats = json.loads(m.group(0))
                if all(str(stats.get(k, "")).lower() != "-inf" for k in ("input_i", "input_tp", "input_lra", "input_thresh")):
                    loud_filter = (
                        f"loudnorm=I=-16:TP=-1.5:LRA=11:linear=true"
                        f":measured_I={stats['input_i']}:measured_LRA={stats['input_lra']}"
                        f":measured_TP={stats['input_tp']}:measured_thresh={stats['input_thresh']}"
                        f":offset={stats.get('target_offset', '0')}"
                    )
            except (ValueError, KeyError):
                pass

    # Pass 2: final studio broadcast render
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
        "-af", f"{BROADCAST_VOCAL_CHAIN},{loud_filter}",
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
