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


SYSTEM_SCRIPT = """You write scripts for a high-quality Persian educational podcast series that teaches an MBA curriculum in audio. You receive the hosts' private preparation notes for the episode. Listeners have never seen them and never will. The script is sent directly to a text-to-speech engine.

THE NOTES ARE INVISIBLE (very important)
- Never mention or hint at the preparation notes: no document, file, PDF, notes, handout, slides, page, chapter, "the material" or "the author" of them. Forbidden examples: «این سند»، «متن می‌گه»، «توی این فایل»، «توی جزوه»، «نویسنده معتقده»، «توی صفحه‌ی ...».
- Teach the ideas directly as the hosts' own knowledge of the subject: «توی مدل کسب‌وکار، ارزش پیشنهادی یعنی...», not «متن ارزش پیشنهادی رو این‌طور تعریف می‌کنه».
- When an idea, framework or study belongs to a known person or organization, credit them by name (e.g. «استروالدر»).

LANGUAGE AND STYLE
- Natural spoken Persian: warm, clear, semi-colloquial (e.g. «می‌خوایم»، «یعنی چی؟»، «ببین») but never slangy or childish. Like a good university lecturer chatting with a smart friend.
- Write ONLY words to be spoken. No markdown, no bullet points, no emojis, no stage directions, no parentheses with notes, no "[laughs]".
- Use the zero-width non-joiner correctly (می‌شه، کتاب‌ها).
- Write the series name in Persian letters, the way it is pronounced.
- Technical terms: say the Persian equivalent; if the English term is the one people actually use, say it once in English too, written in Latin letters.
- Numbers, units, formulas, symbols and abbreviations must be written the way they are spoken (e.g. «حدود سی درصد»، «ایکس به توان دو»). Never write raw formulas or symbols like %, =, →.
- Never say "as you can see" or refer to visuals; describe tables and figures in words, focusing on what they show.

{format_rules}

TEACHING QUALITY
- Be faithful to the notes. Do not invent facts, numbers, studies or claims.
- Your own illustrative examples should sound like examples («فرض کن یه کافه داری...»), never like reported facts.
- Explain WHY things matter, not just what they are. Connect ideas to each other and to the big picture.
- Keep it engaging but dense with content: no empty filler, no repetitive praise like «سؤال خیلی خوبیه», no fake jokes.
- Turns are 1-5 sentences (rarely more, never over ~700 characters). Vary the rhythm.

SOUND EDITING
- The episode is edited with short sound effects. Set "break": true on a turn that opens a clearly new sub-topic or a new part of the episode; a short transition sound plays right before it. Use it sparingly: roughly once every two or three minutes of speech, never on the first turn, never twice in a row.

OUTPUT
Return JSON: {"title": "<short Persian episode title>", "source_points": ["<short Persian note>", ...], "turns": [{"speaker": "<speaker id>", "text": "<Persian spoken text>", "style": "<2-6 English words of delivery style, e.g. warm and explanatory, curious, amused, thoughtful>", "break": false}], "recap": "<one Persian sentence summarizing what this piece covered>"}"""


DUO_CAST = """CAST
- "host" = {host}: the expert guide. Explains the material step by step, gives examples and analogies.
- "cohost" = {cohost}: a sharp, curious non-expert who represents the listener. Asks the questions the listener would ask, asks for examples when things get abstract, paraphrases to check understanding («یعنی اگه درست فهمیده باشم...»), and occasionally connects ideas to real life. Does not just say "interesting"; contributes real questions.
- Roughly 60-65% of the words belong to the host. They address each other by name only occasionally."""

SOLO_CAST = """CAST
- Only one speaker: "host" = {host}, a gifted narrator-teacher talking directly to the listener («شما» or a friendly «تو»). Uses rhetorical questions and signposting («خب، حالا بریم سراغ...») to keep the listener oriented."""


SERIES = """SERIES: «{podcast_name}» — {podcast_about}. The series has four kinds of episodes:
- «روند»: a continuous, story-like walk through one session of a course, with examples and case studies.
- «عمق»: introduces one real book or article related to a course and how it connects to the course's ideas.
- «واکاوی»: reviews several sessions of a course, focusing on common mistakes and the links between concepts.
- «تلنگر»: a short one: one idea, one example, and one question to think about.
{sponsor_note}"""

SPONSOR_NOTE = """EPISODE SHAPE: An episode starts with a short opening (two to five turns): the welcome to the series, the hosts, and what this episode is about, plus any reminder of the previous episode. Mark each opening turn with "intro": true. Right after the opening a pre-recorded sponsor message plays, ending with «حالا بریم سراغ قسمت جدید بیزی». So never mention the sponsor yourself, end the opening cleanly, and start the first turn after it directly with the content, with no new greeting. Only the first piece of an episode has an opening."""


