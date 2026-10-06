"""TTS rendering (cached, concurrent) and final assembly with ffmpeg."""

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

from .openrouter import PCM_BYTES_PER_SEC, PCM_RATE, OpenRouter

MAX_CHUNK_CHARS = 900  # long turns are split at sentence boundaries
GAP_TURN = 0.35        # seconds of silence between speakers
GAP_CHUNK = 0.12       # between pieces of one turn
GAP_SECTION = 1.4      # between sections
GAP_BREAK = 0.3        # around a transition effect

SPONSOR_STYLE = "warm, upbeat, friendly sponsor read"

# Sound effects from Mixkit's free SFX library: free for podcasts, no attribution
# needed (https://mixkit.co/license/#sfxFree). `python -m pdfpod sfx` downloads
# them into assets/sfx/; any file there can be replaced by your own (mp3/wav/ogg).
SFX_SOURCES = {
    "intro": (1151, "Intro news sound"),         # opens every episode
    "bed": (2674, "Heavenly swell"),             # quietly under the sponsor message
    "whoosh": (1490, "Fast whoosh transition"),  # from the sponsor into the episode
    "break": (166, "Fast small sweep transition"),  # before a new sub-topic
    "outro": (2628, "Relaxing harp sweep"),      # closes every episode
}
SFX_LEVEL = {"intro": -21, "whoosh": -27, "break": -30, "outro": -23}  # RMS dBFS
BED_UNDER_SPEECH = 17  # dB below the sponsor read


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


def pronounce(text: str, rules: dict[str, str]) -> str:
    """Respell words the TTS gets wrong (e.g. the show's name); only the audio sees it."""
    for written, spoken in rules.items():
        text = text.replace(written, spoken)
    return text


def plan_jobs(scripts: list[dict], cfg: dict) -> list[dict]:
    """One job per TTS request, with its cache path. turn -1 is the sponsor message;
    "opening" marks the turns played before it."""
    jobs = []
    sponsor = (cfg.get("sponsor") or "").strip()
    rules = cfg.get("pronounce") or {}
    for s in scripts:
        opening = s.get("intro_end") or 0
        turns = [(ti, t) for ti, t in enumerate(s["turns"])]
        if sponsor:
            turns.insert(0, (-1, {"speaker": "host", "text": sponsor, "style": SPONSOR_STYLE}))
        for ti, t in turns:
            voice = cfg["voices"][t["speaker"]]
            for ci, chunk in enumerate(split_text(pronounce(t["text"], rules))):
                style = t.get("style") if cfg["use_style"] else ""
                jobs.append({"section": s["index"], "turn": ti, "chunk": ci, "text": chunk,
                             "voice": voice, "style": style, "opening": 0 <= ti < opening,
                             "break": bool(t.get("break")) and ci == 0,
                             "file": f"{_key(cfg['tts_model'], voice, style or '', chunk)}.pcm"})
    return jobs


