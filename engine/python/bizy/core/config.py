"""Centralized configuration loading from .env, environment, and CLI flags."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _find_repo_root() -> Path:
    candidate = Path(__file__).resolve().parents[4]
    if (candidate / "engine").is_dir():
        return candidate
    return Path.cwd()


ROOT = _find_repo_root()

DEFAULTS: dict[str, str] = {
    "provider": "auto",  # "gemini" (direct Google API), "openrouter", or "auto" (prefers GOOGLE_API_KEY)
    "llm_model": "gemini-4-neon",
    "knowledge_model": "gemini-4-neon",
    "script_model": "gemini-4-neon",
    "polish_model": "gemini-4-neon",
    "coverage_model": "gemini-4-neon",
    "reel_model": "gemini-4-neon",
    "ocr_model": "gemini-3.5-flash-lite",
    "tts_model": "gemini-3.8-flash-tts",
    "guide_tts_model": "gemini-3.8-flash-tts",
    "skeptic_tts_model": "gemini-3.8-flash-tts",
    "reel_tts_model": "gemini-3.8-flash-tts",
    "tts_multispeaker": "true",
    "podcast_name": "بیزی",
    "podcast_about": (
        "پادکست آموزشی بیزنس و MBA از صفر، به زبان ساده و با مثال‌های واقعی "
        "برای آدم‌هایی که تازه می‌خوان وارد دنیای کسب‌وکار بشن"
    ),
    "guide_name": "امیر",
    "guide_voice": "Achird",
    "skeptic_name": "تینا",
    "skeptic_voice": "Sulafat",
    "episode_minutes": "12",
    "chunk_words": "900",
    "max_cost": "5",
    "sponsor": "",
    "sfx_dir": "engine/assets/sfx",
    "pronounce": "بیزی=بی‌زی",
    "reel_voice": "Achird",
    "reel_count": "8",
    "video_dir": "engine/video",
    "content_dir": "content",
    "output_dir": "output",
    "cache_dir": ".cache",
    "gdrive_folder_id": "",
    "gdrive_folder_name": "Bizy Content Studio",
}


def load_dotenv(env_path: Path | None = None) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing env vars."""
    path = env_path or (ROOT / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip("'\"")
        os.environ.setdefault(key.strip(), value.strip("\u200c\ufeff "))


def _env(key: str, fallback: str = "") -> str:
    val = os.environ.get(key.upper(), "").strip()
    if val:
        return val
    if fallback:
        fb = os.environ.get(fallback.upper(), "").strip()
        if fb:
            return fb
    return DEFAULTS.get(key, "")


def parse_pronounce(raw: str) -> dict[str, str]:
    rules: dict[str, str] = {}
    for pair in raw.split(","):
        if "=" in pair:
            written, spoken = pair.split("=", 1)
            if written.strip():
                rules[written.strip()] = spoken.strip()
    return rules


def _resolve_path(raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else ROOT / p


@dataclass
class BizyConfig:
    provider: str
    google_api_key: str
    openrouter_api_key: str
    llm_model: str
    knowledge_model: str
    script_model: str
    polish_model: str
    coverage_model: str
    reel_model: str
    ocr_model: str
    tts_model: str
    guide_tts_model: str
    skeptic_tts_model: str
    reel_tts_model: str
    tts_multispeaker: bool
    podcast_name: str
    podcast_about: str
    guide_name: str
    guide_voice: str
    skeptic_name: str
    skeptic_voice: str
    episode_minutes: float
    chunk_words: int
    max_cost: float
    sponsor: str
    sfx_dir: Path
    pronounce: dict[str, str]
    reel_voice: str
    reel_count: int
    video_dir: Path
    content_dir: Path
    output_dir: Path
    cache_dir: Path
    gdrive_folder_id: str = ""
    gdrive_folder_name: str = "Bizy Content Studio"
    use_style: bool = True
    no_sfx: bool = False
    concurrency: int = 4
    bitrate: str = "128k"
    instructions: str = ""
    voices: dict[str, str] = field(init=False)
    tts_models: dict[str, str] = field(init=False)
    speaker_names: dict[str, str] = field(init=False)

    def __post_init__(self) -> None:
        self.voices = {"guide": self.guide_voice, "skeptic": self.skeptic_voice}
        self.tts_models = {"guide": self.guide_tts_model, "skeptic": self.skeptic_tts_model}
        self.speaker_names = {"guide": self.guide_name, "skeptic": self.skeptic_name}


def load_config(overrides: dict | None = None) -> BizyConfig:
    load_dotenv()
    ov = overrides or {}

    def pick(name: str, fallback: str = ""):
        if name in ov and ov[name] is not None:
            return ov[name]
        return _env(name, fallback)

    llm = str(pick("llm_model")) or DEFAULTS["llm_model"]
    tts_default = str(pick("tts_model")) or DEFAULTS["tts_model"]
    return BizyConfig(
        provider=str(pick("provider") or "auto"),
        google_api_key=os.environ.get("GOOGLE_API_KEY", "").strip()
        or os.environ.get("GEMINI_API_KEY", "").strip(),
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        llm_model=llm,
        knowledge_model=str(pick("knowledge_model")) or llm,
        script_model=str(pick("script_model")) or llm,
        polish_model=str(pick("polish_model")) or llm,
        coverage_model=str(pick("coverage_model")) or str(pick("knowledge_model")) or llm,
        reel_model=str(pick("reel_model")) or llm,
        ocr_model=str(pick("ocr_model")) or DEFAULTS["ocr_model"],
        tts_model=tts_default,
        guide_tts_model=str(pick("guide_tts_model")) or tts_default,
        skeptic_tts_model=str(pick("skeptic_tts_model")) or tts_default,
        reel_tts_model=str(pick("reel_tts_model")) or tts_default,
        tts_multispeaker=str(pick("tts_multispeaker")).lower() not in ("0", "false", "no", "off"),
        podcast_name=str(pick("podcast_name")),
        podcast_about=str(pick("podcast_about")),
        guide_name=str(pick("guide_name")),
        guide_voice=str(pick("guide_voice")),
        skeptic_name=str(pick("skeptic_name")),
        skeptic_voice=str(pick("skeptic_voice")),
        episode_minutes=float(pick("episode_minutes") or 12),
        chunk_words=int(pick("chunk_words") or 900),
        max_cost=float(pick("max_cost") or 5),
        sponsor="" if ov.get("no_sponsor") else str(pick("sponsor")),
        sfx_dir=_resolve_path(str(pick("sfx_dir") or "engine/assets/sfx")),
        pronounce=parse_pronounce(str(pick("pronounce"))),
        reel_voice=str(pick("reel_voice") or pick("guide_voice")),
        reel_count=int(pick("reel_count") or 8),
        video_dir=_resolve_path(str(pick("video_dir") or "engine/video")),
        content_dir=_resolve_path(str(pick("content_dir") or "content")),
        output_dir=_resolve_path(str(pick("output_dir") or "output")),
        cache_dir=_resolve_path(str(pick("cache_dir") or ".cache")),
        gdrive_folder_id=str(pick("gdrive_folder_id") or ""),
        gdrive_folder_name=str(pick("gdrive_folder_name") or "Bizy Content Studio"),
        use_style=not bool(ov.get("no_style", False)),
        no_sfx=bool(ov.get("no_sfx", False)),
        concurrency=int(ov.get("concurrency") or 4),
        bitrate=str(ov.get("bitrate") or "128k"),
        instructions=str(ov.get("instructions") or ""),
    )
