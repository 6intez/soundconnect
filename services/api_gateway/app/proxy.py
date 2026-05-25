from dataclasses import dataclass
import asyncio
import base64
import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request as UrlRequest
from urllib.request import urlopen

from fastapi import HTTPException, Request, status
from fastapi.responses import Response

from services.api_gateway.app.config import settings


@dataclass(frozen=True)
class ServiceRoute:
    name: str
    prefix: str
    base_url: str


ROUTES = [
    ServiceRoute("report_service", "/api/v1/admin/deletion-requests", settings.REPORT_SERVICE_URL),
    ServiceRoute("report_service", "/api/v1/deletion-requests", settings.REPORT_SERVICE_URL),
    ServiceRoute("report_service", "/api/v1/reports", settings.REPORT_SERVICE_URL),
    ServiceRoute("embedding_service", "/api/v1/embeddings", settings.EMBEDDING_SERVICE_URL),
    ServiceRoute("embedding_service", "/api/v1/features", settings.EMBEDDING_SERVICE_URL),
    ServiceRoute("embedding_service", "/api/v1/matches", settings.EMBEDDING_SERVICE_URL),
    ServiceRoute("ingestion_service", "/api/v1/assets", settings.INGESTION_SERVICE_URL),
    ServiceRoute("auth_service", "/api/auth", settings.AUTH_SERVICE_URL),
    ServiceRoute("auth_service", "/api/users", settings.AUTH_SERVICE_URL),
]


HOP_BY_HOP_HEADERS = {
    "connection",
    "content-encoding",
    "content-length",
    "host",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
}


def b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def verify_access_token(token: str) -> dict:
    if settings.JWT_ALG != "HS256":
        raise ValueError("Only HS256 is supported")

    header_part, payload_part, signature_part = token.split(".")
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    expected_signature = hmac.new(
        settings.JWT_SECRET.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()

    signature = b64url_decode(signature_part)
    if not hmac.compare_digest(signature, expected_signature):
        raise ValueError("Invalid token signature")

    payload = json.loads(b64url_decode(payload_part))
    if payload.get("type") != "access":
        raise ValueError("Wrong token type")

    exp = payload.get("exp")
    if exp is None or int(exp) < int(datetime.now(timezone.utc).timestamp()):
        raise ValueError("Token expired")

    return payload


def resolve_service(path: str) -> ServiceRoute:
    for route in ROUTES:
        if path == route.prefix or path.startswith(f"{route.prefix}/"):
            return route

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"No upstream service route configured for path: {path}",
    )


def build_upstream_url(base_url: str, path: str, query_string: bytes) -> str:
    url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))

    if query_string:
        url = f"{url}?{query_string.decode('utf-8')}"

    return url


def forward_headers(headers: Iterable[tuple[str, str]]) -> dict[str, str]:
    result = {}

    for key, value in headers:
        if key.lower() in HOP_BY_HOP_HEADERS:
            continue
        result[key] = value

    return result


def enrich_identity_headers(headers: dict[str, str]) -> dict[str, str]:
    authorization = headers.get("authorization") or headers.get("Authorization")
    if not authorization or not authorization.startswith("Bearer "):
        return headers

    try:
        payload = verify_access_token(authorization.removeprefix("Bearer ").strip())
    except Exception:
        return headers

    user_id = payload.get("sub")
    roles = payload.get("roles", [])
    if user_id:
        headers["X-User-Id"] = str(user_id)
    if isinstance(roles, list):
        headers["X-User-Roles"] = ",".join(str(role) for role in roles)

    return headers


def response_headers(headers: Iterable[tuple[str, str]]) -> dict[str, str]:
    result = {}

    for key, value in headers:
        if key.lower() in HOP_BY_HOP_HEADERS:
            continue
        result[key] = value

    return result


def send_upstream_request(
    method: str,
    url: str,
    body: bytes,
    headers: dict[str, str],
) -> Response:
    request = UrlRequest(
        url=url,
        data=body if body else None,
        headers=headers,
        method=method,
    )

    try:
        with urlopen(request, timeout=settings.REQUEST_TIMEOUT_SECONDS) as upstream:
            content = upstream.read()
            return Response(
                content=content,
                status_code=upstream.status,
                headers=response_headers(upstream.headers.items()),
                media_type=upstream.headers.get_content_type(),
            )
    except HTTPError as exc:
        return Response(
            content=exc.read(),
            status_code=exc.code,
            headers=response_headers(exc.headers.items()),
            media_type=exc.headers.get_content_type(),
        )
    except URLError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Upstream service unavailable: {exc.reason}",
        ) from exc


async def proxy_request(path: str, request: Request) -> Response:
    full_path = f"/api/{path}"
    route = resolve_service(full_path)
    body = await request.body()
    upstream_url = build_upstream_url(
        base_url=route.base_url,
        path=full_path,
        query_string=request.scope.get("query_string", b""),
    )

    return await asyncio.to_thread(
        send_upstream_request,
        request.method,
        upstream_url,
        body,
        enrich_identity_headers(forward_headers(request.headers.items())),
    )
