"""Senha (PBKDF2) e token de sessão (HMAC) só com a stdlib.

O segredo de sessão é por usuário (tabela `app_user`) e é rotacionado na
troca de senha, o que invalida todas as sessões anteriores daquele usuário.
O token carrega o `uid` do usuário.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time

_ITERATIONS = 600_000
_COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 dias


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        _ITERATIONS,
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode(),
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), salt, int(iterations)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, expected)


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def make_token(secret: str, user_id: int) -> str:
    payload = {"uid": user_id, "exp": int(time.time()) + _COOKIE_MAX_AGE}
    payload_b64 = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )
    signature = hmac.new(
        secret.encode(), payload_b64.encode(), hashlib.sha256
    ).hexdigest()
    return f"{payload_b64}.{signature}"


def peek_user_id(token: str | None) -> int | None:
    """Lê o uid do payload SEM verificar a assinatura (só para localizar a chave)."""
    if not token:
        return None
    try:
        payload_b64 = token.rsplit(".", 1)[0]
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        return int(payload["uid"])
    except (ValueError, KeyError, TypeError):
        return None


def verify_token(secret: str, token: str | None) -> int | None:
    """Retorna o uid do token válido ou None."""
    if not token:
        return None
    try:
        payload_b64, signature = token.rsplit(".", 1)
    except ValueError:
        return None
    expected = hmac.new(
        secret.encode(), payload_b64.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return None
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        if int(payload["exp"]) <= int(time.time()):
            return None
        return int(payload["uid"])
    except (ValueError, KeyError, TypeError):
        return None


SESSION_MAX_AGE = _COOKIE_MAX_AGE
