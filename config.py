import os
from pathlib import Path

from dotenv import load_dotenv


load_dotenv(override=True)


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"

OUTPUT_DIR.mkdir(exist_ok=True)


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "EMPTY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "http://localhost:8000/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "Qwen/Qwen2.5-7B-Instruct")
MOCK_MODE = os.getenv("MOCK_MODE", "false").lower() == "true"

LOOP_MIN_REPEATS = 3
PING_PONG_MIN_CYCLES = 2
STEP_TOKEN_BUDGET = 4000
TRACE_TOKEN_BUDGET = 20000
MIN_GROUNDED_VALUE_LENGTH = 3
