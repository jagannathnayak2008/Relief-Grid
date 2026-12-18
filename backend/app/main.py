import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import get_settings
from app.routers.health import router as health_router
from app.routers.scenario import router as scenario_router
from app.routers.plan import router as plan_router
from app.routers.agent import router as agent_router
from app.routers.approval import router as approval_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("reliefgrid")

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="ReliefGrid Agentic AI Disaster Intelligence & Resource Allocation API (Simulated Data Only)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):517\d$" if settings.environment == "development" else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if settings.environment == "development" else "Unexpected server error",
        },
    )


app.include_router(health_router)
app.include_router(scenario_router)
app.include_router(plan_router)
app.include_router(agent_router)
app.include_router(approval_router)


@app.get("/")
def root() -> dict:
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "health": "/api/health",
        "scenario": "/api/scenario",
        "plan": "/api/plan",
        "whatif": "/api/whatif",
        "agentRun": "/api/agent/run",
        "simulationMode": True,
    }
