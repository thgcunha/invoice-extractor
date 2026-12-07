"""Configuração carregada do ambiente ou de um arquivo local."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(default="sqlite+aiosqlite:///./invoice-extractor.sqlite3", repr=False)
    max_upload_files: int = Field(default=10, ge=1, le=20)
    max_upload_mb: int = Field(default=10, ge=1, le=20)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
