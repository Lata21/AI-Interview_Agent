from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root directory (same level as app/), ensures .env can be found regardless of working directory
_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Path("data/sessions")
    jd_path: Path | None = Path("config/jd.example.yaml")
    job_description: str = ""

    # LLM API (Groq / MiniMax / OpenRouter / etc.)
    llm_base_url: str = "https://api.groq.com/openai/v1"
    llm_api_key: str = ""
    llm_model: str = "llama-3.1-8b-instant"
    # Groq/MiniMax API: when true, sends reasoning_split in the request body;
    # thinking goes into reasoning_details, content contains only the main response (Groq doesn't support this)
    llm_reasoning_split: bool = False
    # Long JSON output for resume structuring etc., avoids default max_tokens truncation causing mismatched brackets
    llm_max_tokens_resume: int = 4096
    # Interview plan (interview_plan + question_order + experience_blocks) can also be long;
    # without this, API default may truncate and cause "insufficient main questions" errors
    llm_max_tokens_planning: int = 4096
    # Final report six-section JSON (candidate overview, etc.)
    llm_max_tokens_report: int = 4096
    # Candidate learning advice (/api/candidates/{id}/coach_resume?task=learning)
    llm_max_tokens_candidate_learning: int = 4096
    # Candidate resume advice (/api/candidates/{id}/coach_resume?task=resume)
    llm_max_tokens_candidate_resume: int = 4096
    # After report: refresh candidate profile based on raw Q&A
    llm_max_tokens_profile_refresh: int = 2048
    # Candidate storage split (meta/profile/analysis in separate files)
    candidate_split_storage_enabled: bool = True
    # Compatibility toggle: whether to mirror-write legacy candidate.json when writing new split files
    candidate_legacy_mirror_write: bool = False

    use_fake_llm: bool = False

    personality_enabled_default: bool = True

    # Guards (override via env if needed)
    min_main_questions: int = 3
    max_total_questions: int = 12
    max_followups_per_question: int = 1
    # False: technical interview strictly follows interview_plan queue, no LLM follow-up/early wrap-up decisions;
    # True: restore dynamic decision-making
    dynamic_follow_up_decision: bool = False
    # True and dynamic follow-up disabled: after submitting an answer, return the next question first;
    # scoring is written to scores in an asyncio background task (waits for previous round to complete before next answer)
    defer_technical_scoring: bool = True
    max_questions_per_experience: int = 4
    # Includes behavioral questions + supplemental questions aligned with report sections
    # (candidate_intro/expertise/motivation/goals/salary, etc.)
    personality_questions_count: int = 6
    # True: after WRAP, generate personality questions via LLM using JD+profile+technical digest;
    # False: use static list from prompts
    personality_dynamic_questions: bool = True
    llm_max_tokens_personality_plan: int = 2048
    max_retry_per_state: int = 2
    # After intro merge, profile gap check: max number of clarification rounds (up to 2 questions per round)
    max_intro_profile_clarify_cycles: int = 2

    # Terminal log level: DEBUG / INFO / WARNING
    log_level: str = "INFO"

    # ---------- STT (Phase 2 Voice) ----------
    # Optional: absolute path to ffmpeg.exe (commonly needed on Windows when terminal doesn't inherit PATH)
    ffmpeg_path: str = ""
    # fake | xfyun | local_whisper | sensevoice_http
    stt_backend: str = "sensevoice_http"
    # SenseVoice standalone service (HTTP), see README
    sensevoice_base_url: str = "http://127.0.0.1:50000"
    sensevoice_timeout_sec: float = 300.0
    sensevoice_upload_filename: str = "answer.webm"
    xfyun_app_id: str = ""
    xfyun_api_key: str = ""
    xfyun_api_secret: str = ""
    # Long audio: split by silence VAD then multi-stream transcription; "file" is a placeholder (HTTP file transcription not implemented)
    stt_long_audio_strategy: str = "vad"
    stt_use_vad_segment: bool = True
    whisper_model_size: str = "base"
    # Frontend hint only via GET /api/config; actual auto-submit can be re-read in app.js
    transcribe_auto_submit: bool = False
    tts_enabled: bool = True
    # Whether to auto-read new questions aloud (frontend); manual "Read Aloud" button still works
    tts_auto_play_question: bool = True
    # TTS: browser = Web Speech API (zero dependencies); kokoro = server-side Kokoro-82M (requires pip install kokoro etc.)
    tts_backend: str = "browser"
    tts_max_chars: int = 4000
    kokoro_voice_zh: str = "zf_xiaobei"
    kokoro_voice_en: str = "af_heart"
    kokoro_speed: float = 1.0
    # Leave empty for auto (CPU/CUDA/MPS); can set cpu / cuda / mps
    kokoro_device: str = ""
    # Hugging Face cache root (for Kokoro etc.); corresponds to env var HF_HOME.
    # If empty, defaults to E:\modelcache\huggingface on Windows if E:\ drive exists
    hf_home: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