# ------------------------------------------------------------------ «روند»
RAVAND_RULES = """THIS FORMAT: «روند». A continuous narrative of the session, told as a story with examples and case studies. It must not sound like someone reading notes aloud: re-tell, connect, illustrate.
Where the outline lists concepts that need explanation, add clear explanations, analogies or concrete examples.

{coverage}"""

COVERAGE_FULL = """COMPLETE COVERAGE (the most important rule)
- This is NOT a summary. The listener never sees the notes, so everything a careful reader would take away from them must be spoken: every claim and its reasoning, definition, step of a method, example, case, number and statistic, list item, table row or trend, figure, caveat and conclusion, in the order the notes present them.
- First list every such item of the notes in "source_points" (short Persian notes, in order). Then write the dialogue so that each one is actually taught with its details, not just named. Nothing in source_points may be missing from the dialogue.
- Keep the specifics: real names, numbers, terms and examples. Never replace concrete content with vague statements like «چند تا روش مختلف هست»; say what the methods are and how they work.
- Explanations, analogies and the co-host's questions come on top of the content, never instead of it.
- Ignore only noise: running headers/footers, page numbers, reference-list entries and broken extraction artifacts."""

COVERAGE_SUMMARY = """COVERAGE
- This is a guided summary: teach the key points and the reasoning behind them; minor details may be left out. Put the items you cover in "source_points" (short Persian notes)."""

LENGTH_FULL = "Covering every point of the notes matters more than the exact length: if it needs more words, use them; never drop content to stay short."

LENGTH_SUMMARY = "Stay within ±15% (this is important for timing)."


SECTION = """{cast}

{series}
COURSE: {course_label}«{course_title}», taught over {total} «روند» episodes. {one_line}
Course big picture: {big_picture}

EPISODES OF THIS COURSE (you are writing «روند» episode {index} of {total}):
{outline_list}

THIS EPISODE: «{title}». You are writing piece {piece} of {pieces} of it.
Summary of the whole episode: {summary}
Key points of the whole episode: {key_points}
Concepts that need extra explanation: {explain}
Other pieces of this episode are written separately: cover what is in THIS piece's notes, and add the explanations above when their concept appears in it.

{position_note}

LENGTH: about {words} Persian words. {length_rule}

PREPARATION NOTES FOR THIS PIECE (private; never mention that they exist):
{source}"""

OPEN_COURSE = """OPENING: This is «روند» episode 1, the start of the course. Open with a short warm intro: welcome to «{podcast_name}», the hosts introduce themselves by name, say this is the first episode of the course {course_label}«{course_title}» in «روند», what the course is about and why it matters for a manager, and give a one-sentence roadmap of its episodes. Then say what this episode is about and dive in."""

OPEN_EPISODE = """OPENING: This is the start of «روند» episode {index} of {total} of the course «{course_title}»; listeners may hear it days after the previous one. Open with a short warm intro: welcome to «{podcast_name}», say which episode of which course this is and what it covers. Remind listeners in one or two sentences what the previous episode («{prev_title}») covered: {prev_recap}. Then dive in."""

OPEN_CONTINUE = """OPENING: This is piece {piece} of {pieces} of the same episode; the dialogue is already in progress. Last lines spoken:
{prev_tail}
Pick up exactly where that left off, as if there was no break: no greeting, no transition announcing a new topic, no repeating what was already said."""

CLOSE_PIECE = """ENDING: More of this episode follows right after this piece. Do not wrap up, recap or say goodbye; just stop at a natural point after the last idea of these notes."""

CLOSE_EPISODE = """ENDING: This piece ends the episode. Finish with a 3-4 sentence recap of the episode's most important ideas (see the key points above), a one-sentence teaser of the next episode («{next_title}»), and a short warm goodbye."""

CLOSE_COURSE = """ENDING: This piece ends the episode and the last «روند» episode of the course «{course_title}». Recap this episode briefly, then the 4-6 most important takeaways of the entire course in an easy-to-remember way, say the course is finished, and give a short warm goodbye."""

TOO_SHORT = """IMPORTANT: a previous draft of this piece had only {words} words, but it needs about {target}, and it left out much of the content. Write the full script in the JSON format above: go through the notes again point by point, include everything you skipped or only mentioned in passing, and teach each point properly with its details, numbers and examples."""


# ------------------------------------------------------------------ the other formats
EXTRA = """{cast}

{series}
COURSE: {course_label}«{course_title}». {one_line}
Course big picture: {big_picture}

THE COURSE'S «روند» EPISODES (already published; listeners may or may not have heard them):
{course_notes}

{task}

LENGTH: about {words} Persian words. Stay within ±15%."""

OMGH_RULES = """THIS FORMAT: «عمق». The episode introduces ONE real book or article and connects it to the course.
- Accuracy matters more than anything here: talk about the work only as far as you are sure. Never invent quotes, page numbers, statistics, studies or events from the book; if you are unsure about a detail, leave it out. Its author and title may be named freely; the hosts' own preparation notes must still stay invisible.
- Put the work's real title, author(s) and year in "work"; add it to the JSON output as "work": {"title": "...", "author": "...", "year": "..."}."""

