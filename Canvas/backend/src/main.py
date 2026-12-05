from fastapi import FastAPI

from src.core.exceptions import register_exception_handlers
from src.core.logging import configure_logging
from src.core.middleware import register_middleware
from src.modules.access.router import router as access_router
from src.modules.agent.router import router as agent_router
from src.modules.apps.router import router as apps_router
from src.modules.auth.router import router as auth_router
from src.modules.canvases.router import router as canvases_router
from src.modules.context.router import router as context_router
from src.modules.federation.router import router as federation_router
from src.modules.health.router import router as health_router
from src.modules.query.router import router as query_router
from src.modules.sessions.router import router as sessions_router

configure_logging()

app = FastAPI(
    title="AI Analytics Canvas API",
    description="Governed NL → QueryPlan → SQL → widget pipeline (demo, mock planner).",
    version="0.1.0",
)

register_middleware(app)
register_exception_handlers(app)

app.include_router(health_router)
app.include_router(context_router)
app.include_router(apps_router)
app.include_router(agent_router)
app.include_router(query_router)
app.include_router(canvases_router)
app.include_router(auth_router)
app.include_router(access_router)
app.include_router(sessions_router)
app.include_router(federation_router)
