
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    upstash_redis_url: str
    database_url: str
    gemini_api_key: str = ""
    gemini_model: str = ""
    consumer_name: str = ""
    run_worker: bool = False
    worker_block_ms: int = 5000
    ingest_api_key: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
