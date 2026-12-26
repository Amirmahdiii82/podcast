"""Typed data structures shared across knowledge, podcast, and Instagram modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

SpeakerId = Literal["guide", "skeptic"]
ReelFormat = Literal["buzzword_buster", "beginner_mistake", "mini_case"]
VisualMood = Literal["paper_cut", "halftone_doc"]


@dataclass
class ConceptItem:
    id: str
    term_fa: str
    term_en: str
    simple_explanation: str
    everyday_example: str
    common_mistake: str
    reel_hook: str
    source_pages: list[int] = field(default_factory=list)


@dataclass
class EpisodeOutline:
    index: int
    title: str
    hook_question: str
    start_page: int
    end_page: int
    summary: str
    key_takeaways: list[str] = field(default_factory=list)
    real_world_case: str = ""
    target_words: int = 1500
    skip: bool = False


@dataclass
class CourseKnowledge:
    course_id: str
    course_number: int | None
    title: str
    one_line: str
    big_picture: str
    source_file: str
    episodes: list[EpisodeOutline] = field(default_factory=list)
    concepts: list[ConceptItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DialogueTurn:
    speaker: SpeakerId
    text: str
    style: str = "warm and natural"
    pause_after: float = 0.28
    is_break: bool = False
    is_intro: bool = False


@dataclass
class PodcastEpisode:
    index: int
    title: str
    hook_question: str
    pages: list[int]
    target_words: int
    words: int
    recap: str
    intro_end: int | None
    turns: list[DialogueTurn] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ReelIdea:
    id: str
    format: ReelFormat
    mood: VisualMood
    title: str
    hook_3s: str
    core_insight: str
    example: str
    podcast_bridge_episode: int
    podcast_cta: str
    illustration_prompts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
