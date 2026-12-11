from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    max_upload_mb: int = 20
    chunk_size: int = 700
    chunk_overlap: int = 120
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    enable_reranking: bool = True
    default_top_k: int = 5
    default_candidate_k: int = 20
    rrf_k: int = 60
    data_dir: Path = Path("./data")
    dev_role_header_enabled: bool = True
    internal_service_token: str | None = None
    cors_origins: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def metadata_path(self) -> Path:
        return self.data_dir / "metadata.json"

@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for p in (s.data_dir, s.upload_dir, s.index_dir, s.data_dir / "processed"):
        p.mkdir(parents=True, exist_ok=True)
    return s
