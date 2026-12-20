from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FRMS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://frms:frms@localhost:5432/frms"
    first_year: int = 2015
    last_year: int = 2025
    # Differences at or below this amount (AED) are treated as rounding in the JV/TB reconciliation.
    recon_tolerance: float = 1.0
    admin_user: str = "admin"
    # Used only when the admin user is first created. Change it in the app (Change password) afterwards.
    admin_password: str = "admin@123"
    session_hours: int = 12
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    @property
    def years(self) -> list[int]:
        return list(range(self.first_year, self.last_year + 1))


settings = Settings()
