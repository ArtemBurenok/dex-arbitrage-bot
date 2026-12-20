from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True)

    VOLUME: int
    VOLUMES: list[int] = [100, 200, 300, 500, 1000, 2000, 3000, 5000, 10000]
    MIN_PROFIT: int
    BLACK_LIST: list[str] = []

    TELEGRAM_BOT_TOKEN: str

    BINGX_API_KEY: str = ""
    BINGX_API_SECRET: str = ""

    BYBIT_API_KEY: str = ""
    BYBIT_API_SECRET: str = ""

    OKX_API_KEY: str = ""
    OKX_API_SECRET: str = ""
    OKX_API_PASSWORD: str = ""

    MEXC_API_KEY: str = ""
    MEXC_API_SECRET: str = ""


settings = Settings()
