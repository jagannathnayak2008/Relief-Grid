from datetime import datetime, timezone
from fastapi import APIRouter
from app.config import get_settings
from app.db.supabase_client import check_supabase_status
from app.schemas import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    supabase_status = check_supabase_status()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc).isoformat(),
        simulationMode=True,
        supabaseConfigured=settings.is_supabase_configured,
        supabaseStatus=supabase_status,
        geminiConfigured=settings.is_gemini_configured,
    )
