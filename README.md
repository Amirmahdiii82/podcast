# Bizy Content Studio (بیزی)

استودیوی یکپارچه‌ی تولید محتوای **بیزی** با معماری کاملاً تفکیک‌شده: هرچه **محتوا و خروجی** هست توی `content/` و هرچه **کد و موتور تولید** هست توی `engine/`.

## ساختار پروژه

```text
bizy/
├── content/                        # همه‌ی محتواها و خروجی‌های نهایی (یکجا و مرتب)
│   ├── booklets/                   # جزوه‌های MBA (ورودی PDF)
│   ├── courses/                    # جدول‌های درسی و سرفصل‌ها (.json / .csv)
│   ├── podcasts/                   # تمام اپیزودهای خروجی کست‌باکس (قدیمی + جدید، یکجا)
│   └── reels/                      # هر ویدیو/ریلز در یک پوشه‌ی کاملاً مستقل!
│       └── 01-idea-vs-money/
│           ├── reel.json           # استوری‌بورد و کد صحنه‌بندی این ویدیو
│           ├── caption.md          # کپشن و پل کست‌باکس این ویدیو
│           ├── assets/             # صدا و استیکرهای اختصاصی همین ویدیو
│           └── final.mp4           # خروجی رندر شده همین ریلز
└── engine/                         # تمام کدهای تولید محتوا و موتور انیمیشن
    ├── python/bizy/                # core · knowledge · podcast (Model B) · instagram
    ├── video/                      # موتور انیمیشن Remotion (تمپلیت‌ها، فونت و SFX مشترک)
    ├── assets/sfx/                 # افکت‌های صوتی مشترک پادکست
    └── work/                       # کش و فایل‌های میانی (کاملاً جدا از content/)
```

## دستورات اصلی

```bash
# بررسی جدول درس‌ها
PYTHONPATH=engine/python .venv/bin/python -m bizy courses content/courses/courses.example.json

# استخراج دانش مشترک از جزوه
PYTHONPATH=engine/python .venv/bin/python -m bizy knowledge content/booklets/Bussiness_model_full.pdf --course-number 1

# ساخت قسمت اول پادکست مدل B (خروجی مستقیم در content/podcasts/)
PYTHONPATH=engine/python .venv/bin/python -m bizy podcast run content/booklets/Bussiness_model_full.pdf --course-number 1 --sections 1

# ایده‌پردازی ریلز و ساخت پوشه‌ی مستقل برای ریلز شماره ۱
PYTHONPATH=engine/python .venv/bin/python -m bizy reels plan content/booklets/Bussiness_model_full.pdf --count 8
PYTHONPATH=engine/python .venv/bin/python -m bizy reels storyboard content/booklets/Bussiness_model_full.pdf --index 1

# رندر کردن هر پوشه‌ی ریلز -> content/reels/<slug>/final.mp4
PYTHONPATH=engine/python .venv/bin/python -m bizy reels render content/reels/01-idea-vs-money
# یا مستقیم از داخل engine/video:
cd engine/video && npm run render -- content/reels/01-idea-vs-money
```
