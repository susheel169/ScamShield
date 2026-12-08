from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from dotenv import dotenv_values
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[3]


def local_environment():
    # Passwords are literal strings, even when they contain shell-style variable references.
    values = dotenv_values(ROOT / ".env", encoding="utf-8", interpolate=False)
    return {
        k.removeprefix("SCAMSHIELD_").lower(): v
        for k, v in values.items()
        if k.startswith("SCAMSHIELD_") and v is not None
    }


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SCAMSHIELD_",
        extra="ignore",
        hide_input_in_errors=True,
    )
    env: Literal["development", "test", "production"] = "development"
    db_host: str = "localhost"
    db_port: int = Field(5432, ge=1, le=65535)
    db_name: str = "scamshield"
    db_user: str = "scamshield_app"
    db_password: SecretStr
    db_sslmode: Literal["prefer", "require", "verify-ca", "verify-full"] = "prefer"
    db_ca: str | None = None
    secret: SecretStr
    origins: str = "http://localhost:5173,http://localhost:8000"
    hosts: str = "localhost,127.0.0.1"
    rdap_enabled: bool = False
    webrisk_key: SecretStr | None = None
    tesseract_path: str = "tesseract"
    ocr_languages: str = "eng"
    backend_port: int = Field(8000, ge=1, le=65535)
    session_hours: int = Field(168, ge=1, le=720)

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        return init_settings, env_settings, local_environment, file_secret_settings

    @property
    def allowed_origins(self) -> list[str]:
        return [item.strip() for item in self.origins.split(",") if item.strip()]

    @property
    def allowed_hosts(self) -> list[str]:
        return [item.strip() for item in self.hosts.split(",") if item.strip()]

    @property
    def secure(self) -> bool:
        return self.env == "production"

    @model_validator(mode="after")
    def validate_boundary(self):
        permitted_db = "scamshield_test" if self.env == "test" else "scamshield"
        if self.db_name != permitted_db:
            raise ValueError("Use the dedicated database for this environment.")
        if len(self.secret.get_secret_value()) < 32 or not self.db_password.get_secret_value():
            raise ValueError("Configure a database password and a random application secret.")
        if not self.allowed_hosts or any(
            any(c in host for c in "*/:@?# ") for host in self.allowed_hosts
        ):
            raise ValueError("Use exact hostnames.")
        if not self.allowed_origins:
            raise ValueError("Configure at least one browser origin.")
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or parsed.hostname not in self.allowed_hosts
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
                or (self.secure and parsed.scheme != "https")
            ):
                raise ValueError("Use exact browser origins with trusted hosts.")
        if self.secure and self.db_sslmode != "verify-full":
            raise ValueError("Production database connections require verified TLS.")
        return self

    @property
    def database_url(self) -> URL:
        query = {"sslmode": self.db_sslmode, "connect_timeout": "4"}
        if self.db_ca or self.secure:
            query["sslrootcert"] = self.db_ca or "system"
        return URL.create(
            "postgresql+psycopg",
            self.db_user,
            self.db_password.get_secret_value(),
            self.db_host,
            self.db_port,
            self.db_name,
            query=query,
        )


@lru_cache
def settings() -> Settings:
    return Settings()
