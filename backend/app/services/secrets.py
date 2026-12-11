"""업체 API 인증 키·회신 서명 키 암호화 (Fernet: AES-128-CBC + HMAC-SHA256).

암호화 키는 루트 .env 의 VOC_SECRET_KEY (Fernet 키, 32바이트 base64) 를 쓴다.
없으면 backend/data/secret.key 를 만들어 쓴다 (개발 PC 용, git 제외 폴더). 키를 바꾸거나 잃으면
저장된 키를 풀 수 없으므로 업체가 API 등록 화면에서 다시 입력해야 한다.
"""
from __future__ import annotations

import logging
import os
import secrets as _secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from .. import config

log = logging.getLogger("voc.secrets")


class SecretError(RuntimeError):
    pass


@lru_cache
def _fernet() -> Fernet:
    key = os.environ.get("VOC_SECRET_KEY") or config._dotenv().get("VOC_SECRET_KEY", "")
    if not key:
        path = config.resolve("data/secret.key")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(Fernet.generate_key().decode(), encoding="ascii")
            log.warning("VOC_SECRET_KEY 가 없어 개발용 키를 만들었습니다: %s (운영은 .env 에 설정)", path)
        key = path.read_text(encoding="ascii").strip()
    try:
        return Fernet(key.encode())
    except ValueError as e:
        raise SecretError("VOC_SECRET_KEY 형식이 잘못되었습니다 (Fernet 키: 32바이트 urlsafe base64).") from e


def encrypt(plain: str | None) -> str | None:
    if not plain:
        return None
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt(token: str | None) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as e:
        raise SecretError("저장된 키를 풀 수 없습니다. 암호화 키가 바뀌었으면 API 등록 화면에서 키를 다시 입력하세요.") from e


def new_webhook_secret() -> str:
    return "whsec_" + _secrets.token_urlsafe(24)


def mask(plain: str) -> str:
    """화면 표시용: 앞 4자와 뒤 2자만 보여 준다."""
    if not plain:
        return ""
    return plain[:4] + "•" * 6 + plain[-2:] if len(plain) > 8 else "•" * 8
