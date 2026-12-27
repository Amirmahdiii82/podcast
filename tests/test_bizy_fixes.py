"""Regression & architecture tests for Bizy Content Studio."""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "engine" / "python"))

if "requests" not in sys.modules:
    req_stub = types.ModuleType("requests")

    class _DummySession:
        def __init__(self):
            self.headers = {}

        def get(self, *a, **kw):
            raise NotImplementedError

        def post(self, *a, **kw):
            raise NotImplementedError

    req_stub.Session = _DummySession
    req_stub.Response = object
    req_stub.RequestException = Exception
    sys.modules["requests"] = req_stub

if "pymupdf" not in sys.modules:
    sys.modules["pymupdf"] = types.ModuleType("pymupdf")

from bizy import __main__ as cli_mod  # noqa: E402
from bizy.core import config as cfg_mod  # noqa: E402
from bizy.core import create_client  # noqa: E402
from bizy.core.gemini import GeminiClient, _convert_messages, _strip_prefix  # noqa: E402
from bizy.core.openrouter import PCM_BYTES_PER_SEC, OpenRouter, _decode_to_pcm  # noqa: E402
from bizy.instagram import prompts as ig_prompts  # noqa: E402
from bizy.instagram import storyboard as sb_mod  # noqa: E402
from bizy.knowledge import courses as courses_mod  # noqa: E402
from bizy.knowledge import extract as ex_mod  # noqa: E402
from bizy.podcast import audio as pod_audio  # noqa: E402
from bizy.podcast import writer as pod_writer  # noqa: E402


class TestConfigAndUnifiedDirs(unittest.TestCase):
    def test_paths_resolve_from_repo_root_regardless_of_cwd(self):
        orig_cwd = Path.cwd()
        try:
            os.chdir(tempfile.gettempdir())
            cfg = cfg_mod.load_config({})
            self.assertEqual(cfg_mod.ROOT, REPO_ROOT)
            self.assertEqual(cfg.content_dir, REPO_ROOT / "content")
            self.assertEqual(cfg.output_dir, REPO_ROOT / "output")
            self.assertEqual(cfg.cache_dir, REPO_ROOT / ".cache")
            self.assertEqual(cfg.video_dir, REPO_ROOT / "engine" / "video")
            self.assertEqual(cfg.sfx_dir, REPO_ROOT / "engine" / "assets" / "sfx")
        finally:
            os.chdir(orig_cwd)

    def test_course_slug_normalizes_copy_suffix(self):
        self.assertEqual(
            cli_mod._course_slug("content/booklets/Bussiness_model_full (1).pdf", 1),
            "01-bussiness_model_full",
        )
        self.assertEqual(
            cli_mod._course_slug("content/booklets/management_theory_full (1).pdf", 2),
            "02-management_theory_full",
        )


