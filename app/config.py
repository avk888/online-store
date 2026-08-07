"""
Centralized application configuration.

All configuration is sourced from environment variables (see .env.example).
Using pydantic-settings gives us validation + type coercion for free, and a
single object (`settings`) that can be imported anywhere in the app instead
of scattering `os.getenv()` calls throughout the codebase.
"""

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App -------------------------------------------------------------
    app_env: str = "development"
    log_level: str = "INFO"
    secret_key: str = "dev-secret-key-change-me"

    # Firebase ----------------------------------------------------------
    firebase_credentials_path: Optional[str] = "firebase/service-account.json"
    firebase_credentials_json: Optional[str] = None
    firebase_project_id: str = "your-firebase-project-id"
    firebase_storage_bucket: str = "your-firebase-project-id.appspot.com"

    # Firebase Web SDK config (public values -- safe to expose to the admin
    # login page's client-side JS; these are NOT the service account secret).
    # See: https://firebase.google.com/docs/projects/api-keys
    firebase_web_api_key: str = ""
    firebase_web_auth_domain: str = ""

    # Admin auth ----------------------------------------------------------
    admin_session_cookie_name: str = "store_admin_session"
    admin_session_expire_minutes: int = 120

    # Pagination / misc ----------------------------------------------------------
    default_page_size: int = 12
    max_page_size: int = 48
    low_stock_threshold: int = 5

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def firebase_web_auth_domain_resolved(self) -> str:
        return self.firebase_web_auth_domain or f"{self.firebase_project_id}.firebaseapp.com"


@lru_cache
def get_settings() -> Settings:
    """
    Cached settings accessor. Using lru_cache means the .env file is parsed
    only once per process, and every part of the app shares the same
    Settings instance.
    """
    return Settings()


settings = get_settings()
