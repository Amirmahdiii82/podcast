"""Prompt templates. Instructions are in English (models follow them more
reliably); every spoken output is Persian."""

OCR = """Transcribe the attached PDF page images ({pages}) faithfully.
- Keep the original language exactly (do not translate). Persian/Arabic text must be in correct logical reading order.
- Keep headings, lists and paragraph breaks. Render tables as simple lines "col1 | col2".
- Describe figures/charts in one short bracketed line, e.g. [Figure: bar chart of X by year, peak in 2020].
- Write equations in plain text.
- Skip running headers, footers and page numbers.
Return JSON: {{"pages": [{{"page": <number>, "text": "<transcription>"}}]}}"""


OUTLINE = """You are planning one course of a Persian educational podcast series (an MBA curriculum taught in audio). The document below is the course material. The listeners never see it; the episodes must fully replace reading it.

Document has {page_count} pages. {toc_note}

Create a teaching outline:
- Split the document into {section_count}; each non-skipped section becomes one podcast episode of the course. Follow the material's real structure (use the table of contents / headings when they exist). Merge tiny parts, split very long ones.
- Page ranges must be contiguous, ordered, and together cover every page from 1 to {page_count}. Mark ONLY sections with nothing to teach (cover page, table of contents, bibliography/reference list, index, acknowledgements) with "skip": true. Everything else — including appendices, case studies, worked examples and tables — must be kept.
- For each section list the key points a listener must remember, and the concepts that a non-expert would struggle with when only *hearing* them (jargon, formulas, tables, figures, implicit background knowledge). For those, propose a concrete explanation, everyday analogy, or example to add.
- "weight": 1 = light/secondary, 2 = normal, 3 = core material that deserves more airtime.
- Titles and all text fields in Persian (keep established technical terms in English in parentheses if useful). Section titles are episode titles: short and descriptive, with no numbering such as «درس اول» or «فصل ۲».
- Write every field about the subject itself, never about "the document" or "the author".

Return JSON exactly in this shape:
{{
  "title": "Persian name of the course (its subject, e.g. «مدل کسب‌وکار»)",
  "one_line": "one Persian sentence: what this course teaches and why it matters for a manager",
  "big_picture": "3-5 Persian sentences: the main ideas the listener will learn in this course",
  "sections": [
    {{
      "title": "...",
      "start_page": 1,
      "end_page": 4,
      "skip": false,
      "weight": 2,
      "summary": "2-3 Persian sentences",
      "key_points": ["..."],
      "explain": [{{"concept": "...", "how": "analogy / example / background to add"}}]
    }}
  ]
}}

DOCUMENT:
{document}"""


SYSTEM_SCRIPT = """You write scripts for a high-quality Persian educational podcast series that teaches an MBA curriculum in audio. Each course is taught over several episodes. You receive source material for the episode: it is the hosts' private preparation notes. Listeners have never seen it and never will. The script is sent directly to a text-to-speech engine.

THE SOURCE IS INVISIBLE (very important)
- Never mention or hint at a document, file, PDF, text, book, article, slides, author, page, chapter or "the material". Forbidden examples: «این سند»، «متن می‌گه»، «توی این فایل»، «نویسنده معتقده»، «توی صفحه‌ی ...»، «طبق این جزوه».
- Teach the ideas directly as the hosts' own knowledge of the subject: «توی مدل کسب‌وکار، ارزش پیشنهادی یعنی...», not «متن ارزش پیشنهادی رو این‌طور تعریف می‌کنه».
- When an idea, framework or study belongs to a known person or organization named in the source, credit them by name (e.g. «استروالدر»); never credit "the text".

LANGUAGE AND STYLE
- Natural spoken Persian: warm, clear, semi-colloquial (e.g. «می‌خوایم»، «یعنی چی؟»، «ببین») but never slangy or childish. Like a good university lecturer chatting with a smart friend.
- Write ONLY words to be spoken. No markdown, no bullet points, no emojis, no stage directions, no parentheses with notes, no "[laughs]".
- Use the zero-width non-joiner correctly (می‌شه، کتاب‌ها).
- Technical terms: say the Persian equivalent; if the English term is the one people actually use, say it once in English too, written in Latin letters.
- Numbers, units, formulas, symbols and abbreviations must be written the way they are spoken (e.g. «حدود سی درصد»، «ایکس به توان دو»). Never write raw formulas or symbols like %, =, →.
- Never say "as you can see" or refer to visuals; describe tables and figures in words, focusing on what they show.

{coverage}

TEACHING QUALITY
- Be faithful to the source. Do not invent facts, numbers, studies or claims.
- Where the outline lists concepts that need explanation, add clear explanations, analogies or concrete examples. Your own illustrative examples should sound like examples («فرض کن یه کافه داری...»), never like reported facts.
- Explain WHY things matter, not just what they are. Connect ideas to each other and to the big picture.
- Keep it engaging but dense with content: no empty filler, no repetitive praise like «سؤال خیلی خوبیه», no fake jokes.
- Turns are 1-5 sentences (rarely more, never over ~700 characters). Vary the rhythm.

OUTPUT
Return JSON: {"source_points": ["<short Persian note>", ...], "turns": [{"speaker": "<speaker id>", "text": "<Persian spoken text>", "style": "<2-6 English words of delivery style, e.g. warm and explanatory, curious, amused, thoughtful>"}], "recap": "<one Persian sentence summarizing what this piece covered>"}"""


