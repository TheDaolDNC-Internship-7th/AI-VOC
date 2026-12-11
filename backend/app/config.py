"""config.yaml과 개인 .env의 모델 프로필을 로드한다."""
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
    env = _dotenv()

    def setting(key: str, default: str = "") -> str:
        return os.environ.get(key, env.get(key, default)).strip()

    profile = setting("VOC_MODEL_PROFILE", "local")
    cfg["model_profile"] = profile
    if profile == "runpod":
        required = ("RUNPOD_BASE_URL", "RUNPOD_API_KEY", "RUNPOD_CHAT_MODEL")
        missing = [key for key in required if not setting(key)]
        if missing:
            raise ValueError("RunPod 설정 누락: " + ", ".join(missing))
        cfg["ai"].update(
            mode="openai", base_url=setting("RUNPOD_BASE_URL"), api_key=setting("RUNPOD_API_KEY"),
            chat_model=setting("RUNPOD_CHAT_MODEL"),
            vision_model=setting("RUNPOD_VISION_MODEL") or setting("RUNPOD_CHAT_MODEL"),
        )  # extra_body(생각 끄기 reasoning_effort: none)는 config.yaml 값을 그대로 쓴다 — Pod도 Ollama
        cfg["embedding"]["mode"] = "openai"
        return cfg
    if profile != "local":
        raise ValueError("VOC_MODEL_PROFILE은 local 또는 runpod여야 합니다.")
    if os.getenv("VOC_AI_MODE"):
        cfg["ai"]["mode"] = os.environ["VOC_AI_MODE"]
    if os.getenv("VOC_EMBED_MODE"):
        cfg["embedding"]["mode"] = os.environ["VOC_EMBED_MODE"]
    return cfg


def upload_dir() -> Path:
    p = resolve(get()["storage"]["upload_dir"])
    p.mkdir(parents=True, exist_ok=True)
    return p


def _dotenv() -> dict[str, str]:
    """저장소 루트 .env 를 읽는다 (환경변수가 아니면 반영되지 않는 값을 위해)."""
    env_file = BASE_DIR.parent / ".env"
    values: dict[str, str] = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.split(" #", 1)[0].strip().strip("\"'")
    return values


def database_url() -> str:
    """PostgreSQL 접속 주소. 우선순위: 환경변수 DATABASE_URL > .env DATABASE_URL > POSTGRES_* 로 조합.

    SQLAlchemy 형식(postgresql+psycopg://)도 받아서 psycopg 형식(postgresql://)으로 바꾼다.
    """
    values = _dotenv()
    url = os.getenv("DATABASE_URL") or values.get("DATABASE_URL")
    if url:
        scheme, sep, rest = url.partition("://")
        if sep and scheme.startswith("postgresql+"):
            url = f"postgresql://{rest}"
        return url

    def get(key: str, default: str) -> str:
        return os.getenv(key) or values.get(key) or default

    return (f"postgresql://{get('POSTGRES_USER', 'voc')}:{get('POSTGRES_PASSWORD', 'voc')}"
            f"@127.0.0.1:{get('POSTGRES_PORT', '5432')}/{get('POSTGRES_DB', 'voc')}")
