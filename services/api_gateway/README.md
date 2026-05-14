# SoundConnect API Gateway

Single backend entrypoint for the future client application.

Run from the repository root:

```bash
PYTHONPATH=. .venv39/bin/python -m uvicorn services.api_gateway.app.main:app --host 127.0.0.1 --port 8080
```

Default upstream services:

```text
auth_service      http://127.0.0.1:8001
ingestion_service http://127.0.0.1:8000
embedding_service http://127.0.0.1:8002
report_service    http://127.0.0.1:8003
```

Environment overrides:

```text
AUTH_SERVICE_URL
INGESTION_SERVICE_URL
EMBEDDING_SERVICE_URL
REPORT_SERVICE_URL
GATEWAY_REQUEST_TIMEOUT_SECONDS
GATEWAY_CORS_ALLOW_ORIGINS
```

Gateway routes:

```text
/api/auth/*                         -> auth_service
/api/users/*                        -> auth_service
/api/v1/assets/*                    -> ingestion_service
/api/v1/embeddings/*                -> embedding_service
/api/v1/features/*                  -> embedding_service
/api/v1/matches/*                   -> embedding_service
/api/v1/reports/*                   -> report_service
/api/v1/deletion-requests/*         -> report_service
/api/v1/admin/deletion-requests/*   -> report_service
```

Health:

```text
GET /health
GET /health/services
```
