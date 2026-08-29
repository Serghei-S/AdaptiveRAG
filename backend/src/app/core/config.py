from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Local arXiv Research Assistant"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    database_url: str = (
        "postgresql+asyncpg://arxiv:arxiv_dev_password@localhost:5432/arxiv_assistant"
    )
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "arxiv_chunks"

    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_base_model: str = "qwen3.5:4b-q4_K_M"
    ollama_large_model: str = "qwen3.5:9b-q4_K_M"
    ollama_embedding_model: str = "qwen3-embedding:0.6b"
    ollama_embedding_dimensions: int = Field(default=768, ge=128, le=4_096)
    ollama_embedding_batch_size: int = Field(default=8, ge=1, le=64)
    ollama_num_ctx: int = Field(default=4_096, ge=1_024, le=32_768)
    ollama_keep_alive: str = "5m"
    ollama_load_timeout_seconds: float = Field(default=600, gt=0)

    default_max_papers: int = Field(default=8, ge=1, le=25)
    sample_dataset_path: Path = Path("/data/sample_rag_hallucination/chunks.jsonl")
    retrieval_top_k: int = Field(default=8, ge=1, le=30)
    retrieval_score_threshold: float = Field(default=0.2, ge=-1, le=1)
    rag_context_max_chars: int = Field(default=9_000, ge=2_000, le=40_000)
    rag_max_output_tokens: int = Field(default=700, ge=64, le=2_048)
    arxiv_request_delay_seconds: float = Field(default=3.0, ge=0)
    external_request_timeout_seconds: float = Field(default=10.0, gt=0)

    cloud_fallback_enabled: bool = False
    cloud_llm_base_url: str = ""
    cloud_llm_api_key: str = ""
    cloud_llm_model: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