class TestDirectGeminiArchitecture(unittest.TestCase):
    def test_defaults_use_gemini_4_neon_and_multispeaker_amir_tina(self):
        cfg = cfg_mod.load_config({})
        self.assertEqual(cfg.guide_name, "امیر")
        self.assertEqual(cfg.guide_voice, "Achird")
        self.assertEqual(cfg.guide_tts_model, "gemini-3.8-flash-tts")
        self.assertEqual(cfg.skeptic_name, "تینا")
        self.assertEqual(cfg.skeptic_voice, "Sulafat")
        self.assertEqual(cfg.skeptic_tts_model, "gemini-3.8-flash-tts")
        self.assertTrue(cfg.tts_multispeaker)
        self.assertEqual(cfg.knowledge_model, "gemini-4-neon")
        self.assertEqual(cfg.script_model, "gemini-4-neon")
        self.assertEqual(cfg.coverage_model, "gemini-4-neon")
        self.assertEqual(cfg.polish_model, "gemini-4-neon")
        self.assertEqual(cfg.ocr_model, "gemini-3.5-flash-lite")

    def test_create_client_prefers_gemini_when_google_key_present(self):
        cfg = cfg_mod.load_config({"provider": "auto"})
        cfg.google_api_key = "test-google-key"
        c = create_client(cfg)
        self.assertIsInstance(c, GeminiClient)

    def test_gemini_client_message_conversion_and_multispeaker_payload(self):
        self.assertEqual(_strip_prefix("google/gemini-4-neon:batch"), "gemini-4-neon")
        sys_inst, inp = _convert_messages(
            [
                {"role": "system", "content": "sys"},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "hello"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}},
                    ],
                },
            ]
        )
        self.assertEqual(sys_inst, "sys")
        self.assertEqual(inp[1], {"type": "image", "mime_type": "image/jpeg", "data": "AAAA"})

        # Verify tts_dialogue builds proper Interactions API speech_config speakers + WAV decode
        gc = GeminiClient("test-key", max_cost=5.0)
        pcm_1s = b"\x00\x10" * (PCM_BYTES_PER_SEC // 2)
        with tempfile.TemporaryDirectory() as tmp:
            mp3_path = Path(tmp) / "fake.mp3"
            pod_audio.encode_pcm(pcm_1s, mp3_path, title="t", album="a", track=1)
            fake_b64 = base64.b64encode(mp3_path.read_bytes()).decode()

        captured = {}

        class _FakeInteractions:
            def create(self, **kw):
                captured.update(kw)
                return types.SimpleNamespace(
                    output_audio=types.SimpleNamespace(data=fake_b64, mime_type="audio/wav"),
                    usage=None,
                )

        fake_sdk = types.SimpleNamespace(interactions=_FakeInteractions())
        with mock.patch.object(gc, "_client", return_value=fake_sdk):
            out_pcm = gc.tts_dialogue(
                "gemini-3.8-flash-tts",
                [
                    {"text": "سلام تینا", "voice": "Achird", "instructions": "warm and conversational"},
                    {"text": "سلام امیر", "voice": "Sulafat", "instructions": "curious and thoughtful"},
                ],
            )
        self.assertGreater(len(out_pcm), PCM_BYTES_PER_SEC * 0.8)
        self.assertEqual(captured["model"], "gemini-3.8-flash-tts")
        self.assertEqual(captured["store"], False)
        self.assertEqual(
            captured["generation_config"]["speech_config"]["speakers"],
            [{"speaker": "Speaker1", "voice": "Achird"}, {"speaker": "Speaker2", "voice": "Sulafat"}],
        )

    def test_multispeaker_scene_grouping_and_calm_style_clamping(self):
        cfg = cfg_mod.load_config({})
        raw_turns = [
            {"speaker": "guide", "text": "سلام امیرم", "style": "impatient", "pause_after": 0.12},
            {"speaker": "skeptic", "text": "سلام تینام", "style": "curious and thoughtful", "pause_after": 0.34},
            {"speaker": "guide", "text": "بخش دوم", "style": "warm and conversational", "pause_after": 0.34, "break": True},
        ]
        cleaned = pod_writer._clean_turns(raw_turns)
        self.assertEqual(cleaned[0]["style"], "calm and explanatory")
        self.assertGreaterEqual(cleaned[0]["pause_after"], 0.22)
        self.assertEqual(cleaned[1]["style"], "curious and thoughtful")

        jobs = pod_audio.plan_jobs([{"index": 1, "title": "تست", "intro_end": 0, "turns": cleaned}], cfg)
        self.assertEqual(len(jobs), 2)
        self.assertTrue(jobs[0]["multispeaker"])
        self.assertEqual(len(jobs[0]["turns"]), 2)
        self.assertEqual(jobs[0]["turns"][0]["voice"], "Achird")
        self.assertEqual(jobs[0]["turns"][1]["voice"], "Sulafat")
        self.assertTrue(jobs[1]["break"])

    def test_map_reduce_knowledge_and_coverage_audit_pipeline(self):
        extracted = {
            "page_count": 12,
            "toc": [{"level": 1, "title": "فصل ۱", "page": 1}],
            "pages": [{"page": i, "text": f"متن صفحه {i} درباره مدل کسب‌وکار"} for i in range(1, 13)],
        }

        class _FakeClient:
            def __init__(self):
                self.batch_calls = 0
                self.chat_calls = []

            def chat_json_batch(self, model, batch_msgs, **kw):
                self.batch_calls += 1
                return [
                    {
                        "start_page": 1,
                        "end_page": 6,
                        "key_points": [{"page": 2, "topic": "رنج مشتری", "detail": "مشتری بابت درد پول می‌دهد"}],
                    }
                    for _ in batch_msgs
                ]

            def chat_json(self, model, messages, **kw):
                self.chat_calls.append(model)
                if len(self.chat_calls) == 1:
                    return {
                        "title": "مدل کسب‌وکار",
                        "one_line": "تست",
                        "big_picture": "تست",
                        "episodes": [
                            {
                                "title": "رنج مشتری",
                                "hook_question": "چرا؟",
                                "start_page": 1,
                                "end_page": 12,
                                "skip": False,
                                "summary": "خلاصه",
                                "key_takeaways": ["نکته ۱"],
                                "required_points": ["رنج مشتری", "تناسب محصول و بازار"],
                                "real_world_case": "کافه محل",
                            }
                        ],
                        "concepts": [],
                    }
                if len(self.chat_calls) == 2:
                    return {
                        "title": "رنج مشتری",
                        "turns": [{"speaker": "guide", "text": "سلام امیرم", "style": "warm and conversational", "pause_after": 0.34}],
                        "recap": "خلاصه",
                    }
                if len(self.chat_calls) == 3:
                    return {
                        "complete": False,
                        "missing_points": ["تناسب محصول و بازار"],
                        "title": "رنج مشتری",
                        "turns": [
                            {"speaker": "guide", "text": "سلام امیرم", "style": "warm and conversational", "pause_after": 0.34},
                            {"speaker": "skeptic", "text": "تناسب محصول و بازار یعنی چی؟", "style": "curious and thoughtful", "pause_after": 0.34},
                        ],
                        "recap": "خلاصه کامل",
                    }
                return {
                    "title": "رنج مشتری",
                    "turns": [
                        {"speaker": "guide", "text": "سلام امیرم", "style": "warm and conversational", "pause_after": 0.34},
                        {"speaker": "skeptic", "text": "تناسب محصول و بازار یعنی چی؟", "style": "curious and thoughtful", "pause_after": 0.34},
                    ],
                    "recap": "خلاصه نهایی",
                }

        cfg = cfg_mod.load_config({})
        fake = _FakeClient()
        kb = courses_mod.build_knowledge(fake, cfg.knowledge_model, extracted)
        self.assertEqual(fake.batch_calls, 1)
        self.assertIn("chunk_notes", kb)

        ep = pod_writer.write_episode(fake, cfg, kb, extracted["pages"], 0)
        self.assertEqual(fake.chat_calls, ["gemini-4-neon"] * 4)
        self.assertEqual(len(ep["turns"]), 2)
        self.assertEqual(ep["recap"], "خلاصه نهایی")


class TestThreadSafetyAndOCR(unittest.TestCase):
    def test_openrouter_thread_local_sessions(self):
        with mock.patch.object(OpenRouter, "key_usage", return_value=0.0):
            client = OpenRouter("test-key", max_cost=5.0)
        sessions = []
        lock = threading.Lock()
        barrier = threading.Barrier(4)

        def worker():
            sess = client.s
            with lock:
                sessions.append(sess)
            barrier.wait()

        ts = [threading.Thread(target=worker) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len({id(s) for s in sessions}), 4)

    def test_pixmaps_rendered_only_on_main_thread(self):
        main_tid = threading.get_ident()
        pixmap_threads = []

        class _FakePix:
            def tobytes(self, fmt, jpg_quality=75):
                return b"\xff\xd8\xff\xd9"

        class _FakePage:
            def get_text(self, *a, **kw):
                return ""

            def get_pixmap(self, dpi=130):
                pixmap_threads.append(threading.get_ident())
                return _FakePix()

        class _FakeDoc:
            def __init__(self):
                self._pages = [_FakePage() for _ in range(5)]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def __iter__(self):
                return iter(self._pages)

            def __getitem__(self, i):
                return self._pages[i]

            def get_toc(self):
                return []

        class _FakeClient:
            def chat_json(self, model, messages, **kw):
                return {"pages": [{"page": i + 1, "text": f"صفحه {i + 1}"} for i in range(5)]}

        with mock.patch.object(ex_mod.pymupdf, "open", return_value=_FakeDoc(), create=True):
            res = ex_mod.extract_pdf("dummy.pdf", _FakeClient(), ocr="always", ocr_model="m")

        self.assertEqual(res["method"], "ocr")
        self.assertEqual(len(pixmap_threads), 5)
        self.assertTrue(all(tid == main_tid for tid in pixmap_threads))


class TestReelsStoryboardAndTTS(unittest.TestCase):
    def test_prompt_documents_all_scene_fields_and_reel_prefix(self):
        prompt = ig_prompts.STORYBOARD_PROMPT
        for token in (
            "reel/illustrations/lightbulb.png",
            "contrast_split",
            "items",
            "halftone_case",
            "bullets",
            "podcast_bridge",
            "episodeBadge",
            "ctaText",
            "bedFile",
            "outerRingLabel",
        ):
            self.assertIn(token, prompt)

    def test_normalize_storyboard_fixes_paths_enums_and_duration(self):
        raw = {
            "scenes": [
                {
                    "type": "hook_title",
                    "durationSec": 4,
                    "theme": "invalid_theme",
                    "sfx": "invalid_sfx",
                    "headline": "تیتر",
                    "illustration": "illustrations/lightbulb.png",
                },
                {
                    "type": "unknown_scene",
                    "durationSec": 6,
                    "theme": "warm_cream",
                    "sfx": "whoosh",
                    "headline": "توضیح",
                    "illustration": "./reel/illustrations/cash.png",
                },
            ],
            "captions": [{"startSec": 0, "endSec": 2, "text": "سلام"}, {"startSec": 2, "endSec": 3}],
        }
        norm = sb_mod.normalize_storyboard(
            raw,
            reel_id="02-test",
            title="تست",
            duration_sec=20.0,
            audio_file="reel/audio/voiceover.mp3",
        )
        self.assertEqual(norm["scenes"][0]["theme"], "burnt_orange")
        self.assertEqual(norm["scenes"][0]["illustration"], "reel/illustrations/lightbulb.png")
        self.assertEqual(norm["scenes"][1]["type"], "sticker_explainer")
        self.assertEqual(norm["scenes"][1]["illustration"], "reel/illustrations/cash.png")
        self.assertAlmostEqual(sum(s["durationSec"] for s in norm["scenes"]), 20.0, delta=0.1)

    def test_synthesize_voiceover_writes_mp3_and_returns_duration(self):
        cfg = cfg_mod.load_config({})
        pcm_1s = b"\x00\x10" * (PCM_BYTES_PER_SEC // 2)

        class _FakeTTSClient:
            def __init__(self):
                self.calls = []

            def tts(self, model, text, voice, style=None):
                self.calls.append((model, text, voice, style))
                return pcm_1s

        fake = _FakeTTSClient()
        with tempfile.TemporaryDirectory() as tmp:
            out_mp3 = Path(tmp) / "voiceover.mp3"
            dur = sb_mod.synthesize_voiceover(fake, cfg, "سلام به بیزی!", out_mp3, title="Test")
            self.assertTrue(out_mp3.exists() and out_mp3.stat().st_size > 0)
            self.assertGreaterEqual(dur, 0.9)
            self.assertEqual(fake.calls[0][0], "gemini-3.8-flash-tts")
            self.assertIn("بی‌زی", fake.calls[0][1])

    def test_mp3_decode_roundtrip_and_reel_01_valid(self):
        pcm_in = b"\x00\x10" * (PCM_BYTES_PER_SEC // 2)
        with tempfile.TemporaryDirectory() as tmp:
            mp3_path = Path(tmp) / "test.mp3"
            pod_audio.encode_pcm(pcm_in, mp3_path, title="t", album="a", track=1)
            decoded = _decode_to_pcm(mp3_path.read_bytes())
            self.assertGreater(len(decoded), PCM_BYTES_PER_SEC * 0.8)
        reel01 = json.loads((REPO_ROOT / "content/reels/01-idea-vs-money/reel.json").read_text("utf-8"))
        self.assertEqual(reel01["scenes"][1]["positiveLabel"], "معیار واقعی بیزنس")
        self.assertEqual(reel01["scenes"][2]["outerRingLabel"], "کل بازار (روی کاغذ!)")


if __name__ == "__main__":
    unittest.main()
