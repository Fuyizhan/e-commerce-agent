import hashlib
import os

from app.config import get_settings


def _configure_env() -> bool:
    settings = get_settings()
    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return False
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)
    return True


def create_business_trace_id(seed: str) -> str:
    if _configure_env():
        try:
            from langfuse import get_client

            return get_client().create_trace_id(seed=seed)
        except Exception:
            pass
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def get_callback_handler():
    if not _configure_env():
        return None
    try:
        from langfuse.langchain import CallbackHandler

        return CallbackHandler()
    except Exception:
        return None


def get_langfuse_base_url() -> str:
    return get_settings().langfuse_host.rstrip("/")