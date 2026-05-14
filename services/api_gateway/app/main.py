import asyncio
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from services.api_gateway.app.config import settings
from services.api_gateway.app.proxy import ROUTES, proxy_request


app = FastAPI(title="SoundConnect API Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


SERVICE_HEALTH_URLS = {
    "auth_service": settings.AUTH_SERVICE_URL,
    "ingestion_service": settings.INGESTION_SERVICE_URL,
    "embedding_service": settings.EMBEDDING_SERVICE_URL,
    "report_service": settings.REPORT_SERVICE_URL,
}


def read_service_health(name: str, base_url: str) -> dict:
    url = f"{base_url.rstrip('/')}/health"

    try:
        with urlopen(url, timeout=5) as response:
            return {
                "service": name,
                "status_code": response.status,
                "available": 200 <= response.status < 500,
                "body": response.read().decode("utf-8"),
            }
    except HTTPError as exc:
        return {
            "service": name,
            "status_code": exc.code,
            "available": True,
            "body": exc.read().decode("utf-8"),
        }
    except URLError as exc:
        return {
            "service": name,
            "status_code": None,
            "available": False,
            "error": str(exc.reason),
        }


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "api_gateway",
        "routes": [
            {
                "prefix": route.prefix,
                "service": route.name,
                "base_url": route.base_url,
            }
            for route in ROUTES
        ],
    }


@app.get("/health/services")
async def services_health() -> dict:
    checks = await asyncio.gather(
        *[
            asyncio.to_thread(read_service_health, name, base_url)
            for name, base_url in SERVICE_HEALTH_URLS.items()
        ]
    )

    return {
        "status": "ok" if all(item["available"] for item in checks) else "degraded",
        "service": "api_gateway",
        "items": checks,
    }


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def api_proxy(path: str, request: Request) -> Response:
    return await proxy_request(path, request)
