# Bizy Content Studio (بیزی)

استودیوی یکپارچه‌ی تولید محتوای **بیزی** (پادکست MBA کست‌باکس + ریلزهای انیمیشنی اینستاگرام) با معماری تمیز و **خروجی یکپارچه** در `output/`.

## ساختار پروژه

```text
bizy/
├── .agents/skills/
│   └── bizy-podcast-storytelling/   # اسکیل داستان‌سرایی (Ira Glass Two-Tape + لحن فارسی و TTS)
├── content/                         # ورودی‌ها و تمپلیت‌های ثابت
│   ├── booklets/                    # جزوه‌های MBA (فایل‌های PDF ورودی)
│   ├── courses/                     # جدول‌های درسی (.json / .csv)
│   └── reels/01-idea-vs-money/      # نمونه‌ی دمو ریلز
├── output/                          # همه‌ی خروجی‌های تولیدشده یکجا (به تفکیک هر درس)
│   └── 01-bussiness_model_full/
│       ├── knowledge.json           # دانش مشترک استخراج‌شده (پادکست + ریلز)
│       ├── podcasts/                # خروجی کامل پادکست (MP3 + ترنسکریپت + اسکریپت JSON)
│       │   ├── 01 - <عنوان>.mp3
│       │   ├── transcript.md
│       │   └── scripts/episode_01.json
│       └── reels/                   # خروجی کامل ریلزهای همین درس
│           ├── plan.md
│           ├── plan.json
│           └── <reel-slug>/         # reel.json · caption.md · assets/ · final.mp4
├── .cache/                          # کش موقت OCR و TTS (قابل پاک‌سازی با bizy clean)
├── engine/                          # موتور تولید (کد پایتون + موتور ویدیوی Remotion)
│   ├── python/bizy/                 # core (Gemini Direct + OpenRouter) · knowledge · podcast · instagram
│   ├── video/                       # موتور انیمیشن Remotion
│   └── assets/sfx/                  # افکت‌های صوتی مشترک پادکست
└── tests/                           # تست‌های خودکار پایپ‌لاین (unittest)
```

## پایپ‌لاین تولید (یک کلید Google API برای کل چرخه)

1. **استخراج بدون میس شدن:** `PyMuPDF` + تشخیص خودکار صفحات نمودار/تصویر و فونت خراب (`gemini-3.5-flash-lite`) + استخراج **Map-Reduce** (`gemini-4-neon`).
2. **نویسندگی ۳ مرحله‌ای با اسکیل داستان‌سرایی (`.agents/skills/bizy-podcast-storytelling/SKILL.md`):**
   - **Draft** (`gemini-4-neon`) با ساختار داستانی Ira Glass و نقش‌های بالغ (**امیر** = `Guide`، **تینا** = `Skeptic`).
   - **Coverage Audit** (`gemini-4-neon`) برای اطمینان از حذف نشدن هیچ نکته جزوه.
   - **Spoken Persian Polish** (`gemini-4-neon`) برای لحن طبیعی فارسی و تگ‌های آرام استودیویی.
3. **صدای Multi-Speaker نیتیو (`gemini-3.8-flash-tts`):** هر صحنه (۴ تا ۶ نوبت امیر `Achird` و تینا `Sulafat` کنار هم) در یک درخواست واحد با `google-genai` (`v1beta`, `store=False`) تولید و با FFmpeg در `-16 LUFS` مستر می‌شود.

## راه‌اندازی و دستورات اصلی

```bash
# راه‌اندازی روی سیستم جدید
cp .env.example .env   # قرار دادن GOOGLE_API_KEY
uv venv .venv && uv pip install --python .venv/bin/python -e .
.venv/bin/python tests/test_bizy_fixes.py -v

# ۱. استخراج دانش مشترک از جزوه -> output/<course>/knowledge.json
.venv/bin/python -m bizy knowledge "content/booklets/Bussiness_model_full (1).pdf" --course-number 1

# ۲. ساخت قسمت اول پادکست -> output/<course>/podcasts/
.venv/bin/python -m bizy podcast run "content/booklets/Bussiness_model_full (1).pdf" --course-number 1 --sections 1

# ۳. ایده‌پردازی و ساخت ریلز -> output/<course>/reels/
.venv/bin/python -m bizy reels plan "content/booklets/Bussiness_model_full (1).pdf" --course-number 1 --count 8
.venv/bin/python -m bizy reels storyboard "content/booklets/Bussiness_model_full (1).pdf" --course-number 1 --index 1
.venv/bin/python -m bizy reels render output/01-bussiness_model_full/reels/<reel-slug>

# ۴. همگام‌سازی خودکار خروجی‌ها با Google Drive (پادکست‌ها، ترنسکریپت‌ها و ریلزها)
.venv/bin/python -m bizy sync

# ۵. پاک‌سازی فایل‌های موقت کش (.cache/)
.venv/bin/python -m bizy clean
```
