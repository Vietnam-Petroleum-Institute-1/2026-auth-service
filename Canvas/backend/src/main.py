from fastapi import FastAPI

from src.core.exceptions import register_exception_handlers
from src.core.logging import configure_logging
from src.core.middleware import register_middleware
from src.modules.auth.router import router as auth_router
from src.modules.directory_admin.router import router as directory_admin_router
from src.modules.federation.router import router as federation_router
from src.modules.health.router import router as health_router

configure_logging()

app = FastAPI(
    title="VPI Auth Service API",
    description="Shared Microsoft sign-in and sessions for VPI web apps.",
    version="0.2.0",
)

register_middleware(app)
register_exception_handlers(app)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(federation_router)
app.include_router(directory_admin_router)
