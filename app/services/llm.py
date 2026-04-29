from __future__ import annotations

import ast
import json
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any

import httpx
from json_repair import repair_json

from app.config import get_settings

_llm_log = logging.getLogger("ai_interview.progress")


def _is_minimax_api_base(base_url: str) -> bool:
    """Check if the API base URL is MiniMax (for reasoning_split feature)."""
    return "minimax" in (base_url or "").lower()


_COT_FIRST_PARA = re.compile(
    r"^(User requested|Please analyze the following|Let me (first )?analyze|First(,)? I (need to|will)|"
    r"Sure, (I )?(let me|will)|Next (I )?(will|need to)|"
    r"I need to first|Let me start|As an? (AI|assistant))",
    re.MULTILINE,
)


def _strip_leading_meta_prose(text: str) -> str:
    """If the first paragraph looks like self-commentary on instructions rather than actual content,
    remove it (common with incomplete thinking leakage)."""
    t = text.strip()
    if len(t) < 120:
        return t
    paras = re.split(r"\n\s*\n+", t)
    if len(paras) < 2:
        return t
    first = paras[0].strip()
    if len(first) > 900:
        return t
    if _COT_FIRST_PARA.match(first[:220]):
        rest = "\n\n".join(paras[1:]).strip()
        return rest if rest else t
    return t


def sanitize_llm_visible_text(text: str) -> str:
    """Remove thinking blocks leaked by the model (XML-style tags used by some LLMs, residual training template artifacts)."""
    if not text:
        return ""
    t = text.strip()
    _flags = re.DOTALL | re.IGNORECASE
    for _name in (
        "think",
        "thinking",
        "reasoning",
        "redacted_reasoning",
        "analysis",
        "internal_thinking",
        "thought",
    ):
        esc = re.escape(_name)
        t = re.sub(rf"<{esc}>.*?</{esc}>", "", t, flags=_flags)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    t = _strip_leading_meta_prose(t)
    return t


def _choice_message_content(message: Any) -> str:
    if not isinstance(message, dict):
        return ""
    c = message.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts: list[str] = []
        for block in c:
            if isinstance(block, dict):
                if block.get("type") == "text" and isinstance(block.get("text"), str):
                    parts.append(block["text"])
                elif isinstance(block.get("content"), str):
                    parts.append(block["content"])
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return ""


def _strip_outer_json_fence(text: str) -> str:
    t = text.strip()
    if "```" in t:
        m = re.search(r"```(?:json)?\s*([\s\S]*?)```", t)
        if m:
            t = m.group(1).strip()
    return t.strip()


def _extract_balanced_json_object(text: str) -> tuple[str, bool]:
    """Starting from the first '{', match paired '}' following string/escape rules. Returns (fragment, is_closed)."""
    start = text.find("{")
    if start < 0:
        return text, False
    depth = 0
    i = start
    n = len(text)
    in_string = False
    escape = False
    while i < n:
        c = text[i]
        if in_string:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == '"':
                in_string = False
            i += 1
            continue
        if c == '"':
            in_string = True
            i += 1
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1], True
        i += 1
    return text[start:], False


def _remove_trailing_commas(s: str) -> str:
    out = s
    for _ in range(24):
        nxt = re.sub(r",(\s*[}\]])", r"\1", out)
        if nxt == out:
            break
        out = nxt
    return out


def _try_ast_literal_dict(s: str) -> dict[str, Any] | None:
    t = s.strip()
    if len(t) < 2 or not t.startswith("{"):
        return None
    try:
        v = ast.literal_eval(t)
        if isinstance(v, dict):
            return v
    except (ValueError, SyntaxError, TypeError):
        pass
    return None


def _parse_dict_with_repair(raw: str) -> dict[str, Any] | None:
    try:
        fixed = repair_json(raw)
        if isinstance(fixed, dict):
            return fixed
        if isinstance(fixed, str):
            obj = json.loads(_remove_trailing_commas(fixed))
            if isinstance(obj, dict):
                return obj
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return None


