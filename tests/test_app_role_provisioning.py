from pathlib import Path


def test_app_role_provisioning_is_least_privilege_and_tenant_scoped():
    sql = Path("scripts/provision_atlas_app_role.sql").read_text().upper()
    assert "CREATE ROLE ATLAS_APP" in sql
    assert "NOSUPERUSER" in sql
    assert "NOBYPASSRLS" in sql
    assert "NOCREATEDB" in sql
    assert "NOCREATEROLE" in sql
    assert "NOINHERIT" in sql
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON" in sql
    assert "GRANT SELECT ON" in sql
    assert "GRANT ALL" not in sql
    assert "BYPASSRLS" in sql


def test_app_role_provisioning_never_embeds_a_password():
    sql = Path("scripts/provision_atlas_app_role.sql").read_text().lower()
    assert "identified by" not in sql
    assert "password '" not in sql
    assert "\\password atlas_app" in sql
