"""TTS rendering (cached, concurrent) and final assembly with ffmpeg."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .openrouter import PCM_BYTES_PER_SEC, PCM_RATE, OpenRouter

MAX_CHUNK_CHARS = 900  # long turns are split at sentence boundaries
GAP_TURN = 0.35        # seconds of silence between speakers
GAP_CHUNK = 0.12       # between pieces of one turn
GAP_SECTION = 1.4      # between sections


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


def plan_jobs(scripts: list[dict], cfg: dict) -> list[dict]:
    """One job per TTS request, with its cache path."""
    jobs = []
    for s in scripts:
        for ti, t in enumerate(s["turns"]):
            voice = cfg["voices"][t["speaker"]]
            for ci, chunk in enumerate(split_text(t["text"])):
                style = t.get("style") if cfg["use_style"] else ""
                jobs.append({"section": s["index"], "turn": ti, "chunk": ci, "text": chunk,
                             "voice": voice, "style": style,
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


def assemble(scripts: list[dict], jobs: list[dict], cache: Path, out_dir: Path,
             title: str, cfg: dict) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found (brew install ffmpeg)")
    out_dir.mkdir(parents=True, exist_ok=True)
    sec_dir = out_dir / "sections"
    sec_dir.mkdir(exist_ok=True)
    stem = _safe(title) or "podcast"

    by_section: dict[int, list[dict]] = {}
    for j in jobs:
        by_section.setdefault(j["section"], []).append(j)

    full = out_dir / ".full.pcm"
    chapters, pos = [], 0.0
    with full.open("wb") as fout:
        for s in scripts:
            sj = by_section.get(s["index"])
            if not sj or not all((cache / j["file"]).exists() for j in sj):
                continue
            buf = bytearray()
            prev_turn = None
            for j in sj:
                if prev_turn is not None:
                    buf += _silence(GAP_CHUNK if j["turn"] == prev_turn else GAP_TURN)
                buf += _trim((cache / j["file"]).read_bytes())
                prev_turn = j["turn"]
            name = f"{s['index']:02d} - {_safe(s['title'])}"
            _encode_pcm(bytes(buf), sec_dir / f"{name}.mp3", title=f"{s['index']}. {s['title']}",
                        album=title, track=s["index"], cfg=cfg)
            if chapters:
                fout.write(_silence(GAP_SECTION))
                pos += GAP_SECTION
            fout.write(buf)
            dur = len(buf) / PCM_BYTES_PER_SEC
            chapters.append((pos, pos + dur, f"{s['index']}. {s['title']}"))
            pos += dur

    if not chapters:
        raise RuntimeError("no rendered sections to assemble")
    meta = out_dir / ".chapters.txt"
    lines = [";FFMETADATA1", f"title={_esc(title)}", "artist=pdfpod", f"album={_esc(title)}"]
    for a, b, t in chapters:
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(a * 1000)}",
                  f"END={int(b * 1000)}", f"title={_esc(t)}"]
    meta.write_text("\n".join(lines) + "\n", "utf-8")

    final = out_dir / f"{stem}.mp3"
    _ffmpeg(["-f", "s16le", "-ar", str(PCM_RATE), "-ac", "1", "-i", str(full),
             "-i", str(meta), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
             *_audio_opts(cfg), "-id3v2_version", "3", str(final)])
    full.unlink()
    meta.unlink()
    return final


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


def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", name).strip()
    return name[:80]


def _esc(s: str) -> str:
    return re.sub(r"([=;#\\\n])", r"\\\1", s)
