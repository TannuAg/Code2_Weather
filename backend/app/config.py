from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    redis_url: str

    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    gemini_api_key: str
    gemini_model: str = "gemini-flash-latest"

    weather_api_key: str
    weather_api_base_url: str = "https://api.weatherapi.com/v1"
    weather_forecast_days: int = 3  # WeatherAPI.com free-tier max; Phase 4 range-checks against this

    cors_origins: str = "http://localhost:5173"  # comma-separated frontend origin(s)


settings = Settings()
