import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def _require(name: str) -> str:
    val = os.getenv(name)
    if not val:
        raise EnvironmentError(
            f"Missing required environment variable: {name}\n"
            f"Copy .env.example to .env and fill in your keys."
        )
    return val

YOUTUBE_API_KEY = _require("YOUTUBE_API_KEY")
ANTHROPIC_API_KEY = _require("ANTHROPIC_API_KEY")

CLAUDE_MODEL = "claude-sonnet-4-6"
OUTPUT_DIR = Path("output")
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 2.0
MAX_TRANSCRIPT_CHARS = 150_000
