"""Unified CLI for Bizy Content Studio.

Examples:
  PYTHONPATH=engine/python .venv/bin/python -m bizy knowledge content/booklets/Bussiness_model_full.pdf --course-number 1
  PYTHONPATH=engine/python .venv/bin/python -m bizy podcast run content/booklets/Bussiness_model_full.pdf --course-number 1
  PYTHONPATH=engine/python .venv/bin/python -m bizy reels plan content/booklets/Bussiness_model_full.pdf --count 8
  PYTHONPATH=engine/python .venv/bin/python -m bizy reels render content/reels/01-idea-vs-money
  PYTHONPATH=engine/python .venv/bin/python -m bizy courses content/courses/courses.example.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bizy.core import BudgetExceeded, OpenRouter, load_config
from bizy.instagram import planner as reel_planner
from bizy.instagram import storyboard as reel_sb
from bizy.knowledge import courses as kb_mod
from bizy.knowledge import extract_pdf
from bizy.podcast import audio as pod_audio
from bizy.podcast import writer as pod_writer


def _work_dir(pdf: str, work_root: Path) -> Path:
    d = work_root / Path(pdf).stem
    (d / "cache").mkdir(parents=True, exist_ok=True)
    return d


def _read_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def _write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _ensure_knowledge(client: OpenRouter, cfg, pdf: str, args) -> tuple[dict, dict]:
    wd = _work_dir(pdf, cfg.work_dir)
    ex_path, kb_path = wd / "cache" / "extracted.json", wd / "knowledge.json"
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
    return extracted, kb


def cmd_knowledge(args) -> None:
    cfg = load_config(vars(args))
    client = OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    _, kb = _ensure_knowledge(client, cfg, args.pdf, args)
    active = [e for e in kb["episodes"] if not e.get("skip")]
    print(f"\n✓ Course «{kb.get('title')}»: {len(active)} podcast episodes, {len(kb.get('concepts', []))} Reel concepts")
    for i, ep in enumerate(active, 1):
        print(f"  {i:02d}. {ep['title']} (p{ep['start_page']}-{ep['end_page']}) — {ep.get('hook_question', '')}")
    print(f"\nSaved to {_work_dir(args.pdf, cfg.work_dir) / 'knowledge.json'}")


def cmd_podcast(args) -> None:
    cfg = load_config(vars(args))
    client = OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    wd = _work_dir(args.pdf, cfg.work_dir)
    extracted, kb = _ensure_knowledge(client, cfg, args.pdf, args)
    active = [e for e in kb["episodes"] if not e.get("skip")]
    scripts_dir = wd / "podcast_scripts"
    scripts_dir.mkdir(exist_ok=True)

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
                    client, cfg, kb, extracted["pages"], idx, prev, skip_polish=args.no_polish
                )
                _write_json(path, prev)
            episodes.append(prev)
        pod_writer.write_transcript_md(wd / "podcast_transcript.md", kb, episodes, cfg.speaker_names)
        print(f"✓ transcript: {wd / 'podcast_transcript.md'}")

    if args.action in ("audio", "run"):
        if not episodes:
            episodes = [_read_json(p) for p in sorted(scripts_dir.glob("episode_*.json"))]
        if args.sections:
            wanted = {int(x) for x in args.sections.split(",")}
            episodes = [e for e in episodes if e["index"] in wanted]
        if not episodes:
            sys.exit("No scripts found — run `podcast script` first.")
        jobs = pod_audio.plan_jobs(episodes, cfg)
        cache = wd / "cache" / "tts"
        pod_audio.render_jobs(client, cfg, jobs, cache)
        num = kb.get("course_number")
        folder = f"{int(num):02d} - {pod_audio.safe_name(kb.get('title', 'course'))}" if num else pod_audio.safe_name(kb.get("title", "course"))
        dest = cfg.content_dir / "podcasts" / folder
        pod_audio.assemble_episodes(episodes, jobs, cache, dest, kb.get("title", cfg.podcast_name), cfg)
        print(f"\n✓ Castbox episodes ready in {dest}")


def cmd_reels(args) -> None:
    cfg = load_config(vars(args))
    if args.action == "render":
        reel_dir = Path(args.target)
        print(f"• rendering isolated reel folder {reel_dir} via Remotion...")
        out = reel_sb.render_reel_folder(cfg.video_dir, reel_dir)
        print(f"✓ Rendered Reel: {out}")
        return

    client = OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    wd = _work_dir(args.target, cfg.work_dir)
    _, kb = _ensure_knowledge(client, cfg, args.target, args)
    plan_path = wd / "reels_plan.json"
    if args.action == "plan" or not plan_path.exists() or args.force:
        print(f"• generating {args.count or cfg.reel_count} Instagram Reel concepts...")
        plan = reel_planner.plan_reels(client, cfg, kb, count=args.count)
        _write_json(plan_path, plan)
        reel_planner.write_reels_markdown(wd / "reels_plan.md", plan)
        print(f"✓ Reel plan ready: {wd / 'reels_plan.md'}")
    else:
        plan = _read_json(plan_path)

    if args.action == "storyboard":
        reels = plan.get("reels", [])
        idx = max(0, min(len(reels) - 1, (args.index or 1) - 1))
        chosen = reels[idx]
        print(f"• building Remotion storyboard for «{chosen['title']}»")
        sb = reel_sb.build_storyboard(
            client, cfg, chosen, duration_sec=args.duration or 45.0, audio_file="reel/audio/voiceover.mp3"
        )
        reel_folder = cfg.content_dir / "reels" / chosen["id"]
        (reel_folder / "assets" / "audio").mkdir(parents=True, exist_ok=True)
        (reel_folder / "assets" / "illustrations").mkdir(parents=True, exist_ok=True)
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


def cmd_balance(args) -> None:
    cfg = load_config(vars(args))
    client = OpenRouter(cfg.openrouter_api_key, cfg.max_cost)
    info = client.key_info() or {}
    for k in ("label", "usage", "limit", "limit_remaining", "usage_daily", "usage_monthly"):
        print(f"  {k}: {info.get(k)}")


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

    pp = sub.add_parser("podcast", help="Generate Model-B conversational Persian podcast")
    pp.add_argument("action", choices=["script", "audio", "run"])
    pp.add_argument("pdf")
    pp.add_argument("--course-number", type=int)
    pp.add_argument("--course-title")
    pp.add_argument("--episodes", type=int)
    pp.add_argument("--sections", help="Comma-separated episode numbers, e.g. 1 or 1,2")
    pp.add_argument("--instructions", default="")
    pp.add_argument("--no-polish", action="store_true")
    pp.add_argument("--no-sfx", action="store_true")
    pp.add_argument("--no-sponsor", action="store_true")
    pp.add_argument("--rewrite", action="store_true")
    pp.add_argument("--force", action="store_true")
    pp.set_defaults(fn=cmd_podcast)

    pr = sub.add_parser("reels", help="Plan, storyboard, and render Instagram Reels")
    pr.add_argument("action", choices=["plan", "storyboard", "render"])
    pr.add_argument("target", help="PDF path (for plan/storyboard) or storyboard JSON (for render)")
    pr.add_argument("output", nargs="?", help="Output MP4 path (for render)")
    pr.add_argument("--count", type=int)
    pr.add_argument("--index", type=int, default=1)
    pr.add_argument("--duration", type=float, default=45.0)
    pr.add_argument("--force", action="store_true")
    pr.set_defaults(fn=cmd_reels)

    pc = sub.add_parser("courses", help="Inspect structured course table (.json or .csv)")
    pc.add_argument("table")
    pc.set_defaults(fn=cmd_courses)

    ps = sub.add_parser("sfx", help="Download default podcast sound effects")
    ps.add_argument("--force", action="store_true")
    ps.set_defaults(fn=cmd_sfx)

    pb = sub.add_parser("balance", help="Check OpenRouter credit balance")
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
