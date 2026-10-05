"""pdfpod — turn a PDF into a Persian teaching podcast via OpenRouter.

  python -m pdfpod run book.pdf          # everything, asks before spending on audio
  python -m pdfpod plan book.pdf         # extract + outline + cost estimate (~1 cent)
  python -m pdfpod script book.pdf       # write dialogue scripts (editable JSON)
  python -m pdfpod audio book.pdf        # synthesize + assemble mp3
  python -m pdfpod voices                # short samples of candidate voices
  python -m pdfpod balance               # key usage / remaining credit
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import audio, writer
from .extract import extract
from .openrouter import BudgetExceeded, OpenRouter

ROOT = Path.cwd()

# Built-in defaults. Each one can be set in .env (or the shell) under its name in
# upper case, e.g. SCRIPT_MODEL=..., HOST_VOICE=...; command-line flags win over both.
DEFAULTS = {
    "outline_model": "google/gemini-3.1-flash-lite",
    "script_model": "google/gemini-3.5-flash-lite",
    "ocr_model": "google/gemini-3.1-flash-lite",
    "tts_model": "google/gemini-3.8-flash-tts",
    "host_name": "نگار",
    "cohost_name": "بهراد",
    "host_voice": "Sulafat",     # warm (female)
    "cohost_voice": "Achird",    # friendly (male)
    "podcast_name": "کتاب‌خوان صوتی",
    "podcast_about": "a Persian podcast that teaches a full MBA curriculum, course by course",
    "solo": "false",
    "depth": "full",
    "chunk_words": "700",
    "max_cost": "5",
    "instructions": "",
}
LLM_KEYS = ("outline_model", "script_model", "ocr_model")  # LLM_MODEL sets all three

# Gemini TTS voices. `voices` renders a sample of each into output/_voices/.
FEMALE_VOICES = ["Sulafat", "Kore", "Aoede", "Leda", "Vindemiatrix", "Zephyr", "Callirrhoe",
                 "Autonoe", "Despina", "Erinome", "Laomedeia", "Achernar", "Gacrux", "Pulcherrima"]
MALE_VOICES = ["Achird", "Charon", "Sadaltager", "Iapetus", "Algieba", "Puck", "Fenrir", "Orus",
               "Enceladus", "Umbriel", "Algenib", "Rasalgethi", "Alnilam", "Schedar",
               "Zubenelgenubi", "Sadachbia"]
VOICE_SAMPLES = FEMALE_VOICES + MALE_VOICES


def load_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.split(" #", 1)[0].strip().strip("'\"")  # drop inline comments
                os.environ.setdefault(k.strip(), v.strip("\u200c\ufeff "))


def setting(key: str) -> str:
    v = os.environ.get(key.upper(), "").strip()
    if not v and key in LLM_KEYS:
        v = os.environ.get("LLM_MODEL", "").strip()
    return v or DEFAULTS[key]


def make_client(args) -> OpenRouter:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is not set (put it in .env)")
    return OpenRouter(key, max_cost=args.max_cost)


def cfg_from(args) -> dict:
    voices = {"host": args.host_voice, "cohost": args.cohost_voice}
    return {**vars(args), "voices": voices, "use_style": not args.no_style,
            "speakers": 1 if args.solo else 2}


def work_dir(pdf: str, args) -> Path:
    d = Path(args.out) / Path(pdf).stem
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(p: Path):
    return json.loads(p.read_text("utf-8"))


def write_json(p: Path, data) -> None:
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


# ------------------------------------------------------------------ stages
def stage_plan(client: OpenRouter, pdf: str, args) -> tuple[dict, dict]:
    wd = work_dir(pdf, args)
    ex_path, ol_path = wd / "extracted.json", wd / "outline.json"
    if ex_path.exists() and not args.force:
        extracted = read_json(ex_path)
    else:
        print(f"• extracting text from {pdf}")
        extracted = extract(pdf, client, args.ocr, args.ocr_model)
        write_json(ex_path, extracted)
    print(f"  {extracted['page_count']} pages, method={extracted['method']}, "
          f"{sum(len(p['text']) for p in extracted['pages']):,} chars")

    if ol_path.exists() and not args.force:
        outline = read_json(ol_path)
    else:
        print(f"• outlining with {args.outline_model}")
        outline = writer.make_outline(client, args.outline_model, extracted, args.episodes)
    if args.course_title:
        outline["title"] = args.course_title
    minutes = writer.allocate_words(outline, extracted, args.depth, args.minutes)
    outline["minutes"] = minutes
    write_json(ol_path, outline)

    active = [s for s in outline["sections"] if not s.get("skip")]
    print(f"\n  course «{outline.get('title', '')}»: {len(active)} episodes, depth={args.depth}, "
          f"≈ {minutes:.0f} min in total")
    ep = 0
    for s in outline["sections"]:
        if s.get("skip"):
            print(f"   -. p{s['start_page']}-{s['end_page']}  {s['title']}  (skip)")
            continue
        ep += 1
        print(f"  {ep:>2}. p{s['start_page']}-{s['end_page']}  {s['title']}  "
              f"~{s['target_words']} words ≈ {s['target_words'] / writer.WORDS_PER_MIN:.0f} min")
    return extracted, outline


def estimate(client: OpenRouter, extracted: dict, outline: dict, args,
             scripts: list[dict] | None = None) -> float:
    sp, tp = client.prices(args.script_model), client.prices(args.tts_model)
    active = [s for s in outline["sections"] if not s.get("skip")]
    est = 0.0
    if scripts is None:
        src_chars = sum(len(p["text"]) for p in extracted["pages"])
        words = sum(s["target_words"] for s in active)
        requests = sum(len(writer.source_chunks(extracted["pages"], s["start_page"],
                                                s["end_page"], args.chunk_words)) for s in active)
        in_tok = src_chars / 3.2 + requests * 3500
        out_tok = words * 2.4 * 1.5  # + source_points checklist
        script_cost = in_tok * sp.get("prompt", 0) + out_tok * sp.get("completion", 0)
        est += script_cost
        print(f"  script ({args.script_model}): ≈ ${script_cost:.3f}")
        chars = words * writer.CHARS_PER_WORD
    else:
        chars = sum(len(t["text"]) for s in scripts for t in s["turns"])
        words = sum(s["words"] for s in scripts)
    minutes = words / writer.WORDS_PER_MIN
    tts_cost = client.tts_cost(args.tts_model, "x" * int(chars), minutes * 60)
    est += tts_cost
    print(f"  audio  ({args.tts_model}): ≈ {minutes:.0f} min → ≈ ${tts_cost:.3f}")
    return est


def stage_script(client: OpenRouter, pdf: str, extracted: dict, outline: dict, args) -> list[dict]:
    sd = work_dir(pdf, args) / "scripts"
    sd.mkdir(exist_ok=True)
    cfg = cfg_from(args)
    active = [s for s in outline["sections"] if not s.get("skip")]
    prev = None
    print(f"• writing scripts with {args.script_model}")
    for i in range(len(active)):
        path = sd / f"section_{i + 1:02d}.json"
        if path.exists() and not (args.force or args.rewrite):
            prev = read_json(path)
            continue
        print(f"  [episode {i + 1}/{len(active)}] {active[i]['title']}")
        prev = writer.write_section(client, args.script_model, cfg, outline,
                                    extracted["pages"], i, prev)
        write_json(path, prev)
        print(f"     {prev['words']} words (target {prev['target_words']}), "
              f"{len(prev['turns'])} turns, ~${client.spent:.3f} spent so far")
    for stale in sd.glob("section_*.json"):  # outline shrank since last run
        if int(stale.stem.split("_")[1]) > len(active):
            stale.unlink()
    scripts = writer.load_scripts(sd)
    names = {"host": args.host_name, "cohost": args.cohost_name}
    writer.write_transcript(work_dir(pdf, args) / "transcript.md", outline, scripts, names)
    return scripts


def stage_audio(client: OpenRouter, pdf: str, outline: dict, scripts: list[dict], args) -> Path:
    wd = work_dir(pdf, args)
    cfg = cfg_from(args)
    if args.sections:
        wanted = {int(x) for x in args.sections.split(",")}
        scripts = [s for s in scripts if s["index"] in wanted]
    jobs = audio.plan_jobs(scripts, cfg)
    print(f"• synthesizing with {args.tts_model} (voices: {cfg['voices']['host']}"
          + (f", {cfg['voices']['cohost']}" if cfg["speakers"] == 2 else "") + ")")
    audio.render(client, cfg, jobs, wd / "tts_cache")
    print("• assembling mp3")
    title = outline.get("title") or Path(pdf).stem
    final = audio.assemble(scripts, jobs, wd / "tts_cache", wd, title, cfg)
    return final


def confirm(question: str, args) -> bool:
    if args.yes:
        return True
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes", "بله")
    except EOFError:
        return False


def report(client: OpenRouter) -> None:
    remote = client.remote_spent()
    line = f"\nspent this run: ~${client.spent:.3f} (local estimate)"
    if remote is not None:
        line += f", ${remote:.3f} according to OpenRouter (may lag a few seconds)"
    print(line)


# ------------------------------------------------------------------ commands
def cmd_plan(args):
    client = make_client(args)
    ex, ol = stage_plan(client, args.pdf, args)
    print("\nestimate:")
    est = estimate(client, ex, ol, args)
    print(f"  total ≈ ${est:.2f}")
    report(client)


def cmd_script(args):
    client = make_client(args)
    ex, ol = stage_plan(client, args.pdf, args)
    scripts = stage_script(client, args.pdf, ex, ol, args)
    print("\naudio estimate:")
    estimate(client, ex, ol, args, scripts)
    print(f"\ntranscript: {work_dir(args.pdf, args) / 'transcript.md'}")
    report(client)


def cmd_audio(args):
    client = make_client(args)
    wd = work_dir(args.pdf, args)
    if not (wd / "outline.json").exists() or not list((wd / "scripts").glob("*.json")):
        sys.exit("no scripts yet — run `script` first")
    outline = read_json(wd / "outline.json")
    scripts = writer.load_scripts(wd / "scripts")
    final = stage_audio(client, args.pdf, outline, scripts, args)
    print(f"\n✓ {final}")
    report(client)


def cmd_run(args):
    client = make_client(args)
    ex, ol = stage_plan(client, args.pdf, args)
    print("\nestimate:")
    est = estimate(client, ex, ol, args)
    print(f"  total ≈ ${est:.2f}  (cap: ${args.max_cost:.2f})")
    if est > args.max_cost:
        sys.exit("estimate exceeds the cap; raise MAX_COST in .env (or --max-cost), "
                 "or use --depth detailed / --minutes")
    scripts = stage_script(client, args.pdf, ex, ol, args)
    print("\naudio estimate from the actual scripts:")
    estimate(client, ex, ol, args, scripts)
    if not confirm("generate audio now?", args):
        print(f"stopped. review/edit {work_dir(args.pdf, args) / 'scripts'} and run `audio`.")
        return
    final = stage_audio(client, args.pdf, ol, scripts, args)
    print(f"\n✓ {final}")
    report(client)


def cmd_voices(args):
    client = make_client(args)
    out = Path(args.out) / "_voices"
    out.mkdir(parents=True, exist_ok=True)
    text = ("سلام! به این قسمت خوش اومدین. امروز می‌خوایم یه مقاله‌ی جذاب رو با هم مرور کنیم، "
            "و ببینیم دقیقاً چی می‌گه و چرا مهمه.")
    for v in (args.names.split(",") if args.names else VOICE_SAMPLES):
        dest = out / f"{v}.mp3"
        if dest.exists():
            continue
        pcm = client.tts(args.tts_model, text, v)
        audio._encode_pcm(pcm, dest, title=v, album="voices", track=0, cfg={})
        print(f"  {dest}")
    report(client)


def cmd_balance(args):
    client = make_client(args)
    info = client.key_info() or {}
    for k in ("label", "usage", "limit", "limit_remaining", "usage_daily", "usage_monthly"):
        print(f"  {k}: {info.get(k)}")


def main():
    load_env()
    p = argparse.ArgumentParser(prog="pdfpod", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, pdf=True):
        if pdf:
            sp.add_argument("pdf")
        sp.add_argument("--out", default="output", help="output folder (default: output/)")
        sp.add_argument("--max-cost", type=float, default=setting("max_cost"),
                        help="hard spending cap in USD for this run (env MAX_COST)")
        sp.add_argument("--tts-model", default=setting("tts_model"))
        sp.add_argument("--yes", "-y", action="store_true", help="don't ask for confirmation")

    def content(sp):
        sp.add_argument("--depth", choices=["full", "detailed", "summary"], default=setting("depth"),
                        help="full: retell every part of the document (default); detailed: "
                             "everything, more compact; summary: key points only (env DEPTH)")
        sp.add_argument("--minutes", type=float, help="fixed target length (overrides --depth)")
        sp.add_argument("--chunk-words", type=int, default=setting("chunk_words"),
                        help="source words per script request; smaller = more faithful "
                             "(env CHUNK_WORDS, default 700)")
        sp.add_argument("--solo", action="store_true",
                        default=setting("solo").lower() in ("1", "true", "yes", "on"),
                        help="single narrator instead of two hosts (env SOLO=true)")
        sp.add_argument("--instructions", default=setting("instructions"),
                        help="extra wishes, e.g. 'focus on methods, skip history'")
        sp.add_argument("--outline-model", default=setting("outline_model"))
        sp.add_argument("--script-model", default=setting("script_model"))
        sp.add_argument("--ocr", choices=["auto", "always", "never"], default="auto")
        sp.add_argument("--ocr-model", default=setting("ocr_model"))
        sp.add_argument("--podcast-name", default=setting("podcast_name"))
        sp.add_argument("--podcast-about", default=setting("podcast_about"),
                        help="one line about the series (env PODCAST_ABOUT)")
        sp.add_argument("--course-number", type=int,
                        help="this course's place in the series, e.g. 1 for the first course")
        sp.add_argument("--course-title", help="course name, instead of the one the outline picks")
        sp.add_argument("--episodes", type=int, help="number of episodes for this course "
                        "(default: chosen from the content; needs --force once the outline exists)")
        sp.add_argument("--host-name", default=setting("host_name"))
        sp.add_argument("--cohost-name", default=setting("cohost_name"))
        sp.add_argument("--force", action="store_true", help="redo extraction, outline and scripts")
        sp.add_argument("--rewrite", action="store_true", help="rewrite scripts (keep outline)")

    def voice(sp):
        sp.add_argument("--host-voice", default=setting("host_voice"))
        sp.add_argument("--cohost-voice", default=setting("cohost_voice"))
        sp.add_argument("--no-style", action="store_true", help="don't send per-line delivery style")
        sp.add_argument("--concurrency", type=int, default=4)
        sp.add_argument("--sections", help="only render these sections, e.g. 1 or 1,2")
        sp.add_argument("--bitrate", default="96k")

    for name, fn, has_content, has_voice in [
        ("run", cmd_run, True, True), ("plan", cmd_plan, True, False),
        ("script", cmd_script, True, False), ("audio", cmd_audio, True, True),
    ]:
        sp = sub.add_parser(name)
        common(sp)
        if has_content:
            content(sp)
        if has_voice:
            voice(sp)
        sp.set_defaults(fn=fn)

    sp = sub.add_parser("voices", help="render a short Persian sample per voice")
    common(sp, pdf=False)
    sp.add_argument("--names", help="comma-separated voice names")
    sp.set_defaults(fn=cmd_voices)

    sp = sub.add_parser("balance")
    common(sp, pdf=False)
    sp.set_defaults(fn=cmd_balance)

    args = p.parse_args()
    for k, v in {"solo": False, "no_style": False, "concurrency": 4, "sections": None,
                 "bitrate": "96k"}.items():
        if not hasattr(args, k):
            setattr(args, k, v)
    for k in ("host_voice", "cohost_voice", "host_name", "cohost_name"):
        if not hasattr(args, k):
            setattr(args, k, setting(k))
    try:
        args.fn(args)
    except BudgetExceeded as e:
        sys.exit(f"\n✗ {e}\nEverything finished so far is cached; rerun to continue.")
    except KeyboardInterrupt:
        sys.exit("\ninterrupted — finished parts are cached; rerun to continue.")


if __name__ == "__main__":
    main()
