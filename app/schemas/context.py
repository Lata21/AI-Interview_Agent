from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas.plan import InterviewPlan
from app.schemas.scores import AnswerDecision, ExperienceSummaryEval, PerAnswerScore, PersonalityProfile


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatTurn(BaseModel):
    role: str  # assistant | user
    content: str
    ts: str = Field(default_factory=utc_now)
    meta: dict[str, Any] = Field(default_factory=dict)


class InterviewContext(BaseModel):
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    state: str = "SESSION_INIT"
    job_description: str = ""
    locale: str = "zh"  # "zh" | "en"
    candidate_id: str | None = None
    candidate_name: str = ""
    candidate_email: str = ""
    reuse_candidate_snapshot: bool = False

    resume_pdf_path: str | None = None
    resume_raw_text: str = ""
    candidate_profile_draft: dict[str, Any] = Field(default_factory=dict)
    candidate_profile: dict[str, Any] = Field(default_factory=dict)
    profile_field_sources: dict[str, str] = Field(default_factory=dict)
    profile_missing_fields: list[str] = Field(default_factory=list)
    profile_conflicts: list[str] = Field(default_factory=list)

    interview_plan: InterviewPlan | None = None
    current_experience_id: str | None = None
    experience_index: int = 0
    experience_question_queue: list[str] = Field(default_factory=list)
    experience_evaluations: list[ExperienceSummaryEval] = Field(default_factory=list)

    personality_enabled: bool = True
    personality_question_queue: list[str] = Field(default_factory=list)
    personality_answers: list[dict[str, str]] = Field(default_factory=list)
    personality_profile: PersonalityProfile | None = None
    personality_question_index: int = 0

    current_question_id: str | None = None
    current_question_text: str = ""
    is_follow_up: bool = False
    is_supplement: bool = False
    follow_up_count_for_question: int = 0
    total_questions_asked: int = 0
    scores: list[PerAnswerScore] = Field(default_factory=list)
    decisions: list[AnswerDecision] = Field(default_factory=list)
    decision_log: list[dict[str, Any]] = Field(default_factory=list)

    intro_turns: list[ChatTurn] = Field(default_factory=list)
    intro_question_index: int = 0
    # After scripted fixed intro questions end → merge + profile gap check;
    # clarify is the supplemental round (aligned with STATE_MACHINE: can fall back to re-collect if gaps remain after merge)
    intro_phase: str = "scripted"  # scripted | clarify
    intro_clarify_queue: list[str] = Field(default_factory=list)
    intro_clarify_index: int = 0
    chat_history: list[ChatTurn] = Field(default_factory=list)

    wrap_supplement_queue: list[str] = Field(default_factory=list)
    wrap_check_done: bool = False
    supplement_rounds_used: int = 0

    retry_counters: dict[str, int] = Field(default_factory=dict)
    flags: dict[str, Any] = Field(default_factory=dict)

    last_error: str | None = None
    final_report: dict[str, Any] | None = None

    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)

    def touch(self) -> None:
        self.updated_at = utc_now()


class SessionPublicView(BaseModel):
    session_id: str
    state: str
    current_question_text: str = ""
    # Technical interview: whether current is an unplanned LLM follow-up (deeper probe under the same question_id)
    technical_is_follow_up: bool = False
    waiting_for_answer: bool = False
    intro_prompt: str | None = None
    personality_prompt: str | None = None
    chat_history: list[dict[str, Any]] = Field(default_factory=list)
    last_error: str | None = None
    done: bool = False
    aborted: bool = False
