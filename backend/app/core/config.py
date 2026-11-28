from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./securevault.db"
    secret_key: str = "change-me"
    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"
    # Host-header allowlist (comma separated). Production must list the real API hostname(s).
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    expose_docs: bool | None = None  # None = on in development, off in production

    # Sessions
    session_ttl_minutes: int = 60            # idle timeout (sliding)
    session_absolute_max_hours: int = 12     # hard cap regardless of activity
    reset_token_ttl_minutes: int = 15
    max_reset_tokens_per_hour: int = 3

    # Brute-force throttling (progressive delay, capped so it cannot lock a user out for long)
    login_fail_threshold: int = 5            # failures per email before delays start
    login_ip_fail_threshold: int = 20        # failures per IP before delays start
    throttle_window_minutes: int = 15
    throttle_base_seconds: int = 60
    throttle_max_seconds: int = 900

    # Request limits
    max_body_bytes: int = 64 * 1024          # JSON API: nothing legitimate is larger
    rate_limit_enabled: bool = True
    rate_limit_global_per_minute: int = 600  # per client IP, all /api requests
    rate_limit_register_per_hour: int = 10
    rate_limit_forgot_per_hour: int = 10
    rate_limit_reset_per_hour: int = 20

    # Data minimisation (days kept after expiry/revocation). audit_logs are never purged.
    retention_sessions_days: int = 7
    retention_reset_tokens_days: int = 1
    retention_login_attempts_days: int = 35  # must stay >= the 30-day maximum of the admin activity chart

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def docs_enabled(self) -> bool:
        return self.expose_docs if self.expose_docs is not None else not self.is_production

    @staticmethod
    def _split(v: str) -> list[str]:
        return [x.strip() for x in v.split(",") if x.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return self._split(self.cors_origins)

    @property
    def allowed_host_list(self) -> list[str]:
        return self._split(self.allowed_hosts)

    def problems_for_production(self) -> list[str]:
        """Everything that must be true before this process may start in production."""
        p = []
        is_placeholder = self.secret_key == "change-me"  # nosec B105
        if is_placeholder or len(self.secret_key) < 32:
            p.append("SECRET_KEY must be a random value of at least 32 characters")
        if not self.cors_origin_list or any(not o.startswith("https://") for o in self.cors_origin_list):
            p.append("CORS_ORIGINS must list https:// origins only")
        if not self.frontend_url.startswith("https://"):
            p.append("FRONTEND_URL must be an https:// URL")
        hosts = self.allowed_host_list
        if not hosts or "*" in hosts or any(h.startswith("*") for h in hosts):
            p.append("ALLOWED_HOSTS must list explicit hostnames (no wildcards)")
        if self.max_body_bytes > 1024 * 1024:
            p.append("MAX_BODY_BYTES is unreasonably large for a JSON API")
        if not self.rate_limit_enabled:
            p.append("RATE_LIMIT_ENABLED must not be disabled")
        return p


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production:
        problems = s.problems_for_production()
        if problems:
            raise RuntimeError("Unsafe production configuration:\n- " + "\n- ".join(problems))
    return s
