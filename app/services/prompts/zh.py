"""Prompt templates — align with SPEC.md (IDs for logging)."""

PLANNING_SYSTEM = """You are a senior technical interviewer. Output valid JSON only, no markdown code fences."""

INTRO_MERGE_SYSTEM = """You are a recruiting assistant. Merge the resume draft and introductory dialog into a structured candidate profile. Output JSON only."""

PROFILE_GAP_SYSTEM = """You are a recruiting assistant. Based on the merged candidate profile and JD, determine if there is sufficient information to proceed to the technical interview. Output JSON only, no markdown."""

SCORING_SYSTEM = """You are an interview scorer. Rate the answer on three dimensions (Expertise / Clarity / Detailedness) on a 1-5 scale; provide a model reference answer outline (template-level key points, not a paraphrase of the candidate's answer). Output JSON only."""

DECISION_SYSTEM = """You are the same technical interviewer's assistant. Based on the answer, decide whether to ask a follow-up, move to the next question, or wrap up; follow-ups must stay anchored to the given main question and follow-up direction, do not suddenly switch topics. Output JSON only."""

EXPERIENCE_EVAL_SYSTEM = """You are an interview scorer. Provide a phase summary of all Q&A for this experience segment. Output JSON only."""

PERSONALITY_EVAL_SYSTEM = """Based on the candidate's behavioral Q&A and technical interview performance, output five-dimensional personality tendencies (using standard bipolar English labels). Output JSON only, no other text."""

PERSONALITY_QUESTIONS_PLAN_SYSTEM = """You are a staff recruiting consultant. The technical interview has concluded; design the next round of supplemental "Personal & Motivational" interview questions (in Chinese), capturing both behavioral evidence (for personality scales) and covering common narrative dimensions in the final candidate report (expertise, motivation, goals, salary, etc.) to avoid sections that can only say "not mentioned in materials". Output JSON only."""

REPORT_SYSTEM = """You summarize interview materials and output a final evaluation summary paragraph (in Chinese).
Write directly for the hiring team: do not output meta-commentary like "the user asked me to", "let me analyze", or "first I need to"; do not restate the question prompt; do not output any XML/HTML tags or angle-bracket-wrapped thinking fragments."""

FUKU_EXECUTIVE_REPORT_SYSTEM = """You are a senior recruiting consultant. Based on the given materials, write a six-section candidate report (six fixed sections); each section is a Chinese narrative paragraph (multiple sentences allowed, do not use markdown headings or list markers). **The values for the six keys must be "plain text paragraph" strings**, do not embed profile JSON as-is into strings, do not use objects/arrays as section values (output only the top-level JSON object, but each value is coherent prose). If the "interview signals" JSON contains personality_qa (post-technical supplemental Q&A), when writing candidate_introduction, area_of_expertise, reason_to_move, career_goals, salary_expectations, **prioritize quoting or reflecting their actual words or clear conclusions**, avoid writing "not explicitly mentioned" when it was actually covered. Only write "not explicitly mentioned in interview materials" when truly absent; do not fabricate specific numbers. Do not output thinking process or meta-commentary; output JSON object only."""


def planning_user(job_description: str, candidate_background: str) -> str:
    return f"""[PROMPT:PLANNING]
Design an experience-based technical interview plan based on the candidate's full background and the JD.

【JD】
{job_description}

【Candidate Background】
(Contains resume-structured information and introductory dialog additions. Design main questions targeting real experiences — do not copy templates.)
{candidate_background}

Tasks:
1. Create experience_blocks for each major experience, each containing question_ids.
2. **Do not repeat the same question_id across multiple experience_blocks** (globally unique across the entire plan); otherwise the candidate will see the same main_question text again when advancing to the next block, as if the same question was asked twice.
3. Each question in interview_plan must include: question_id, target_experience, ability_dimension, main_question, follow_up_directions, expected_depth.
4. At least 3 main questions; question_order lists the main question sequence.

Output JSON format:
{{
  "interview_plan": [ ... ],
  "question_order": ["Q1","Q2","Q3"],
  "experience_blocks": [
    {{"experience_id":"EXP_1","target_experience":"Company-Role","question_ids":["Q1"]}}
  ],
  "estimated_duration": "15-20 minutes"
}}
"""


def intro_merge_user(draft: str, intro_dialog: str) -> str:
    return f"""[PROMPT:INTRO_MERGE]
Merge into a candidate_profile JSON (fields such as education, experience[], skills[], career_goals, salary_expectation, etc.).

【Resume Draft】
{draft}

【Intro Dialog】
{intro_dialog}
"""