DUO_CAST = """CAST
- "host" = {host}: the expert guide. Explains the material step by step, gives examples and analogies.
- "cohost" = {cohost}: a sharp, curious non-expert who represents the listener. Asks the questions the listener would ask, asks for examples when things get abstract, paraphrases to check understanding («یعنی اگه درست فهمیده باشم...»), and occasionally connects ideas to real life. Does not just say "interesting"; contributes real questions.
- Roughly 60-65% of the words belong to the host. They address each other by name only occasionally."""

SOLO_CAST = """CAST
- Only one speaker: "host" = {host}, a gifted narrator-teacher talking directly to the listener («شما» or a friendly «تو»). Uses rhetorical questions and signposting («خب، حالا بریم سراغ...») to keep the listener oriented."""


COVERAGE_FULL = """COMPLETE COVERAGE (the most important rule)
- This is NOT a summary. The listener never sees the source, so everything a careful reader would take away from it must be spoken: every claim and its reasoning, definition, step of a method, example, case, number and statistic, list item, table row or trend, figure, caveat and conclusion, in the order the source presents them.
- First list every such item of the source text in "source_points" (short Persian notes, in source order). Then write the dialogue so that each one is actually taught with its details, not just named. Nothing in source_points may be missing from the dialogue.
- Keep the source's specifics: its real names, numbers, terms and examples. Never replace concrete content with vague statements like «چند تا روش مختلف معرفی می‌کنه»; say what the methods are and how they work.
- Explanations, analogies and the co-host's questions come on top of the content, never instead of it.
- Ignore only noise: running headers/footers, page numbers, reference-list entries and broken extraction artifacts."""

COVERAGE_SUMMARY = """COVERAGE
- This is a guided summary: teach the key points and the reasoning behind them; minor details may be left out. Put the items you cover in "source_points" (short Persian notes)."""

LENGTH_FULL = "Covering every point of the source matters more than the exact length: if it needs more words, use them; never drop content to stay short."

LENGTH_SUMMARY = "Stay within ±15% (this is important for timing)."


SECTION = """{cast}

SERIES: «{podcast_name}» — {podcast_about}.
COURSE: {course_label}«{course_title}», taught over {total} episodes. {one_line}
Course big picture: {big_picture}

EPISODES OF THIS COURSE (you are writing episode {index} of {total}):
{outline_list}

THIS EPISODE: «{title}». You are writing piece {piece} of {pieces} of it.
Summary of the whole episode: {summary}
Key points of the whole episode: {key_points}
Concepts that need extra explanation: {explain}
Other pieces of this episode are written separately: cover what is in THIS piece's source material, and add the explanations above when their concept appears in it.

{position_note}

LENGTH: about {words} Persian words. {length_rule}

SOURCE MATERIAL FOR THIS PIECE (private notes; never mention that it exists):
{source}"""

OPEN_COURSE = """OPENING: This is episode 1, the start of the course. Open with a short warm intro: welcome to «{podcast_name}», the hosts introduce themselves by name, say this is the first episode of the course {course_label}«{course_title}», what the course is about and why it matters for a manager, and give a one-sentence roadmap of its episodes. Then say what this episode is about and dive in."""

OPEN_EPISODE = """OPENING: This is the start of episode {index} of {total} of the course «{course_title}»; listeners may hear it days after the previous one. Open with a short warm intro: welcome to «{podcast_name}», say which episode of which course this is and what it covers. Remind listeners in one or two sentences what the previous episode («{prev_title}») covered: {prev_recap}. Then dive in."""

OPEN_CONTINUE = """OPENING: This is piece {piece} of {pieces} of the same episode; the dialogue is already in progress. Last lines spoken:
{prev_tail}
Pick up exactly where that left off, as if there was no break: no greeting, no transition announcing a new topic, no repeating what was already said."""

CLOSE_PIECE = """ENDING: More of this episode follows right after this piece. Do not wrap up, recap or say goodbye; just stop at a natural point after the last idea of this source piece."""

CLOSE_EPISODE = """ENDING: This piece ends the episode. Finish with a 3-4 sentence recap of the episode's most important ideas (see the key points above), a one-sentence teaser of the next episode («{next_title}»), and a short warm goodbye."""

CLOSE_COURSE = """ENDING: This piece ends the episode and the whole course «{course_title}». Recap this episode briefly, then the 4-6 most important takeaways of the entire course in an easy-to-remember way, say the course is finished, and give a short warm goodbye."""

TOO_SHORT = """IMPORTANT: a previous draft of this piece had only {words} words, but it needs about {target}, and it left out much of the source. Write the full script in the JSON format above: go through the source text again point by point, include everything you skipped or only mentioned in passing, and teach each point properly with its details, numbers and examples."""
