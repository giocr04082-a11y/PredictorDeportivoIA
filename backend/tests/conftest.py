import pytest

from app.main import app
from app.core.auth import require_auth


@pytest.fixture(autouse=True)
def authenticated_test_client():
    previous = app.dependency_overrides.copy()

    app.dependency_overrides[require_auth] = lambda: True

    yield

    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
