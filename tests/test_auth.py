from types import SimpleNamespace

import pytest

from atlas.auth import authenticated_subject, authentication_required, get_setting


def test_authentication_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ATLAS_REQUIRE_AUTH", raising=False)
    assert authentication_required() is False


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
def test_authentication_flag_accepts_explicit_truthy_values(monkeypatch, value):
    monkeypatch.setenv("ATLAS_REQUIRE_AUTH", value)
    assert authentication_required() is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off", ""])
def test_authentication_flag_rejects_false_values(monkeypatch, value):
    monkeypatch.setenv("ATLAS_REQUIRE_AUTH", value)
    assert authentication_required() is False


def test_environment_settings_take_precedence(monkeypatch):
    monkeypatch.setenv("ATLAS_APP_DATABASE_URL", "postgresql://app:test@localhost/atlas")
    assert get_setting("ATLAS_APP_DATABASE_URL") == "postgresql://app:test@localhost/atlas"


def test_authenticated_subject_requires_completed_login():
    assert authenticated_subject(SimpleNamespace(is_logged_in=False, sub="user-1")) is None
    assert authenticated_subject(SimpleNamespace(is_logged_in=True, sub="oidc-subject-123")) == "oidc-subject-123"


def test_authenticated_subject_fails_closed_without_stable_subject():
    with pytest.raises(RuntimeError, match="stable subject identifier"):
        authenticated_subject(SimpleNamespace(is_logged_in=True, sub=""))