def extract_json_object(text: str) -> dict[str, Any]:
    """Parse first JSON object from model output (strip fences). Tolerates common LLM garbage."""
    t = _strip_outer_json_fence(sanitize_llm_visible_text(text)).lstrip("\ufeff")
    if not t.strip():
        raise ValueError("Model output is empty, cannot parse JSON") from None

    obj_slice, balanced = _extract_balanced_json_object(t)
    if not balanced:
        _llm_log.warning(
            "JSON appears truncated (unmatched brackets), will attempt json_repair; fragment length=%s",
            len(obj_slice),
        )

    attempts: list[str] = []
    for s in (obj_slice, _remove_trailing_commas(obj_slice)):
        if s not in attempts:
            attempts.append(s)
    for cand in attempts:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue

    for raw in (obj_slice, t):
        got = _parse_dict_with_repair(raw)
        if got is not None:
            return got

    lit = _try_ast_literal_dict(obj_slice) or _try_ast_literal_dict(_remove_trailing_commas(obj_slice))
    if lit is not None:
        return lit

    snippet = obj_slice[:400].replace("\n", "\\n")
    raise ValueError(f"Cannot parse as JSON object (first 400 chars): {snippet}") from None


class LLMProvider(ABC):
    @abstractmethod
    async def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        *,
        max_tokens: int | None = None,
    ) -> str:
        pass


class APILLM(LLMProvider):
    def __init__(self) -> None:
        s = get_settings()
        self.base_url = s.llm_base_url.rstrip("/")
        self.api_key = s.llm_api_key
        self.model = s.llm_model

    async def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        *,
        max_tokens: int | None = None,
    ) -> str:
        if not self.api_key:
            raise RuntimeError("LLM_API_KEY is not set")
        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        s = get_settings()
        if s.llm_reasoning_split and _is_minimax_api_base(self.base_url):
            payload["reasoning_split"] = True
        t0 = time.monotonic()
        _llm_log.info("LLM POST model=%s user_chars=%s", self.model, len(user))
        _llm_log.debug("LLM payload: %s", json.dumps(payload, ensure_ascii=False)[:500])
        async with httpx.AsyncClient(timeout=120.0) as client:
            r = await client.post(url, headers=headers, json=payload)
            if r.status_code == 400:
                error_body = r.text
                _llm_log.error("LLM 400 Error: %s", error_body[:500])
                raise RuntimeError(f"LLM API 400 Bad Request: {error_body[:200]}")
            r.raise_for_status()
            data = r.json()
        dt = time.monotonic() - t0
        msg = data["choices"][0]["message"]
        if isinstance(msg, dict) and msg.get("reasoning_details"):
            try:
                rd = msg.get("reasoning_details")
                rd_s = json.dumps(rd, ensure_ascii=False) if not isinstance(rd, str) else rd
                _llm_log.debug("LLM reasoning_details chars=%s (content should be main response)", len(rd_s))
            except Exception:
                pass
        content = _choice_message_content(msg)
        content = sanitize_llm_visible_text(content)
        _llm_log.info("LLM OK %.2fs reply_chars=%s", dt, len(content or ""))
        return content