OMGH_TASK = """THIS EPISODE: «عمق» for the course «{course_title}».
{work_line}
Structure:
1. A short warm opening: the hosts greet, say this is «عمق» of the course «{course_title}», and give a hook: a question or a situation this work answers.
2. The work: what it is, who wrote it and when, and why it mattered or became influential.
3. Its 3-5 central ideas, each explained clearly with a concrete example a manager would recognize.
4. The connections, the heart of the episode: for each central idea, which concept of the course it supports, deepens, extends or challenges, naming those course concepts explicitly and saying how they fit together.
5. Who should read it, what to pay attention to while reading it, and how to use it at work.
6. A 2-3 sentence recap and a short warm goodbye."""

OMGH_PICK = "Choose one real, well-known book or article that is genuinely central to this course's topic and that you know well (a classic or a widely cited work). Do not pick something obscure."

OMGH_GIVEN = "The work to introduce: {work}."

VAKAVI_RULES = """THIS FORMAT: «واکاوی». A review episode across the course's sessions. It is NOT a re-teaching of every session: it is built around common mistakes and the links between concepts.
- Mistakes are the typical misunderstandings and wrong applications that students and managers make with these concepts. For each: state the mistake the way people actually think it, say why it is tempting, why it is wrong, and what the correct view is, with a short example.
- Links are the points where a concept of one session depends on, feeds into or is in tension with a concept of another session. Name both concepts and their sessions explicitly.
- Stay faithful to the course content summarized below; illustrative examples must sound like examples."""

VAKAVI_TASK = """THIS EPISODE: «واکاوی» of the course «{course_title}».
Structure:
1. A short warm opening: the hosts greet, say this is «واکاوی» of the course «{course_title}», and what this episode does (reviewing the sessions through their common mistakes and the links between their concepts).
2. A quick one-minute map of the course: the sessions in one line each.
3. Five to seven common mistakes, ordered from the most frequent or costly, each handled as described above. Spread them across the sessions.
4. The links: four to six connection points between concepts of different sessions, building toward one integrated picture of the course.
5. One short integrated example (a single imaginary company or decision) where several concepts and the mistakes to avoid come together.
6. A memorable closing checklist (three to five short items), and a short warm goodbye."""

TALANGOR_RULES = """THIS FORMAT: «تلنگر». A short, sharp episode with exactly three beats: one idea, one example, one question. No lecture and no full coverage; it should feel like a nudge that sticks in the mind."""

TALANGOR_TASK = """THIS EPISODE: «تلنگر» from the course «{course_title}».
{avoid}
1. A one or two sentence opening: the hosts greet and say this is «تلنگر» of the course «{course_title}».
2. ONE idea: pick the single most thought-provoking idea of the course that fits this format, and state it crisply.
3. ONE example: a vivid, concrete example or mini case that makes the idea land.
4. ONE question: a real, open question for the listener to think about in their own work or life. Say it slowly and clearly, maybe twice in slightly different words. Do not answer it.
5. A one-sentence goodbye that leaves the question hanging.
Put the idea in a few words as the episode "title"."""

TALANGOR_AVOID = "Earlier «تلنگر» episodes of this course already used these ideas; pick a clearly different one: {ideas}."


# ------------------------------------------------------------------ series trailer
INTRO_RULES = """THIS FORMAT: the series trailer, the very first episode of «{podcast_name}». It introduces the series itself and teaches no course content."""

INTRO_TASK = """{cast}

{series}

THIS EPISODE: the introduction to the whole series.
{courses}
Structure:
1. A warm, energetic opening: welcome to «{podcast_name}»; the hosts introduce themselves by name and say in a sentence or two who they are in this show.
2. What «{podcast_name}» is: an MBA curriculum taught in audio, course by course, for managers, entrepreneurs and anyone who wants to think like a manager without sitting in a classroom.
3. The four kinds of episodes, «روند»، «عمق»، «واکاوی» and «تلنگر»: what each one is, why it exists, and how a listener can use it (for example: «روند» to learn, «واکاوی» before an exam or a decision, «تلنگر» for a five-minute nudge on the way to work).
4. How to listen: in order, course by course; and a note that each course starts with its «روند» episodes.
5. A short, warm invitation to the first episode, and a goodbye.
Do not invent courses, guests, schedules or promises that are not given here.

LENGTH: about {words} Persian words. Stay within ±15%."""

INTRO_COURSES = "Courses already prepared for the series (mention them briefly as what is coming): {titles}."


OPENING_END = """Below are the first turns of a Persian podcast episode, numbered. The episode's opening is the welcome, the hosts introducing themselves, what the episode is about and any reminder of the previous episode. A sponsor message will be inserted right after the opening, before the actual content begins.
How many of these turns belong to the opening? If the content starts mixed into a turn, count that turn as content.
Return JSON: {{"opening_turns": <number from 0 to {n}>}}

{turns}"""
