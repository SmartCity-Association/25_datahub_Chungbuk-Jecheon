import runpy
import secrets
from pathlib import Path

import pytest


CONFIG = Path(__file__).resolve().parents[1] / "app" / "config.py"


@pytest.mark.parametrize("role", [None, "수집 담당자"])
def test_etl_database_login_settings(monkeypatch, role):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if role is None:
        monkeypatch.delenv("ETL_DB_USER", raising=False)
    else:
        monkeypatch.setenv("ETL_DB_USER", role)
    password = secrets.token_urlsafe(24) + "@:$' /"
    monkeypatch.setenv("ETL_DB_PASSWORD", password)
    monkeypatch.setenv("ADMIN_USERNAME", "운영 담당자")
    monkeypatch.setenv("ADMIN_PASSWORD", secrets.token_urlsafe(24))

    settings = runpy.run_path(str(CONFIG))
    assert settings["DATABASE_URL"].username == (role or "etl_writer")
    assert settings["DATABASE_URL"].password == password
    assert settings["ADMIN_USERNAME"] == "운영 담당자"


@pytest.mark.parametrize(
    ("name", "length"),
    [("ADMIN_USERNAME", 0), ("ADMIN_USERNAME", 101), ("ADMIN_PASSWORD", 0), ("ADMIN_PASSWORD", 1001)],
)
def test_unusable_admin_login_fails_at_startup(monkeypatch, name, length):
    monkeypatch.setenv(name, "a" * length)
    with pytest.raises(ValueError, match=name):
        runpy.run_path(str(CONFIG))
