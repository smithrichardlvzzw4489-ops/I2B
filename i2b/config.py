from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    data_dir: Path = Field(
        default=Path("data"),
        validation_alias=AliasChoices("DATA_DIR", "I2B_DATA_DIR"),
    )

    # Reddit: optional OAuth (recommended). If empty, collector uses public JSON with strict UA.
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "I2B/0.1 (automated research; contact: set I2B_CONTACT_EMAIL)"

    # Optional LLM for structured extraction
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Pipeline knobs
    hn_max_items: int = 120
    reddit_max_posts_per_sub: int = 40
    cluster_similarity: float = 0.35
    opportunity_min_score: float = 50.0
    # If nothing clears the absolute threshold, still emit top-K for review (relative ranking).
    opportunity_top_k: int = 12

    # US / English bias defaults
    default_subreddits: str = Field(
        default=(
            "apple,iosprogramming,swift,SideProject,SaaS,Entrepreneur,"
            "technology,artificial,MachineLearning,LocalLLaMA"
        )
    )
    default_rss_feeds: str = Field(
        default=(
            "https://hnrss.org/newest?points=100&count=100;"
            "https://www.apple.com/newsroom/rss-feed.rss;"
            "https://developer.apple.com/news/rss/news.rss"
        )
    )

    # Production web（Docker / Nginx）；环境变量可用 BEHIND_PROXY 或 I2B_BEHIND_PROXY
    behind_proxy: bool = Field(
        default=False,
        description="信任反向代理的 X-Forwarded-* 头",
        validation_alias=AliasChoices("BEHIND_PROXY", "I2B_BEHIND_PROXY"),
    )
    trusted_hosts: str = Field(
        default="",
        description="允许的 Host 白名单，逗号分隔；留空则不启用 Host 校验",
        validation_alias=AliasChoices("TRUSTED_HOSTS", "I2B_TRUSTED_HOSTS"),
    )


def default_settings() -> Settings:
    return Settings()
