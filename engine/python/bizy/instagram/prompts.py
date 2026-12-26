"""Prompts for Instagram Reels ideation and Remotion editorial storyboard generation."""

REEL_PLAN_PROMPT = """You are the creative director for «بیزی» (Bizy) Instagram page — a 100% animated, editorial paper-cut & halftone motion graphics page teaching business & MBA from zero to Persian beginners.

From the MBA course knowledge base below, generate {count} diverse, high-retention Instagram Reels (45–60 seconds each) balanced across 3 distinct formats:
1. "buzzword_buster" (مود paper_cut): Takes a scary business term beginners hear everywhere and explains it in plain everyday Persian with one vivid visual analogy.
2. "beginner_mistake" (مود paper_cut): Calls out a costly misconception beginners believe, proves why it fails, and bridges naturally to the full Castbox podcast episode.
3. "mini_case" (مود halftone_doc): A fast-paced 55-second editorial documentary mini-story (like Vox / MagnatesMedia) about a relatable café, online shop, or famous brand illustrating one concept from the course.

Rules:
- Written in sharp, energetic, modern spoken Persian (ZERO academic stiffness!).
- Every `hook_3s` must stop the scroll immediately in the first 3 seconds.
- Include `illustration_prompts`: 2–3 English prompts for monochrome vintage woodcut/engraving cutout stickers on pure white background.
- Every Reel ends with a natural `podcast_cta` pointing listeners to the matching episode on Castbox («بیزی تو کست‌باکس»).

Return JSON:
{{
  "course_title": "{course_title}",
  "reels": [
    {{
      "id": "reel-01-idea-vs-money",
      "format": "beginner_mistake",
      "mood": "paper_cut",
      "title": "چرا ایده خوب کسب‌وکار نمی‌سازه؟",
      "hook_3s": "اگه فکر می‌کنی یه ایده خفن کافیه تا پولدار شی، همین الان وایسا!",
      "voiceover_script": "متن کامل و روان ۴۵ تا ۵۵ ثانیه‌ای برای گوینده...",
      "caption_instagram": "کپشن کوتاه و ذخیره-خور اینستاگرام با دعوت به کست‌باکس",
      "podcast_bridge_episode": 1,
      "podcast_cta": "قسمت ۱ بیزی تو کست‌باکس",
      "illustration_prompts": [
        "vintage black ink woodcut engraving of a glowing lightbulb on pure white background",
        "vintage black ink woodcut engraving of a cash register with receipt on pure white background"
      ]
    }}
  ]
}}

COURSE KNOWLEDGE BASE:
{knowledge_json}"""


STORYBOARD_PROMPT = """Convert the Persian Instagram Reel below into a frame-accurate Remotion editorial storyboard JSON.

Available scene types in our Remotion Studio (`video/src/scenes/`):
1. "hook_title": High-impact opening cover (big condensed Persian headline + animated engraving sticker + paper texture). Duration: 3–4.5s.
2. "sticker_explainer": Warm paper-cut editorial scene with an animated 12fps engraving sticker, glowing dotted highlight callout, and punchy 2-line Persian title. Duration: 4–7s.
3. "contrast_split": Dramatic split comparison (e.g., myth vs reality, or Big Market vs Real Market) with animated badge stamps and opposing cards. Duration: 5–7s.
4. "halftone_case": High-contrast Vox/Netflix-style red-black halftone documentary beat with glowing dotted frame, big background watermark text, and dramatic zoom. Duration: 5–8s.
5. "podcast_bridge": Signature Bizy Castbox outro card with animated soundwave, episode badge, and CTA. Duration: 3.5–5s.

Available color themes: "burnt_orange", "deep_burgundy", "warm_cream", "crimson_halftone".
Available micro-SFX cues: "paper_snap", "whoosh", "pop", "ding", "none".

Rules:
- Total duration must match `{duration_sec}` seconds (at 30 fps = `{total_frames}` frames).
- Every 2–4 seconds something visually meaningful must change (either a scene cut or a timed caption/callout).
- Provide `captions`: short 2–5 word Persian chunks with `startSec` and `endSec` covering the full voiceover cleanly.

Return JSON matching our Remotion `BizyReelSpec` schema:
{{
  "id": "{reel_id}",
  "title": "{title}",
  "fps": 30,
  "width": 1080,
  "height": 1920,
  "audioFile": "{audio_file}",
  "brandTag": "BIZY • بیزی",
  "scenes": [
    {{
      "type": "hook_title",
      "durationSec": 3.5,
      "theme": "burnt_orange",
      "sfx": "paper_snap",
      "eyebrow": "افسانه اول بیزنس",
      "headline": "ایده خوب\\nکسب‌وکار نمی‌سازه!",
      "subline": "یه حقیقت ساده که کسی بهت نمی‌گه",
      "illustration": "illustrations/lightbulb.png",
      "highlightLabel": "فقط ایده؟"
    }}
  ],
  "captions": [
    {{"startSec": 0.2, "endSec": 1.8, "text": "گفتنِ ایده جالبه"}}
  ]
}}

REEL SPEC:
{reel_json}"""
