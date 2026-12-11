import secrets

import pytest


@pytest.fixture(scope="session", autouse=True)
def configure_test_process(tmp_path_factory):
    with pytest.MonkeyPatch.context() as env:
        env.setenv("DATA_DIR", str(tmp_path_factory.mktemp("etl-settings")))
        env.setenv("UPLOAD_DIR", str(tmp_path_factory.mktemp("etl-uploads")))
        env.setenv("ETL_DB_PASSWORD", secrets.token_urlsafe(32))
        env.setenv("ADMIN_PASSWORD", secrets.token_urlsafe(32))
        yield
