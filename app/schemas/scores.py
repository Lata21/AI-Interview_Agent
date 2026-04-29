import ast
import json
from typing import Any

from pydantic import BaseModel, Field, field_validator


def structure_to_readable_text(obj: Any, depth: int = 0) -> str:
    """Convert dict/list to multi-line readable bullet points (used for reference_answer etc.)."""
    if depth > 14:
        return str(obj)
    if isinstance(obj, dict):
        lines: list[str] = []
        for k, v in obj.items():
            kk = str(k).replace("_", " ").strip()
            if isinstance(v, (dict, list)):
                inner = structure_to_readable_text(v, depth + 1)
                lines.append(f"{kk}:\n{inner}" if "\n" in inner else f"{kk}: {inner}")
            else:
                lines.append(f"{kk}: {str(v).strip()}")
        return "\n".join(lines)
    if isinstance(obj, list):
        parts: list[str] = []
        for x in obj:
            if isinstance(x, (dict, list)):
                parts.append("• " + structure_to_readable_text(x, depth + 1))
            else:
                parts.append("• " + str(x).strip())
        return "\n".join(parts)
    return str(obj).strip()


def _try_parse_dictish_string(s: str) -> dict | list | None:
    """Parse LLM output that looks like JSON / Python repr (including single-quote dicts)."""
    t = s.strip()
    if len(t) < 2:
        return None
    try:
        j = json.loads(t)
        if isinstance(j, (dict, list)):
            return j
    except json.JSONDecodeError:
        pass
    if (t.startswith("{") and t.endswith("}")) or (t.startswith("[") and t.endswith("]")):
        try:
            lit = ast.literal_eval(t)
            if isinstance(lit, (dict, list)):
                return lit
        except (ValueError, SyntaxError):
            pass
    return None


class DimensionScore(BaseModel):
    score: int = Field(ge=1, le=5)
    label: str = ""
    rationale: str = ""


class PerAnswerScore(BaseModel):
    question_id: str
    question_text: str
    expertise: DimensionScore
    clarity: DimensionScore
    detailedness: DimensionScore
    improvement_suggestions: list[str] = Field(default_factory=list)
    # Illustrative reference answer / key point outline (for report comparison, not the candidate's own words)
    reference_answer: str = ""

    @field_validator("reference_answer", mode="before")
    @classmethod
    def _coerce_reference_answer(cls, v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, dict):
            return structure_to_readable_text(v).strip()
        if isinstance(v, list):
            return structure_to_readable_text(v).strip()
        s = str(v).strip()
        if not s:
            return ""
        parsed = _try_parse_dictish_string(s)
        if isinstance(parsed, (dict, list)):
            return structure_to_readable_text(parsed).strip()
        return s


def dedupe_per_answer_scores_by_question_id(scores: list[PerAnswerScore]) -> list[PerAnswerScore]:
    """When the same question_id appears across multiple blocks in the plan, keep only one entry;
    preserve the first occurrence position, use the last occurrence's score (closer to final performance)."""
    out: list[PerAnswerScore] = []
    index_by_qid: dict[str, int] = {}
    for s in scores:
        qid = (s.question_id or "").strip()
        if not qid:
            out.append(s)
            continue
        if qid not in index_by_qid:
            index_by_qid[qid] = len(out)
            out.append(s)
        else:
            out[index_by_qid[qid]] = s
    return out


def normalize_final_report_per_answer_scores(fr: dict) -> dict:
    """When returning report via API: deduplicate per-question scores + normalize reference_answer
    (compatible with legacy sessions already persisted to disk)."""
    out = dict(fr)
    pas = out.get("per_answer_scores")
    if not isinstance(pas, list) or not pas:
        return out
    try:
        scores = [PerAnswerScore.model_validate(x) for x in pas]
        out["per_answer_scores"] = [m.model_dump() for m in dedupe_per_answer_scores_by_question_id(scores)]
    except Exception:
        pass
    return out


class AnswerDecision(BaseModel):
    decision: str  # follow_up | next_question | wrap_up
    reason: str = ""
    follow_up_question: str | None = None


class ExperienceSummaryEval(BaseModel):
    experience_id: str
    summary_score: dict[str, int] = Field(default_factory=dict)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    next_experience_focus: str = ""


class PersonalityDimension(BaseModel):
    pole_a: str
    pole_b: str
    leaning: str
    rationale: str = ""
    confidence: str = "medium"  # low | medium | high


class PersonalityProfile(BaseModel):
    model_config = {"extra": "ignore"}

    stability: PersonalityDimension | None = None
    thinking: PersonalityDimension | None = None
    social: PersonalityDimension | None = None
    role: PersonalityDimension | None = None
    innovation: PersonalityDimension | None = None


class FinalReport(BaseModel):
    session_id: str
    fuku_report_sections: dict[str, str] = Field(default_factory=dict)
    candidate_profile: dict = Field(default_factory=dict)
    interview_plan: dict = Field(default_factory=dict)
    # per_answer_scores items can contain reference_answer
    per_answer_scores: list[dict] = Field(default_factory=list)
    experience_evaluations: list[dict] = Field(default_factory=list)
    personality: dict | None = None
    overall_summary: str = ""
