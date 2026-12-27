---
name: bizy-podcast-storytelling
description: Narrative storytelling, Persian dialogue craft, and multi-speaker TTS prosody rules for Bizy Content Studio MBA podcasts. Use whenever writing, reviewing, or improving Bizy podcast scripts, prompts, or audio delivery.
---

# Bizy Podcast Storytelling & Audio Craft Skill

This skill defines the editorial, storytelling, and audio-delivery standard for **«بیزی» (Bizy)** — a mature, warm, story-driven Persian MBA podcast hosted by **امیر (Guide)** and **تینا (Curious Thinker)**.

---

## 1. The Narrative Engine (Ira Glass Two-Tape Method for Audio MBA)

Every episode must weave two interlocking tapes — never a dry lecture and never a gimmicky banter skit:

1. **Tape 1 — Concrete Story / Action (داستان و موقعیت واقعی):**
   - Ground every concept in a real, vivid business situation (a neighborhood café, an Instagram shop, Snapp, Digikala, a known global company, or a realistic founder dilemma).
   - Let events unfold chronologically so the listener wonders *"what happened next?"*
2. **Tape 2 — Moment-to-Moment Reflection (تحلیل و معنای مفهومی):**
   - Pause inside the story to unpack *why* it happened, naming the MBA principle naturally *after* the listener already feels the problem.
   - Connect every point back to the listener's real decisions.

---

## 2. Host Archetypes (Mature, Respectful — Zero Caricatures)

- **امیر (`guide`, ~60% of words):** Warm, grounded, articulate practitioner-teacher. Speaks like a sharp friend over coffee who has actually built and analyzed businesses — never lectures like a textbook, never condescends.
- **تینا (`skeptic`, ~40% of words):** Intelligent, observant, sharp co-host who represents an attentive Persian listener. She asks real, incisive questions, spots hidden assumptions, shares relatable everyday observations, and gently challenges abstractions («ببین، روی کاغذ قشنگه، ولی تو عمل وقتی مشتری...»).

### Hard Anti-Cringe & Anti-Meta Rules
- **NEVER leak persona prompts or break the fourth wall.**
  - BANNED: «من همونی‌ام که اسم مدل کسب‌وکار به گوشم خورده ولی نمی‌دونم چیه»، «امتحانم داره؟»، «وای شیش تا چیز!»، «باید حفظشون کنم؟».
  - Tina is smart and self-respecting — NEVER portray her as clueless, silly, or whining.
- **NEVER reference source files.**
  - BANNED: «جزوه»، «فایل»، «سند»، «نویسنده»، «صفحه»، «متن می‌گه».
- **NO forced fake skits or awkward double-intros.**
  - Opening structure (clean, calm, cohesive):
    1. Open directly with **one concrete, intriguing real-world observation or mini-story** (2–3 natural turns).
    2. One smooth, brief brand anchor woven naturally (`اینجا بیزیه، من امیرم و کنار تینا...`) — NO abrupt reset and NO reciting a 6-item syllabus checklist.
    3. Flow straight into the episode's core question and first case.

---

## 3. Turn Structure & Spoken Persian Prosody (Critical for TTS)

Short 4–8 word ping-pong fragments destroy TTS prosody and pitch continuity.

- **Turn length:** 2–4 natural sentences per turn (~160–520 characters). Occasional 1-sentence reactions are fine only when preceded/followed by full thoughts inside the same multi-speaker dialogue block.
- **Natural Persian spoken grammar:**
  - Warm, educated Tehrani conversational Persian («می‌خوایم»، «یعنی چی»، «ببین»، «راستش») — NEVER stiff translated prose («بنابراین»، «در نتیجه»، «منطق منسجم»، «شایان ذکر است») and NEVER exaggerated slang.
  - Proper ZWNJ everywhere (`می‌شه`, `می‌خوایم`, `کسب‌وکارها`, `نمی‌خره`).
  - Spell out numbers, percentages, and symbols as spoken («سی درصد», not `30%`).
- **Persian Question Intonation (`؟`) Hygiene:**
  - Always include clear Persian interrogative anchors (`چرا واقعاً...؟`, `مگه می‌شه...؟`, `چطور بفهمیم...؟`, `یعنی واقعاً...؟`) and avoid cryptic 2-word question fragments so the TTS engine applies rising Persian question pitch cleanly.
- **Spoken words ONLY:** zero markdown, zero emojis, zero `[laughs]` or stage notes.

---

## 4. Multi-Speaker TTS Delivery & `style` Discipline

Bizy uses **native Multi-Speaker Gemini TTS** (`google/gemini-3.8-flash-tts` via OpenRouter `/api/v1/audio/speech` turn arrays), synthesizing 5–8 turns per scene in a single continuous acoustic pass so both hosts share the same room tone, breath rhythm, and conversational pitch handoff.

### Allowed Calm Broadcast `style` Cues ONLY
Wild theatrical cues (`impatient`, `surprised interruption`, `defensive`, `teasing`, `playful challenge`, `excited`) cause erratic pitch spikes. Restrict `style` strictly to grounded studio delivery:
- `warm and conversational`
- `calm and explanatory`
- `curious and thoughtful`
- `reflective and steady`
- `clear and grounded storytelling`
- `gently questioning`
- `warmly concluding`

---

## 5. Quality Checklist Before Publishing an Episode
1. **Zero meta-talk:** Neither host recites their role or syllabus robotically.
2. **Smooth opening:** Single coherent flow from hook → brief brand anchor → first case.
3. **Complete booklet fidelity:** Coverage Audit (`COVERAGE_MODEL`) verifies zero key MBA concepts, distinctions, numbers, or frameworks were dropped.
4. **Natural audio prosody:** Multi-speaker blocks (6–8 turns/call) with calm broadcast cues; verified by listening to the opening 60 seconds + question turns.
