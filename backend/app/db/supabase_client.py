import logging
from typing import Optional
from supabase import create_client, Client
from app.config import get_settings

logger = logging.getLogger(__name__)
_supabase_client: Optional[Client] = None


def get_supabase_client() -> Optional[Client]:
    """Return a cached Supabase service-role client if configured."""
    global _supabase_client
    settings = get_settings()
    if not settings.is_supabase_configured:
        return None
    if _supabase_client is None:
        try:
            _supabase_client = create_client(
                settings.supabase_url.strip(),
                settings.supabase_service_role_key.strip(),
            )
        except Exception as exc:
            logger.warning("Failed to initialize Supabase client: %s", exc)
            return None
    return _supabase_client


def check_supabase_status() -> str:
    """Return a human-readable connection status without throwing."""
    settings = get_settings()
    if not settings.is_supabase_configured:
        return "not_configured_using_local_json"
    client = get_supabase_client()
    if client is None:
        return "client_init_failed"
    try:
        # Lightweight query to verify reachability once schema is applied
        client.table("scenarios").select("id").limit(1).execute()
        return "connected"
    except Exception as exc:
        logger.info("Supabase reachable check pending migration/table setup: %s", exc)
        return "configured_pending_schema"
