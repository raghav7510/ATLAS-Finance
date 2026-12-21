"""Minimal Streamlit OIDC identity boundary for private ATLAS workspaces."""
from __future__ import annotations

import os
from typing import Any


def authentication_required() -> bool:
    return os.getenv("ATLAS_REQUIRE_AUTH", "false").strip().lower() in {"1", "true", "yes", "on"}


def authenticated_subject(user: Any) -> str | None:
    """Return the OIDC subject only for a completed login; never trust a form field."""
    if user is None or not bool(getattr(user, "is_logged_in", False)):
        return None
    subject = str(getattr(user, "sub", "") or "").strip()
    if not subject:
        raise RuntimeError("OIDC login completed without a stable subject identifier.")
    return subject
