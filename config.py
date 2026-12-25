"""Central configuration. Everything tunable lives here or in the .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent

# --- Environment -----------------------------------------------------------
# AGENT_ENV=production makes the agent refuse to start with sample data.
AGENT_ENV = os.getenv("AGENT_ENV", "development").lower()

REQUIRED_ENV_VARS = (
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "GOOGLE_API_KEY",
    "DEEPGRAM_API_KEY",
    "CARTESIA_API_KEY",
)

# --- Models ----------------------------------------------------------------
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# "low" keeps replies fast. Set GEMINI_THINKING_LEVEL= (empty) to disable the setting
# if your model rejects it.
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low")
GEMINI_MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "500"))

DEEPGRAM_MODEL = os.getenv("DEEPGRAM_MODEL", "nova-3")
DEEPGRAM_LANGUAGE = os.getenv("DEEPGRAM_LANGUAGE", "en")

CARTESIA_VOICE = os.getenv("CARTESIA_VOICE", "5f21130c-c643-4e44-8d24-e0a63f32e4e2")

# --- Knowledge base --------------------------------------------------------
CONTEXT_DIR = Path(os.getenv("CONTEXT_DIR", ROOT / "context"))
# Cap on text pasted into the prompt. Bigger = slower and costlier on every turn.
MAX_CONTEXT_CHARS = int(os.getenv("MAX_CONTEXT_CHARS", "12000"))
SAMPLE_MARKER = "SAMPLE_CONTENT"

# --- Runtime options -------------------------------------------------------
PREEMPTIVE_TTS = os.getenv("PREEMPTIVE_TTS", "0") == "1"
ENDPOINTING_MIN_DELAY = float(os.getenv("ENDPOINTING_MIN_DELAY", "0.5"))
ENABLE_NOISE_CANCELLATION = os.getenv("ENABLE_NOISE_CANCELLATION", "0") == "1"
SAVE_TRANSCRIPTS = os.getenv("SAVE_TRANSCRIPTS", "0") == "1"
TRANSCRIPT_DIR = Path(os.getenv("TRANSCRIPT_DIR", ROOT / "transcripts"))
# Spoken if the AI pipeline breaks mid-call.
FALLBACK_APOLOGY = "Sorry, I'm having a technical problem. Please give me a moment."


def missing_env_vars() -> list[str]:
    return [name for name in REQUIRED_ENV_VARS if not os.getenv(name)]
