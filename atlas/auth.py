"""Minimal Streamlit OIDC identity and deployment-secret boundary."""
from __future__ import annotations

import os
from typing import Any


def get_setting(name: str, default: Any = None) -> Any:
    """Read an environment setting first, then Streamlit's private secrets store."""
    value = os.getenv(name)
    if value not in (None, ""):
        return value
    try:
        import streamlit as st
        value = st.secrets.get(name)
    except Exception:
        value = None
    return default if value in (None, "") else value


def authentication_required() -> bool:
    return str(get_setting("ATLAS_REQUIRE_AUTH", "false")).strip().lower() in {
        "1", "true", "yes", "on"
    }


def authenticated_subject(user: Any) -> str | None:
    """Return the OIDC subject only for a completed login; never trust a form field."""
    if user is None or not bool(getattr(user, "is_logged_in", False)):
        return None
    subject = str(getattr(user, "sub", "") or "").strip()
    if not subject:
        raise RuntimeError("OIDC login completed without a stable subject identifier.")
    return subject
