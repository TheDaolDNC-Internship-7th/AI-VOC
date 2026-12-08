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
