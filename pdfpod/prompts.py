"""Prompt templates. Instructions are in English (models follow them more
reliably); every spoken output is Persian."""

OCR = """Transcribe the attached PDF page images ({pages}) faithfully.
- Keep the original language exactly (do not translate). Persian/Arabic text must be in correct logical reading order.
- Keep headings, lists and paragraph breaks. Render tables as simple lines "col1 | col2".
- Describe figures/charts in one short bracketed line, e.g. [Figure: bar chart of X by year, peak in 2020].
- Write equations in plain text.
- Skip running headers, footers and page numbers.
Return JSON: {{"pages": [{{"page": <number>, "text": "<transcription>"}}]}}"""


OUTLINE = """You are planning an educational Persian audio series (a podcast that teaches) based on a document.
The listener is busy at work and cannot read it; the audio must fully replace reading.

Document has {page_count} pages. {toc_note}

Create a teaching outline:
- Split the document into {min_sections}-{max_sections} sections that follow its real structure (use the table of contents / headings when they exist). Merge tiny parts, split very long ones.
- Page ranges must be contiguous, ordered, and together cover every page from 1 to {page_count}. Mark sections that carry no teachable content (cover, table of contents, references/bibliography, index, acknowledgements, appendices of raw data) with "skip": true.
- For each section list the key points a listener must remember, and the concepts that a non-expert would struggle with when only *hearing* them (jargon, formulas, tables, figures, implicit background knowledge). For those, propose a concrete explanation, everyday analogy, or example to add.
- "weight": 1 = light/secondary, 2 = normal, 3 = core material that deserves more airtime.
- Titles and all text fields in Persian (keep established technical terms in English in parentheses if useful).

Return JSON exactly in this shape:
{{
  "title": "Persian title of the document",
  "one_line": "one-sentence Persian description of what the document is and who it is for",
  "big_picture": "3-5 Persian sentences: the main argument / what the listener will learn",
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


SYSTEM_SCRIPT = """You write scripts for a high-quality Persian educational podcast that teaches the content of documents to listeners who cannot read them (they listen while working). The script is sent directly to a text-to-speech engine.

LANGUAGE AND STYLE
- Natural spoken Persian: warm, clear, semi-colloquial (e.g. «می‌خوایم»، «یعنی چی؟»، «ببین») but never slangy or childish. Like a good university lecturer chatting with a smart friend.
- Write ONLY words to be spoken. No markdown, no bullet points, no emojis, no stage directions, no parentheses with notes, no "[laughs]".
- Use the zero-width non-joiner correctly (می‌شه، کتاب‌ها).
- Technical terms: say the Persian equivalent; if the English term is the one people actually use, say it once in English too, written in Latin letters.
- Numbers, units, formulas, symbols and abbreviations must be written the way they are spoken (e.g. «حدود سی درصد»، «ایکس به توان دو»). Never write raw formulas or symbols like %, =, →.
- Never say "as you can see" or refer to visuals; describe tables and figures in words, focusing on what they show.

TEACHING QUALITY
- Be faithful to the document. Do not invent facts, numbers or claims about it.
- Where the outline lists concepts that need explanation, add clear explanations, analogies or concrete examples. When adding something that is not in the document, signal it naturally (e.g. «یه مثال از خودم بزنم...» or «این تو متن نیست ولی برای اینکه جا بیفته...»).
- Explain WHY things matter, not just what they are. Connect ideas to each other and to the big picture.
- Keep it engaging but dense with content: no empty filler, no repetitive praise like «سؤال خیلی خوبیه», no fake jokes.
- Turns are 1-5 sentences (rarely more, never over ~700 characters). Vary the rhythm.

OUTPUT
Return JSON: {"turns": [{"speaker": "<speaker id>", "text": "<Persian spoken text>", "style": "<2-6 English words of delivery style, e.g. warm and explanatory, curious, amused, thoughtful>"}], "recap": "<one Persian sentence summarizing what this part covered>"}"""


DUO_CAST = """CAST
- "host" = {host}: the expert guide. Explains the material step by step, gives examples and analogies.
- "cohost" = {cohost}: a sharp, curious non-expert who represents the listener. Asks the questions the listener would ask, asks for examples when things get abstract, paraphrases to check understanding («یعنی اگه درست فهمیده باشم...»), and occasionally connects ideas to real life. Does not just say "interesting"; contributes real questions.
- Roughly 60-65% of the words belong to the host. They address each other by name only occasionally."""

SOLO_CAST = """CAST
- Only one speaker: "host" = {host}, a gifted narrator-teacher talking directly to the listener («شما» or a friendly «تو»). Uses rhetorical questions and signposting («خب، حالا بریم سراغ...») to keep the listener oriented."""


SECTION = """{cast}

PODCAST: «{podcast_name}» — Persian audio guide to the document «{doc_title}».
About the document: {one_line}
Big picture: {big_picture}

FULL OUTLINE (for orientation; you are writing part {index} of {total}):
{outline_list}

THIS PART: «{title}» (pages {start_page}-{end_page})
Summary: {summary}
Key points to cover: {key_points}
Explanations to add: {explain}

{position_note}

LENGTH: about {words} Persian words in total (this is important for timing; stay within ±15%).

SOURCE TEXT OF THIS PART:
{source}"""

POSITION_FIRST = """POSITION: This is the opening part. Start with a short, warm intro: name the podcast, say what document we are explaining and why it is worth the listener's time, and give a quick roadmap of the parts (one sentence, not a list). Then dive into this part's content."""

POSITION_MIDDLE = """POSITION: Previous part ended with: {prev_recap}
Last lines spoken:
{prev_tail}
Continue seamlessly with a natural transition (no greetings, no re-introductions). End this part with a 2-3 sentence mini-recap of its most important points."""

POSITION_LAST = """POSITION: This is the final part. Previous part ended with: {prev_recap}
Last lines spoken:
{prev_tail}
Continue seamlessly (no greetings). After covering this part, close the whole podcast: recap the 4-6 most important takeaways of the entire document in an easy-to-remember way, then a short warm goodbye."""

POSITION_ONLY = """POSITION: This is the only part. Open with a short warm intro (podcast name, which document, why it matters), cover the content, and close with a recap of the most important takeaways and a short goodbye."""
