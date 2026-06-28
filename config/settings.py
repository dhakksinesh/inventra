import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    openweather_api_key: str = os.getenv("OPENWEATHER_API_KEY", "")
    openweather_base_url: str = os.getenv(
        "OPENWEATHER_BASE_URL",
        "https://api.openweathermap.org/data/2.5",
    )

    database_path: str = os.getenv("DATABASE_PATH", "./database/inventra.db")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    weather_cache_ttl: int = int(os.getenv("WEATHER_CACHE_TTL", "1800"))
    max_conversation_history: int = int(os.getenv("MAX_CONVERSATION_HISTORY", "10"))
    pinecone_api_key: str = os.getenv("PINECONE_API_KEY", "")
    pinecone_index_name: str = os.getenv("PINECONE_INDEX_NAME", "inventra")
    pinecone_embedding_dim: int = int(os.getenv("PINECONE_EMBEDDING_DIM", "1024"))
    pinecone_embedding_model: str = os.getenv("PINECONE_EMBEDDING_MODEL", "llama-text-embed-v2")

    @property
    def db_path_resolved(self) -> Path:
        db_path = Path(self.database_path)
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return db_path.resolve()


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
