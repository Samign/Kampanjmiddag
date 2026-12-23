"""All settings, read from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://localhost/kampanjmiddag"

    # LLM (Ollama). Empty URL = run on the built-in word list only.
    ollama_url: str = ""
    ollama_model: str = "llama3.1:8b-instruct-q4_0"
    # Same as FoodDecider. Ollama reloads the model when this differs between requests, so two apps
    # sharing one Ollama must agree on it.
    ollama_num_ctx: int = 8192
    llm_timeout_s: float = 110

    # Which shop's offers to read
    willys_store_id: str = "2110"
    ica_store_id: str = "1004028"
    coop_store_id: str = "730400"

    # Recipes (recept.se). robots.txt asks for at least one second between requests.
    recipe_delay_s: float = 1.0
    recipes_per_term: int = 12
    terms_per_run: int = 80
    term_max_age_days: int = 14

    # Daily refresh, local time
    refresh_at: str = "05:30"
    timezone: str = "Europe/Stockholm"


@lru_cache
def settings() -> Settings:
    return Settings()