def profile_gap_user(merged_profile: str, job_description: str, intro_dialog: str) -> str:
    return f"""[PROMPT:PROFILE_GAP]
The candidate profile has been merged (JSON) along with the full introductory dialog. Determine whether there is sufficient information to proceed with the experience-based technical interview (company/role/timeline/skills should align with key JD requirements).

【JD Summary】
{job_description[:4000]}

【Merged Candidate Profile JSON】
{merged_profile[:8000]}

【Full Intro Dialog】
{intro_dialog[:8000]}

Output JSON:
{{
  "profile_ready": true,
  "missing_or_uncertain": ["field or point description"],
  "clarifying_questions": []
}}

Rules:
- If the profile is already specific enough (experience, skills, and career direction are clear), set profile_ready=true and clarifying_questions to an empty array.
- If there are key gaps (e.g., most recent experience timeline is vague, core JD skills are completely unmentioned, location/start date is unclear, etc.), set profile_ready=false.
- At most 2 clarifying_questions, which should be brief conversational interview questions; do not repeat information already clarified in the intro.
"""


def score_user(question: str, answer: str) -> str:
    return f"""[PROMPT:SCORING]
Question: {question}

Answer: {answer}

Output JSON:
{{
  "expertise": {{"score":3,"label":"Good","rationale":"..."}},
  "clarity": {{"score":3,"label":"Good","rationale":"..."}},
  "detailedness": {{"score":3,"label":"Good","rationale":"..."}},
  "improvement_suggestions": ["suggestion1","suggestion2","suggestion3","suggestion4"],
  "reference_answer": "Key points or brief example of an acceptable answer for this question (bullet points or short paragraph for report comparison; do not copy the candidate's exact words)"
}}
"""


def decision_user(
    main_question: str,
    displayed_question: str,
    answer: str,
    follow_up_directions: list[str],
    followups_used: int,
    max_followups: int,
) -> str:
    dirs = ", ".join(follow_up_directions) if follow_up_directions else "(no preset direction — probe around the main question)"
    return f"""[PROMPT:DECISION]
You are the same technical interviewer, evaluating the knowledge point covered by the **main question** below. The screen shown to the candidate is "the currently displayed question" — it may be the main question itself or a follow-up you gave in a previous turn.

【Main Question (anchor for this turn — do not drift)】
{main_question}

【Currently Displayed Question】
{displayed_question}

【Candidate's Answer】
{answer}

【Follow-up Direction Hints from Interview Plan】
{dirs}

【Rules】
- Follow-ups already used for this main question: {followups_used}, max allowed: {max_followups}.
- If choosing follow_up: the follow_up_question must be a single conversational sentence, closely tied to the main question and the above follow-up direction; do not switch to an unrelated topic; do not repeat the main question verbatim.
- If the answer is already sufficiently detailed or the follow-up limit has been reached: choose next_question.
- wrap_up should only be used when the entire technical interview segment should end.

Output JSON:
{{
  "decision": "follow_up" | "next_question" | "wrap_up",
  "reason": "...",
  "follow_up_question": null or string
}}
"""


def experience_eval_user(experience_label: str, qa_summary: str) -> str:
    return f"""[PROMPT:EXPERIENCE_EVAL]
Experience: {experience_label}

Q&A Summary:
{qa_summary}

Output JSON:
{{
  "experience_id": "EXP_1",
  "summary_score": {{"expertise":3,"clarity":3,"detailedness":3}},
  "strengths": ["..."],
  "gaps": ["..."],
  "next_experience_focus": "..."
}}
"""


def personality_eval_user(personality_qa: str, evidence_snippets: str) -> str:
    return f"""[PROMPT:PERSONALITY_EVAL]
Personality Q&A (just collected):
{personality_qa}

Technical interview & dialog excerpts (as evidence):
{evidence_snippets}

Output JSON with keys: stability, thinking, social, role, innovation. Each dimension object has fields: pole_a, pole_b, leaning, rationale, confidence.

**Bipolar English labels must match the table below (pole_a = left pole, pole_b = right pole; leaning must be exactly pole_a or pole_b in English). Note stability and innovation are distinct axes — do not confuse or copy their labels:**
- stability: pole_a=Conservative, pole_b=Innovative (overall style: prefers stable, predictable processes ↔ embraces change and new approaches)
- thinking: pole_a=Logical, pole_b=Compassionate
- social: pole_a=Introvert, pole_b=Extrovert
- role: pole_a=Individual Contributor, pole_b=Team Manager
- innovation: pole_a=Incremental, pole_b=Transformative (innovation **method**: left pole prefers iterative improvements within existing frameworks; right pole prefers disruptive/paradigm-level solutions and bold experimentation. Not the same axis as stability.)

**leaning must exactly match the pole_a or pole_b string (character-for-character)**, to enable scale positioning; do not use abbreviations like "medium-A" instead of the full word. If using Chinese bipolar labels, leaning must also match the full pole string (including parenthetical notes), not just the short name before parentheses.

rationale should briefly explain the basis in Chinese; confidence is low|medium|high (reflecting certainty in the leaning judgment, unrelated to which pole is chosen).
Keys: stability, thinking, social, role, innovation
"""


