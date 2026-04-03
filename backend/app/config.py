from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    anthropic_api_key: str = ""
    deepseek_api_key: str = ""
    dashscope_api_key: str = ""
    custom_api_base: str = ""
    custom_api_key: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