class FakeLLM(LLMProvider):
    """Deterministic JSON for local tests without API keys."""

    async def complete(
        self,
        system: str,
        user: str,
        temperature: float = 0.3,
        *,
        max_tokens: int | None = None,
    ) -> str:
        _llm_log.debug("FakeLLM complete user_chars=%s", len(user))
        u = user

        # Use [PROMPT:...] markers (present in both zh and en bundles) + "Merge" for zh routing
        is_zh = "合并" in u  # reliable: zh templates use "合并", en use "Merge"

        if u.startswith("[PROMPT:PLANNING]"):
            return json.dumps(
                {
                    "interview_plan": [
                        {
                            "question_id": "Q1",
                            "target_experience": "SampleCompany-AI Internship",
                            "ability_dimension": "Engineering/Models",
                            "main_question": "Describe a machine learning or AI Agent project you worked on: goals, your responsibilities, and the tech stack.",
                            "follow_up_directions": ["metrics and experiments", "challenges and solutions"],
                            "expected_depth": "able to explain architecture and metrics",
                        },
                        {
                            "question_id": "Q2",
                            "target_experience": "SampleCompany-AI Internship",
                            "ability_dimension": "System Design",
                            "main_question": "How was this project deployed and monitored? What production issues did you encounter?",
                            "follow_up_directions": ["fault tolerance", "latency"],
                            "expected_depth": "able to describe the pipeline",
                        },
                        {
                            "question_id": "Q3",
                            "target_experience": "Academic/Research",
                            "ability_dimension": "Fundamentals & Communication",
                            "main_question": "Explain an optimization algorithm or data structure you're familiar with and describe its use cases.",
                            "follow_up_directions": ["complexity", "alternative approaches"],
                            "expected_depth": "conceptually correct",
                        },
                    ],
                    "question_order": ["Q1", "Q2", "Q3"],
                    "experience_blocks": [
                        {"experience_id": "EXP_1", "target_experience": "SampleCompany-AI Internship", "question_ids": ["Q1", "Q2"]},
                        {"experience_id": "EXP_2", "target_experience": "Academic/Research", "question_ids": ["Q3"]},
                    ],
                    "estimated_duration": "15 minutes",
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:PROFILE_GAP]"):
            return json.dumps(
                {
                    "profile_ready": True,
                    "missing_or_uncertain": [],
                    "clarifying_questions": [],
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:SCORING]"):
            return json.dumps(
                {
                    "expertise": {"score": 3, "label": "Good", "rationale": "covers main points"},
                    "clarity": {"score": 3, "label": "Good", "rationale": "reasonably structured"},
                    "detailedness": {"score": 2, "label": "Average", "rationale": "slightly lacking in detail"},
                    "improvement_suggestions": [
                        "structure your answer", "use precise terminology", "provide concrete examples", "quantify results"
                    ],
                    "reference_answer": "(Example) State the core idea in bullets; give a short example; mention trade-offs.",
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:DECISION]"):
            return json.dumps(
                {
                    "decision": "next_question",
                    "reason": "fake: move to next question",
                    "follow_up_question": None,
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:INTRO_MERGE]"):
            return json.dumps(
                {
                    "education": "Bachelor's/Master's (example)",
                    "experience": [{"company": "SampleCompany", "role": "Intern", "highlights": ["Project A", "Project B"]}],
                    "skills": ["Python", "FastAPI"],
                    "career_goals": "AI engineering direction",
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:EXPERIENCE_EVAL]"):
            return json.dumps(
                {
                    "experience_id": "EXP_1",
                    "summary_score": {"expertise": 3, "clarity": 3, "detailedness": 2},
                    "strengths": ["clear expression"],
                    "gaps": ["insufficient quantification"],
                    "next_experience_focus": "dig deeper into engineering details",
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:PERSONALITY_Q_PLAN]"):
            return json.dumps(
                {
                    "questions": [
                        "If the technical panel has differing opinions, how do you drive a conclusion? Please give an example.",
                        "When requirements change close to a deadline, how do you reprioritize and communicate with stakeholders?",
                        "Do you prefer tackling the main task independently or breaking it into collaborative sub-tasks? What scenarios suit each?",
                    ],
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:PERSONALITY_EVAL]"):
            return json.dumps(
                {
                    "stability": {"pole_a": "Conservative", "pole_b": "Innovative", "leaning": "Innovative", "rationale": "example", "confidence": "medium"},
                    "thinking": {"pole_a": "Logical", "pole_b": "Compassionate", "leaning": "Logical", "rationale": "example", "confidence": "medium"},
                    "social": {"pole_a": "Introvert", "pole_b": "Extrovert", "leaning": "Introvert", "rationale": "example", "confidence": "low"},
                    "role": {"pole_a": "Individual Contributor", "pole_b": "Team Manager", "leaning": "Individual Contributor", "rationale": "example", "confidence": "medium"},
                    "innovation": {"pole_a": "Incremental", "pole_b": "Transformative", "leaning": "Incremental", "rationale": "example: prefers iterative improvements within existing systems", "confidence": "medium"},
                },
                ensure_ascii=False,
            )

        if u.startswith("[PROMPT:EXEC_REPORT]"):
            return json.dumps(
                {
                    "candidate_introduction": "Example: The candidate holds a computer science educational background with engineering practice experience and communicates clearly.",
                    "area_of_expertise": "Example: Software development, APIs, and foundation model applications.",
                    "reason_to_move": "Example: Seeking a team and growth opportunities better aligned with their skills.",
                    "career_goals": "Example: To grow deeper in the AI engineering direction.",
                    "salary_expectations": "Example: Not explicitly stated in the interview materials.",
                    "personality_assessment": "Example: Tends toward logical thinking; can work independently in collaboration; medium confidence, for reference only.",
                },
                ensure_ascii=False,
            )

        return json.dumps({"summary": "Fake LLM default response.", "ok": True}, ensure_ascii=False)


async def call_llm_json(
    llm: LLMProvider,
    system: str,
    user: str,
    *,
    max_retries: int = 2,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            raw = await llm.complete(
                system,
                user if attempt == 0 else user + "\n\nOutput a JSON object only, no other text.",
                max_tokens=max_tokens,
            )
            return extract_json_object(raw)
        except Exception as e:
            last_err = e
            if attempt >= max_retries:
                raise
    raise last_err  # pragma: no cover


def get_llm() -> LLMProvider:
    import os

    s = get_settings()
    env_fake = os.environ.get("USE_FAKE_LLM", "").lower() in ("1", "true", "yes")
    if s.use_fake_llm or env_fake:
        return FakeLLM()
    return APILLM()
