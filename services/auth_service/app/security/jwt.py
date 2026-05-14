import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.core.config import settings


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


class JwtModule:
    def issue_access_token(self, user_id: int, roles: list[str]) -> tuple[str, int]:
        ttl_seconds = int(settings.ACCESS_TTL_MIN) * 60
        now = datetime.now(timezone.utc)
        exp = now + timedelta(seconds=ttl_seconds)

        token = self._encode(
            {
                "sub": str(user_id),
                "roles": roles,
                "type": "access",
                "jti": uuid4().hex,
                "iat": int(now.timestamp()),
                "exp": int(exp.timestamp()),
            }
        )
        return token, ttl_seconds

    def verify_access_token(self, token: str) -> dict:
        payload = self._decode(token)
        if payload.get("type") != "access":
            raise ValueError("Wrong token type")
        return payload

    def issue_refresh_token(self, user_id: int) -> tuple[str, datetime]:
        now = datetime.now(timezone.utc)
        exp = now + timedelta(days=int(settings.REFRESH_TTL_DAYS))

        token = self._encode(
            {
                "sub": str(user_id),
                "type": "refresh",
                "jti": uuid4().hex,
                "iat": int(now.timestamp()),
                "exp": int(exp.timestamp()),
            }
        )
        return token, exp

    def verify_refresh_token(self, token: str) -> dict:
        payload = self._decode(token)
        if payload.get("type") != "refresh":
            raise ValueError("Wrong token type")
        return payload

    def hash_refresh_token(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def _encode(self, payload: dict) -> str:
        if settings.JWT_ALG != "HS256":
            raise ValueError("Only HS256 is supported")

        header = {"alg": "HS256", "typ": "JWT"}
        header_part = _b64url_encode(
            json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        payload_part = _b64url_encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signing_input = f"{header_part}.{payload_part}".encode("ascii")
        signature = hmac.new(
            settings.JWT_SECRET.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()
        return f"{header_part}.{payload_part}.{_b64url_encode(signature)}"

    def _decode(self, token: str) -> dict:
        try:
            header_part, payload_part, signature_part = token.split(".")
        except ValueError as exc:
            raise ValueError("Invalid token format") from exc

        signing_input = f"{header_part}.{payload_part}".encode("ascii")
        expected_signature = hmac.new(
            settings.JWT_SECRET.encode("utf-8"),
            signing_input,
            hashlib.sha256,
        ).digest()

        try:
            signature = _b64url_decode(signature_part)
            payload = json.loads(_b64url_decode(payload_part))
        except Exception as exc:
            raise ValueError("Invalid token encoding") from exc

        if not hmac.compare_digest(signature, expected_signature):
            raise ValueError("Invalid token signature")

        exp = payload.get("exp")
        if exp is None or int(exp) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")

        return payload
