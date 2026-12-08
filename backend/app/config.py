"""config.yaml 로드. 환경변수 VOC_AI_MODE / VOC_EMBED_MODE 가 있으면 우선."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent


def resolve(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else BASE_DIR / path


@lru_cache
def get() -> dict:
    with open(BASE_DIR / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if os.getenv("VOC_AI_MODE"):
        cfg["ai"]["mode"] = os.environ["VOC_AI_MODE"]
    if os.getenv("VOC_EMBED_MODE"):
        cfg["embedding"]["mode"] = os.environ["VOC_EMBED_MODE"]
    return cfg


def upload_dir() -> Path:
    p = resolve(get()["storage"]["upload_dir"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def database_url() -> str:
    """Resolve the local Compose PostgreSQL URL, including values in the root .env."""
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = BASE_DIR.parent / ".env"
    values: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    user = os.getenv("POSTGRES_USER", values.get("POSTGRES_USER", "voc"))
    password = os.getenv("POSTGRES_PASSWORD", values.get("POSTGRES_PASSWORD", "voc"))
    database = os.getenv("POSTGRES_DB", values.get("POSTGRES_DB", "voc"))
    port = os.getenv("POSTGRES_PORT", values.get("POSTGRES_PORT", "5432"))
    return f"postgresql://{user}:{password}@127.0.0.1:{port}/{database}"
