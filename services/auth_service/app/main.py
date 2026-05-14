from fastapi import FastAPI

from app.db.session import ensure_schema, ping_db

from app.api.v1.auth import router as auth_router
from app.api.v1.users import router as users_router
from app.api.v1.debug_users import router as debug_users_router
from app.api.v1.security_debug import router as sec_debug_router

app = FastAPI(title="Soundconnect Auth Service ")


@app.on_event("startup")
def on_startup() -> None:
    ensure_schema()


app.include_router(auth_router)  # <-- подключили роутер
#app.include_router(sec_debug_router)
app.include_router(users_router)
#app.include_router(debug_users_router)
@app.get("/health")
async def health():
    db_ok = ping_db()
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "auth_service",
        "db": "ok" if db_ok else "unavailable",
    }