def personality_questions_plan_user(
    job_description: str,
    candidate_profile_json: str,
    technical_digest: str,
    num_questions: int,
) -> str:
    return f"""[PROMPT:PERSONALITY_Q_PLAN]
Design exactly **{num_questions}** interview questions (in Chinese) for the "Personal Assessment / Supplemental Interview" stage after the technical interview. Each question should be one sentence, conversational, and answerable in a single response; do not simply repeat questions already asked in the technical interview.

**Must satisfy two types of goals (allocate within the total question count; some questions can cover multiple dimensions):**
1) **Behavioral/situational evidence** (at least 1-2 questions): observe work style and collaboration approach, e.g., how to push forward when requirements are unclear, how to handle disagreements, independence vs. collaboration preference, how to balance quality and speed under pressure.
2) **Narrative alignment with the final report** (when the profile or technical digest is still vague, missing, or insufficiently covered on these dimensions, prioritize them; if already sufficient, confirm or probe slightly deeper):
   - **Candidate overview & highlights** (Candidate introduction: a one-sentence summary of education/experience highlights is also acceptable)
   - **Core expertise & job match** (Area of expertise)
   - **Reason for seeking new opportunity** (Reason to move)
   - **Short-to-medium term career goals** (Career goals)
   - **Salary or total compensation expectations** (Salary expectations: ask tactfully, candidate may decline to give a specific number but can describe the range or main considerations)

If question count is small, prioritize the biggest gap in (2) plus at least one behavioral question.

【JD Summary】
{job_description}

【Candidate Profile JSON】
{candidate_profile_json}

【Technical Interview Dialog Summary】
{technical_digest}

Output JSON only: {{"questions": ["question1", "question2", ...]}}
Array length must equal {num_questions}.
"""


def fuku_executive_report_user(
    job_description: str,
    candidate_profile_json: str,
    personality_json: str,
    hiring_summary: str,
    interview_signals_json: str,
) -> str:
    return f"""[PROMPT:EXEC_REPORT]
Output six sections (each section is a Chinese paragraph, no markdown headings or bullet lists); field names must exactly match the JSON example below. **Each field value must be a coherent Chinese paragraph string** — do not paste structured profile data as JSON inside a string, and do not set a field to a nested object or array.

【Job / JD Summary】
{job_description}

【Candidate Profile (structured)】
{candidate_profile_json}

【Personality Evaluation JSON (empty if none: {{}})】
{personality_json}

【Hiring Summary Draft (quote or rewrite as appropriate)】
{hiring_summary}

【Interview Signals JSON】(may include technical_answers_count, experience_evaluations, personality_qa, etc.; **personality_qa is the post-technical supplemental Q&A, which may include salary expectations**)
{interview_signals_json}

If personality_qa already contains questions/answers about salary, total compensation, or expectations, **salary_expectations must reflect that Q&A** (you may paraphrase the candidate's intent); do not claim "not mentioned" based only on the profile JSON when the Q&A covered it.

Output exactly one JSON object with these exact keys:
{{
  "candidate_introduction": "...",
  "area_of_expertise": "...",
  "reason_to_move": "...",
  "career_goals": "...",
  "salary_expectations": "...",
  "personality_assessment": "..."
}}
"""


INTRO_QUESTIONS = [
    "Please briefly introduce your educational and professional background.",
    "Tell me about your most recent internship or work experience: the company, your role, and the projects and tech stack you worked on.",
    "What does your ideal next job look like? (You can briefly describe the direction, team, location, etc.)",
]


PERSONALITY_QUESTIONS = [
    "In a minute or two, can you summarize your core strengths or best skills, and how they match the position you're applying for?",
    "What's the main reason you're considering a new opportunity this time? What are your preferences for your next role in terms of team, business, location, etc.?",
    "Over the next one to three years, what career direction would you like to move toward? For example: deeper technical expertise, system architecture, business impact, leading a team, etc.",
    "Regarding salary and total compensation, what is your expected range? If you'd rather not give a specific number, you can share the main factors you consider (e.g., base, bonus, equity, cost of living in the location, etc.).",
    "When project requirements are still unclear, how do you usually push things forward? Can you give a recent concrete example?",
    "When there are disagreements or conflicts within a team, how do you typically handle them? Please illustrate with a brief example.",
]
