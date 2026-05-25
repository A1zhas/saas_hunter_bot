from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: str
    admin_user_id: int = 0

    telegram_api_id: int = 0
    telegram_api_hash: str = ""
    telegram_session_name: str = "saas_hunter"

    anthropic_api_key: str
    claude_model: str = "claude-sonnet-4-6"

    database_url: str = "sqlite+aiosqlite:///./saas_hunter.db"

    opportunity_score_threshold: float = 60.0
    max_posts_per_digest: int = 5

    scan_interval_minutes: int = 30
    digest_hour: int = 9

    # Proxy for Telegram Bot API (needed when api.telegram.org is blocked)
    # Examples: "http://127.0.0.1:8080" or "socks5://user:pass@host:port"
    https_proxy: str = ""


    @property
    def telethon_enabled(self) -> bool:
        return self.telegram_api_id != 0 and self.telegram_api_hash != ""


settings = Settings()
