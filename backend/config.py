"""Đọc cấu hình từ biến môi trường (.env). Mọi setting dùng chung nằm ở đây."""
import os
from pathlib import Path

from dotenv import dotenv_values, load_dotenv

BASE_DIR = Path(__file__).resolve().parent
_process_environment = dict(os.environ)
load_dotenv(BASE_DIR / ".env")
_colab_settings = dotenv_values(BASE_DIR / '.env.colab')


def model_setting(name, default=''):
    # Real process environment wins; Colab settings override only model settings.
    if name in _process_environment:
        return _process_environment[name]
    value = _colab_settings.get(name)
    return value if value is not None else os.getenv(name, default)


class Config:
    LOCAL_DOCUMENTS_ENABLED = os.getenv('LOCAL_DOCUMENTS_ENABLED', 'false').lower() == 'true'
    GOOGLE_DRIVE_FOLDER_ID = os.getenv('GOOGLE_DRIVE_FOLDER_ID', '')
    GOOGLE_DRIVE_TOKEN_FILE = os.getenv('GOOGLE_DRIVE_TOKEN_FILE', str(BASE_DIR / 'secrets' / 'drive-token.json'))
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:11434/v1")
    LLM_MODEL = os.getenv("LLM_MODEL", "")
    LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
    LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "1024"))

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///public_services.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
    PROMPTS_DIR = BASE_DIR / "ai" / "prompts"
    DATA_DIR = BASE_DIR.parent / "data"
    EMBEDDING_MODEL = model_setting("EMBEDDING_MODEL", "")
    EMBEDDING_DEVICE = model_setting("EMBEDDING_DEVICE", "cpu")
    RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "4"))
    EMBEDDING_PROVIDER = model_setting("EMBEDDING_PROVIDER", "disabled")
    EMBEDDING_BASE_URL = model_setting("EMBEDDING_BASE_URL", "http://127.0.0.1:11434/v1")
    EMBEDDING_API_KEY = model_setting("EMBEDDING_API_KEY", "")
    EMBEDDING_TIMEOUT_SECONDS = float(model_setting("EMBEDDING_TIMEOUT_SECONDS", "120"))
    EMBEDDING_PROFILE_ID = model_setting('EMBEDDING_PROFILE_ID', '')
    EMBEDDING_DIMENSIONS = int(model_setting('EMBEDDING_DIMENSIONS', '0'))
    EMBEDDING_BATCH_SIZE = int(model_setting('EMBEDDING_BATCH_SIZE', '8'))
    ANSWER_MODE = model_setting("ANSWER_MODE", "extractive")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    MAX_DOCUMENT_CHARACTERS = 2_000_000
    CHUNK_SIZE = 900
    CHUNK_OVERLAP = 120
    CONTEXT_CHAR_BUDGET = int(os.getenv("CONTEXT_CHAR_BUDGET", "4500"))
    HISTORY_CHAR_BUDGET = int(os.getenv("HISTORY_CHAR_BUDGET", "2000"))
    RETRIEVAL_MAX_CHUNKS = int(os.getenv("RETRIEVAL_MAX_CHUNKS", "20000"))
    SEMANTIC_MIN_SCORE = float(os.getenv("SEMANTIC_MIN_SCORE", "0.35"))
    AUTH_COOKIE_NAME = 'cps_session'
    AUTH_COOKIE_SECURE = os.getenv('AUTH_COOKIE_SECURE', 'false').lower() == 'true'
    AUTH_SESSION_HOURS = int(os.getenv('AUTH_SESSION_HOURS', '12'))
    AUTH_ALLOWED_ORIGINS = {FRONTEND_ORIGIN, 'http://127.0.0.1:5173', 'http://localhost:5173'}
    PASSWORD_HASH_METHOD = 'scrypt'