def render(client: OpenRouter, cfg: dict, jobs: list[dict], cache: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    todo = [j for j in jobs if not (cache / j["file"]).exists()]
    if not todo:
        print("  all audio already cached")
        return
    print(f"  {len(todo)} TTS requests ({len(jobs) - len(todo)} cached), "
          f"{cfg['concurrency']} at a time")

    def run(j):
        pcm = client.tts(cfg["tts_model"], j["text"], j["voice"], j["style"] or None)
        tmp = cache / (j["file"] + ".part")
        tmp.write_bytes(pcm)
        tmp.rename(cache / j["file"])
        return len(pcm) / PCM_BYTES_PER_SEC

    done, secs = 0, 0.0
    with ThreadPoolExecutor(cfg["concurrency"]) as ex:
        futs = [ex.submit(run, j) for j in todo]
        try:
            for f in as_completed(futs):
                secs += f.result()
                done += 1
                if done % 10 == 0 or done == len(todo):
                    print(f"  [{done}/{len(todo)}] {secs / 60:.1f} min audio, ~${client.spent:.3f} spent")
                if done % 40 == 0:
                    client.check_remote()
        except BaseException:
            for f in futs:
                f.cancel()
            raise


def _silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(PCM_RATE * seconds)


def _trim(pcm: bytes, threshold: int = 300) -> bytes:
    """Strip leading/trailing near-silence so our own gaps control pacing."""
    n = len(pcm) // 2
    samples = memoryview(pcm).cast("h")
    a, b = 0, n
    while a < n and abs(samples[a]) < threshold:
        a += 1
    while b > a and abs(samples[b - 1]) < threshold:
        b -= 1
    pad = int(PCM_RATE * 0.05)
    return pcm[max(0, a - pad) * 2: min(n, b + pad) * 2]


# ------------------------------------------------------------------ sound effects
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
        print(f"  {name}: «{label}» ← {url}")


def load_sfx(sfx_dir: Path | None) -> dict[str, bytes]:
    """Each available effect as PCM at our rate, levelled to SFX_LEVEL."""
    out: dict[str, bytes] = {}
    if not sfx_dir or not sfx_dir.is_dir():
        return out
    for name in SFX_SOURCES:
        src = next((p for p in sorted(sfx_dir.glob(f"{name}.*"))
                    if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a", ".flac")), None)
        if not src:
            continue
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(src),
                            "-ac", "1", "-ar", str(PCM_RATE), "-f", "s16le", "-"],
                           capture_output=True)
        if r.returncode or not r.stdout:
            print(f"  ! could not decode {src}, skipping it")
            continue
        pcm = r.stdout[:len(r.stdout) // 2 * 2]
        out[name] = _gain_to(pcm, SFX_LEVEL[name]) if name in SFX_LEVEL else pcm
    return out


def _rms_db(pcm: bytes) -> float:
    s = array("h", pcm)
    if not s:
        return -120.0
    step = max(1, len(s) // 200_000)
    sub = s[::step]
    return 10 * math.log10(max(1e-9, sum(x * x for x in sub) / len(sub) / 32768 ** 2))


def _scale(pcm: bytes, gain: float) -> bytes:
    s = array("h", pcm)
    return array("h", (max(-32768, min(32767, int(x * gain))) for x in s)).tobytes()


def _gain_to(pcm: bytes, target_db: float) -> bytes:
    s = array("h", pcm)
    peak = max((abs(x) for x in s), default=0) or 1
    gain = min(10 ** ((target_db - _rms_db(pcm)) / 20), 0.89 * 32767 / peak)  # keep -1 dBFS
    return _scale(pcm, gain)


def _fit(pcm: bytes, seconds: float, fade_in: float, fade_out: float) -> bytes:
    """Cut or pad to `seconds`, with linear fades."""
    n = int(PCM_RATE * seconds)
    s = array("h", pcm[:n * 2])
    s.extend([0] * (n - len(s)))
    fi, fo = int(PCM_RATE * fade_in), int(PCM_RATE * fade_out)
    for i in range(min(fi, n)):
        s[i] = int(s[i] * i / fi)
    for i in range(min(fo, n)):
        s[n - 1 - i] = int(s[n - 1 - i] * i / fo)
    return s.tobytes()


def _mix(a: bytes, b: bytes) -> bytes:
    x, y = array("h", a), array("h", b)
    if len(y) > len(x):
        x, y = y, x
    out = array("h", x)
    for i, v in enumerate(y):
        out[i] = max(-32768, min(32767, out[i] + v))
    return out.tobytes()


def _sponsor_block(speech: bytes, sfx: dict[str, bytes]) -> bytes:
    """The sponsor read over a quiet bed, then a whoosh into the episode."""
    lead, tail = 0.5, 1.2
    voiced = _silence(lead) + speech + _silence(tail)
    if "bed" in sfx:
        dur = len(voiced) / PCM_BYTES_PER_SEC
        bed = _fit(sfx["bed"], dur, 0.4, tail + 0.3)
        bed = _gain_to(bed, _rms_db(speech) - BED_UNDER_SPEECH)
        voiced = _mix(voiced, bed)
    end = sfx["whoosh"] + _silence(GAP_BREAK) if "whoosh" in sfx else _silence(0.6)
    return voiced + end


def _speech(jobs: list[dict], cache: Path, sfx: dict[str, bytes]) -> bytes:
    """Turns with natural gaps, and a transition effect before turns marked "break"."""
    buf, prev_turn = bytearray(), None
    for j in jobs:
        if j["break"] and prev_turn is not None and "break" in sfx:
            buf += _silence(GAP_BREAK) + sfx["break"] + _silence(GAP_BREAK)
        elif prev_turn is not None:
            buf += _silence(GAP_CHUNK if j["turn"] == prev_turn else GAP_TURN)
        buf += _trim((cache / j["file"]).read_bytes())
        prev_turn = j["turn"]
    return bytes(buf)


def episode_pcm(sj: list[dict], cache: Path, sfx: dict[str, bytes]) -> bytes:
    """Intro sting → opening → sponsor over a bed → whoosh → content → outro."""
    sponsor = b"".join(_trim((cache / j["file"]).read_bytes()) for j in sj if j["turn"] < 0)
    opening = [j for j in sj if j["opening"]]
    content = [j for j in sj if j["turn"] >= 0 and not j["opening"]]
    buf = bytearray()
    if "intro" in sfx:
        buf += sfx["intro"] + _silence(0.3)
    if opening:
        buf += _speech(opening, cache, sfx)
        buf += _silence(GAP_BREAK)
        if sponsor and "break" in sfx:
            buf += sfx["break"]
    if sponsor:
        buf += _sponsor_block(sponsor, sfx)
    elif opening:
        buf += _silence(GAP_TURN)
    buf += _speech(content, cache, sfx)
    if "outro" in sfx:
        buf += _silence(0.8) + sfx["outro"]
    return bytes(buf)


# ------------------------------------------------------------------ assembly
def assemble(scripts: list[dict], jobs: list[dict], cache: Path, dest: Path,
             album: str, cfg: dict, combined: Path | None = None) -> list[Path]:
    """Writes one mp3 per episode into `dest` («NN - label.mp3», NN = the script's
    track or index) and, if `combined` is given, one file with chapters there.
    Returns the episode files written."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found (brew install ffmpeg)")
    dest.mkdir(parents=True, exist_ok=True)
    sfx = {} if cfg.get("no_sfx") else load_sfx(Path(cfg["sfx_dir"]) if cfg.get("sfx_dir") else None)
    if not cfg.get("no_sfx"):
        missing = [n for n in SFX_SOURCES if n not in sfx]
        if missing:
            print(f"  (no sound effect for: {', '.join(missing)}; `python -m pdfpod sfx` "
                  "downloads the defaults)")

    by_section: dict[int, list[dict]] = {}
    for j in jobs:
        by_section.setdefault(j["section"], []).append(j)

    full = cache / ".combined.pcm"
    chapters, pos, written = [], 0.0, []
    with full.open("wb") as fout:
        for s in scripts:
            sj = by_section.get(s["index"])
            if not sj or not all((cache / j["file"]).exists() for j in sj):
                continue
            buf = episode_pcm(sj, cache, sfx)
            label = s.get("label") or s["title"]
            track = s.get("track", s["index"])
            path = dest / f"{track:02d} - {safe_name(label)}.mp3"
            _encode_pcm(buf, path, title=label, album=album, track=track, cfg=cfg)
            written.append(path)
            print(f"  {path}")
            if not combined:
                continue
            if chapters:
                fout.write(_silence(GAP_SECTION))
                pos += GAP_SECTION
            fout.write(buf)
            dur = len(buf) / PCM_BYTES_PER_SEC
            chapters.append((pos, pos + dur, f"{track}. {label}"))
            pos += dur

    if not written:
        full.unlink()
        raise RuntimeError("no rendered episodes to assemble")
    if combined:
        meta = cache / ".chapters.txt"
        lines = [";FFMETADATA1", f"title={_esc(album)}", "artist=pdfpod", f"album={_esc(album)}"]
        for a, b, t in chapters:
            lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(a * 1000)}",
                      f"END={int(b * 1000)}", f"title={_esc(t)}"]
        meta.write_text("\n".join(lines) + "\n", "utf-8")
        _ffmpeg(["-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1", "-i", str(full),
                 "-i", str(meta), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
                 *_audio_opts(cfg), "-id3v2_version", "3", str(combined)])
        meta.unlink()
        print(f"  {combined}")
    full.unlink()
    return written


def _audio_opts(cfg: dict) -> list[str]:
    return ["-af", "highpass=f=60,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "44100", "-c:a", "libmp3lame", "-b:a", cfg.get("bitrate", "96k")]


def _encode_pcm(pcm: bytes, dest: Path, title: str, album: str, track: int, cfg: dict) -> None:
    src = dest.with_suffix(".wav")
    with wave.open(str(src), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(PCM_RATE)
        w.writeframes(pcm)
    _ffmpeg(["-i", str(src), *_audio_opts(cfg), "-metadata", f"title={title}",
             "-metadata", f"album={album}", "-metadata", f"track={track}",
             "-id3v2_version", "3", str(dest)])
    src.unlink()


def _ffmpeg(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-800:]}")


def safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", name).strip()
    return name[:80]


def _esc(s: str) -> str:
    return re.sub(r"([=;#\\\n])", r"\\\1", s)
