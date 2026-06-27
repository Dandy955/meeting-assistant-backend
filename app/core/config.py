"""全局配置：从 .env / 环境变量加载。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # 服务
    port: int = 8000
    # CORS 允许来源（英文逗号分隔的字符串，运行时拆分）
    cors_origins: str = (
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173"
    )

    # 数据目录
    static_data_dir: Path = PROJECT_ROOT / "app" / "data" / "static"
    mock_data_dir: Path = PROJECT_ROOT / "app" / "data" / "mock"

    # 切换 mock / DB
    use_mock_data: bool = True

    # 可选：用于本地预览原型 HTML（指向 /workspace/output 等）
    static_demo_dir: Path | None = None

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
