"""Courses: a self-paced course is made of units, each of lessons (text, a video, or a quiz from quizzes). Members
enrol and work through it; in a course taken in order, a lesson opens once the one before is done, and a quiz
lesson is done once the quiz is passed. A course is complete when every lesson is done."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

DRAFT, PUBLISHED, ARCHIVED = "draft", "published", "archived"
TEXT, VIDEO, QUIZ = "text", "video", "quiz"
KINDS = (TEXT, VIDEO, QUIZ)
LEARNING, COMPLETE, LEFT = "learning", "complete", "left"


@dataclass
class Course:
    id: UUID
    container_id: UUID
    title: str
    summary: str = ""
    picture: str = ""
    in_order: bool = True
    open_to_enrol: bool = True
    status: str = DRAFT
    created_by: UUID | None = None
    created_at: datetime | None = None
    published_at: datetime | None = None


@dataclass
class Unit:
    id: UUID
    course_id: UUID
    title: str
    position: int = 0


@dataclass
class Lesson:
    id: UUID
    course_id: UUID
    unit_id: UUID
    title: str
    kind: str = TEXT
    body: str = ""  # the lesson's text (markdown)
    video: str = ""  # a video's address
    quiz_id: UUID | None = None
    minutes: int | None = None
    position: int = 0


@dataclass
class Learner:
    id: UUID
    course_id: UUID
    container_id: UUID
    person_id: UUID
    status: str = LEARNING
    started_at: datetime | None = None
    completed_at: datetime | None = None
    last_lesson_id: UUID | None = None


@dataclass
class Done:
    id: UUID
    learner_id: UUID
    lesson_id: UUID
    at: datetime | None = None
