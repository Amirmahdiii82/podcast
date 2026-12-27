"""Unified CLI for Bizy Content Studio.

All generated outputs for a booklet live together in ONE unified course folder:
  output/<course-slug>/
  ├── knowledge.json
  ├── podcasts/
  │   ├── transcript.md
  │   ├── scripts/episode_01.json
  │   └── 01 - <episode title>.mp3
  └── reels/
      ├── plan.json
      ├── plan.md
      └── <reel-slug>/
          ├── reel.json
          ├── caption.md
          ├── assets/
          └── final.mp4

Ephemeral caches (OCR + TTS PCM) live separately in `.cache/<course-slug>/`
and can be wiped safely anytime with `bizy clean`.

Examples:
  .venv/bin/python -m bizy knowledge "content/booklets/Bussiness_model_full (1).pdf" --course-number 1
  .venv/bin/python -m bizy podcast run "content/booklets/Bussiness_model_full (1).pdf" --course-number 1 --sections 1
  .venv/bin/python -m bizy reels plan "content/booklets/Bussiness_model_full (1).pdf" --count 8
  .venv/bin/python -m bizy reels storyboard "content/booklets/Bussiness_model_full (1).pdf" --index 1
  .venv/bin/python -m bizy reels render output/01-bussiness-model/reels/reel-01-idea-vs-money
  .venv/bin/python -m bizy clean
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from bizy.core import BudgetExceeded, create_client, load_config
from bizy.core import drive as gdrive_sync
from bizy.instagram import planner as reel_planner
from bizy.instagram import storyboard as reel_sb
from bizy.knowledge import courses as kb_mod
from bizy.knowledge import extract_pdf
from bizy.podcast import audio as pod_audio
from bizy.podcast import writer as pod_writer


def _course_slug(pdf: str, course_number: int | None = None) -> str:
    stem = Path(pdf).stem
    # Strip trailing browser copy suffixes like " (1)" and normalize spaces/underscores
    stem = re.sub(r"\s*\(\d+\)\s*$", "", stem).strip()
    slug = re.sub(r"[^\w\u0600-\u06FF-]+", "-", stem).strip("-").lower() or "course"
    return f"{int(course_number):02d}-{slug}" if course_number is not None else slug


def _course_dirs(pdf: str, cfg, course_number: int | None = None) -> tuple[Path, Path]:
    """Return (unified_course_output_dir, ephemeral_cache_dir)."""
    slug = _course_slug(pdf, course_number)
    out_dir = cfg.output_dir / slug
    cache_dir = cfg.cache_dir / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return out_dir, cache_dir


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _ensure_knowledge(client, cfg, pdf: str, args) -> tuple[dict, dict, Path, Path]:
    out_dir, cache_dir = _course_dirs(pdf, cfg, getattr(args, "course_number", None))
    ex_path = cache_dir / "extracted.json"
    kb_path = out_dir / "knowledge.json"

    if ex_path.exists() and not getattr(args, "force", False):
        extracted = _read_json(ex_path)
    else:
        print(f"• extracting {pdf}")
        extracted = extract_pdf(pdf, client, getattr(args, "ocr", "auto"), cfg.ocr_model)
        _write_json(ex_path, extracted)

    if kb_path.exists() and not getattr(args, "force", False):
        kb = _read_json(kb_path)
    else:
        print(f"• building shared knowledge base with {cfg.knowledge_model}")
        kb = kb_mod.build_knowledge(
            client,
            cfg.knowledge_model,
            extracted,
            course_title=getattr(args, "course_title", None),
            course_number=getattr(args, "course_number", None),
            episodes=getattr(args, "episodes", None),
        )
        _write_json(kb_path, kb)

    return extracted, kb, out_dir, cache_dir


def cmd_knowledge(args) -> None:
    cfg = load_config(vars(args))
    client = create_client(cfg)
    _, kb, out_dir, _ = _ensure_knowledge(client, cfg, args.pdf, args)
    active = [e for e in kb["episodes"] if not e.get("skip")]
    print(f"\n✓ Course «{kb.get('title')}»: {len(active)} podcast episodes, {len(kb.get('concepts', []))} Reel concepts")
    for i, ep in enumerate(active, 1):
        print(f"  {i:02d}. {ep['title']} (p{ep['start_page']}-{ep['end_page']}) — {ep.get('hook_question', '')}")
    print(f"\n✓ Unified course output: {out_dir}")


def cmd_podcast(args) -> None:
    cfg = load_config(vars(args))
    client = create_client(cfg)
    extracted, kb, out_dir, cache_dir = _ensure_knowledge(client, cfg, args.pdf, args)
    active = [e for e in kb["episodes"] if not e.get("skip")]

    podcasts_dir = out_dir / "podcasts"
    scripts_dir = podcasts_dir / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)

    episodes: list[dict] = []
    if args.action in ("script", "run"):
        prev = None
        wanted = {int(x) for x in args.sections.split(",")} if args.sections else None
        for idx, ep in enumerate(active):
            ep_num = idx + 1
            if wanted and ep_num not in wanted:
                continue
            path = scripts_dir / f"episode_{ep_num:02d}.json"
            if path.exists() and not (args.force or args.rewrite):
                prev = _read_json(path)
            else:
                print(f"• writing Episode {ep_num}/{len(active)}: {ep['title']}")
                prev = pod_writer.write_episode(
                    client,
                    cfg,
                    kb,
                    extracted["pages"],
                    idx,
                    prev,
                    skip_coverage=args.no_coverage,
                    skip_polish=args.no_polish,
                )
                _write_json(path, prev)
            episodes.append(prev)
        pod_writer.write_transcript_md(podcasts_dir / "transcript.md", kb, episodes, cfg.speaker_names)
        print(f"✓ transcript: {podcasts_dir / 'transcript.md'}")

    if args.action in ("audio", "run"):
        if not episodes:
            episodes = [_read_json(p) for p in sorted(scripts_dir.glob("episode_*.json"))]
        if args.sections:
            wanted = {int(x) for x in args.sections.split(",")}
            episodes = [e for e in episodes if e["index"] in wanted]
        if not episodes:
            sys.exit("No scripts found — run `podcast script` first.")
        jobs = pod_audio.plan_jobs(episodes, cfg)
        tts_cache = cache_dir / "tts"
        pod_audio.render_jobs(client, cfg, jobs, tts_cache)
        pod_audio.assemble_episodes(episodes, jobs, tts_cache, podcasts_dir, kb.get("title", cfg.podcast_name), cfg)
        print(f"\n✓ Castbox episodes ready in {podcasts_dir}")


def cmd_reels(args) -> None:
    cfg = load_config(vars(args))
    if args.action == "render":
        reel_dir = Path(args.target)
        out_path = Path(args.output) if args.output else None
        print(f"• rendering isolated reel folder {reel_dir} via Remotion...")
        out = reel_sb.render_reel_folder(cfg.video_dir, reel_dir, output_path=out_path)
        print(f"✓ Rendered Reel: {out}")
        return

    client = create_client(cfg)
    _, kb, out_dir, _ = _ensure_knowledge(client, cfg, args.target, args)
    reels_dir = out_dir / "reels"
    reels_dir.mkdir(parents=True, exist_ok=True)
    plan_path = reels_dir / "plan.json"

    if args.action == "plan" or not plan_path.exists() or args.force:
        print(f"• generating {args.count or cfg.reel_count} Instagram Reel concepts...")
        plan = reel_planner.plan_reels(client, cfg, kb, count=args.count)
        _write_json(plan_path, plan)
        reel_planner.write_reels_markdown(reels_dir / "plan.md", plan)
        print(f"✓ Reel plan ready: {reels_dir / 'plan.md'}")
    else:
        plan = _read_json(plan_path)

    if args.action == "storyboard":
        reels = plan.get("reels", [])
        if not reels:
            sys.exit("No reels found in plan — run `reels plan` first.")
        idx = max(0, min(len(reels) - 1, (args.index or 1) - 1))
        chosen = reels[idx]
        reel_folder = reels_dir / chosen["id"]
        (reel_folder / "assets" / "audio").mkdir(parents=True, exist_ok=True)
        (reel_folder / "assets" / "illustrations").mkdir(parents=True, exist_ok=True)

        voiceover_path = reel_folder / "assets" / "audio" / "voiceover.mp3"
        audio_file = ""
        duration_sec = args.duration or 45.0
        script_text = (chosen.get("voiceover_script") or "").strip()
        if not args.no_audio and script_text:
            print(f"• synthesizing voiceover ({cfg.reel_voice}) -> {voiceover_path}")
            vo_secs = reel_sb.synthesize_voiceover(
                client, cfg, script_text, voiceover_path, title=chosen.get("title", chosen["id"])
            )
            audio_file = "reel/audio/voiceover.mp3"
            duration_sec = args.duration if args.duration is not None else round(vo_secs + 4.0, 2)
            print(f"  ✓ voiceover duration: {vo_secs:.1f}s (target reel: {duration_sec:.1f}s)")

        print(f"• building Remotion storyboard for «{chosen['title']}»")
        sb = reel_sb.build_storyboard(
            client, cfg, chosen, duration_sec=duration_sec, audio_file=audio_file
        )
        _write_json(reel_folder / "reel.json", sb)
        (reel_folder / "caption.md").write_text(
            f"# {chosen.get('title', '')}\n\n{chosen.get('caption_instagram', '')}\n",
            encoding="utf-8",
        )
        print(f"✓ Isolated Reel folder created: {reel_folder}")


def cmd_courses(args) -> None:
    rows = kb_mod.load_course_table(Path(args.table))
    print(f"Loaded {len(rows)} courses from {args.table}:")
    for r in rows:
        print(f"  - [{r.get('status', '?')}] #{r.get('number', '-')} {r.get('title', '')} -> {r.get('source_pdf', '')}")


def cmd_sfx(args) -> None:
    cfg = load_config(vars(args))
    pod_audio.fetch_sfx(cfg.sfx_dir, force=args.force)


def cmd_clean(args) -> None:
    cfg = load_config(vars(args))
    removed: list[Path] = []
    if cfg.cache_dir.exists():
        shutil.rmtree(cfg.cache_dir)
        removed.append(cfg.cache_dir)
    if args.all and cfg.output_dir.exists():
        shutil.rmtree(cfg.output_dir)
        removed.append(cfg.output_dir)
    if removed:
        print("✓ Cleaned:", ", ".join(str(p) for p in removed))
    else:
        print("Already clean.")


def cmd_sync(args) -> None:
    cfg = load_config(vars(args))
    folder_id = args.folder_id or cfg.gdrive_folder_id
    folder_name = args.folder_name or cfg.gdrive_folder_name
    src = Path(args.path) if args.path else cfg.output_dir
    print(f"• syncing {src} -> Google Drive ({folder_id or folder_name})")
    target_id, stats = gdrive_sync.sync_directory(src, folder_id, folder_name=folder_name)
    print(
        f"✓ Google Drive sync complete (https://drive.google.com/drive/folders/{target_id}): "
        f"{stats['uploaded']} uploaded, {stats['updated']} updated across {stats['folders']} folder(s)"
    )


def cmd_balance(args) -> None:
    cfg = load_config(vars(args))
    client = create_client(cfg)
    info = client.key_info() or {}
    for k, v in info.items():
        print(f"  {k}: {v}")


def main() -> None:
    p = argparse.ArgumentParser(prog="bizy", description="Bizy Content Studio CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    pk = sub.add_parser("knowledge", help="Extract PDF & build shared course knowledge base")
    pk.add_argument("pdf")
    pk.add_argument("--course-number", type=int)
    pk.add_argument("--course-title")
    pk.add_argument("--episodes", type=int)
    pk.add_argument("--ocr", choices=["auto", "always", "never"], default="auto")
    pk.add_argument("--force", action="store_true")
    pk.set_defaults(fn=cmd_knowledge)

    pp = sub.add_parser("podcast", help="Generate conversational Persian podcast (Ira Glass + Multi-Speaker TTS)")
    pp.add_argument("action", choices=["script", "audio", "run"])
    pp.add_argument("pdf")
    pp.add_argument("--course-number", type=int)
    pp.add_argument("--course-title")
    pp.add_argument("--episodes", type=int)
    pp.add_argument("--sections", help="Comma-separated episode numbers, e.g. 1 or 1,2")
    pp.add_argument("--instructions", default="")
    pp.add_argument("--no-coverage", action="store_true", help="Skip COVERAGE_MODEL booklet coverage audit pass")
    pp.add_argument("--no-polish", action="store_true")
    pp.add_argument("--no-sfx", action="store_true")
    pp.add_argument("--no-sponsor", action="store_true")
    pp.add_argument("--rewrite", action="store_true")
    pp.add_argument("--force", action="store_true")
    pp.set_defaults(fn=cmd_podcast)

    pr = sub.add_parser("reels", help="Plan, storyboard, and render Instagram Reels")
    pr.add_argument("action", choices=["plan", "storyboard", "render"])
    pr.add_argument("target", help="PDF path (for plan/storyboard) or reel folder path (for render)")
    pr.add_argument("output", nargs="?", help="Optional output MP4 path (for render; defaults to <reel_dir>/final.mp4)")
    pr.add_argument("--course-number", type=int)
    pr.add_argument("--count", type=int)
    pr.add_argument("--index", type=int, default=1)
    pr.add_argument("--duration", type=float, default=None, help="Override target reel duration in seconds")
    pr.add_argument("--no-audio", action="store_true", help="Skip TTS voiceover synthesis during storyboard generation")
    pr.add_argument("--force", action="store_true")
    pr.set_defaults(fn=cmd_reels)

    pc = sub.add_parser("courses", help="Inspect structured course table (.json or .csv)")
    pc.add_argument("table")
    pc.set_defaults(fn=cmd_courses)

    ps = sub.add_parser("sfx", help="Download default podcast sound effects")
    ps.add_argument("--force", action="store_true")
    ps.set_defaults(fn=cmd_sfx)

    pcl = sub.add_parser("clean", help="Delete ephemeral .cache/ (pass --all to also wipe output/)")
    pcl.add_argument("--all", action="store_true", help="Also remove generated output/ directory")
    pcl.set_defaults(fn=cmd_clean)

    psy = sub.add_parser("sync", help="Upload/sync unified output/ (or a custom path) to Google Drive")
    psy.add_argument("path", nargs="?", help="Local folder to sync (defaults to output/)")
    psy.add_argument("--folder-id", help="Target Google Drive folder ID (optional; auto-discovers by name if unset)")
    psy.add_argument("--folder-name", help="Target Google Drive folder name (defaults to GDRIVE_FOLDER_NAME)")
    psy.set_defaults(fn=cmd_sync)

    pb = sub.add_parser("balance", help="Check active provider / key status")
    pb.set_defaults(fn=cmd_balance)

    args = p.parse_args()
    try:
        args.fn(args)
    except BudgetExceeded as e:
        sys.exit(f"\n✗ {e}")
    except KeyboardInterrupt:
        sys.exit("\ninterrupted")


if __name__ == "__main__":
    main()
