"""Configuration management for ELLIS Members Intelligence Scraper."""

import os
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # API Keys (optional)
    brave_api_key: Optional[str] = Field(None, env="BRAVE_API_KEY")
    deepinfra_api_key: Optional[str] = Field(None, env="DEEPINFRA_API_KEY")
    
    # Crawling settings
    user_agent: str = Field(
        "ELLIS-Scraper/1.0 (+contact: your-email@example.com)",
        env="USER_AGENT"
    )
    max_concurrency: int = Field(6, env="MAX_CONCURRENCY")
    request_delay_seconds: float = Field(0.6, env="REQUEST_DELAY_SECONDS")
    timeout_seconds: int = Field(20, env="TIMEOUT_SECONDS")
    
    # URLs
    members_url: str = Field(
        "https://ellis.eu/members",
        env="MEMBERS_URL"
    )
    
    # DeepInfra settings
    deepinfra_base_url: str = Field(
        "https://api.deepinfra.com/v1/openai/chat/completions",
        env="DEEPINFRA_BASE_URL"
    )
    deepinfra_model: str = Field(
        "google/gemma-3-27b-it",
        env="DEEPINFRA_MODEL"
    )
    
    class Config:
        """Pydantic configuration."""
        env_file = ".env"
        env_file_encoding = "utf-8"


# Global settings instance
settings = Settings()