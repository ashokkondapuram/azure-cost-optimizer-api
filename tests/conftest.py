import os
import tempfile

# Must run before any `app` import: tests that touch the default SessionLocal need a private,
# schema-initialised DB, not whatever ./azurefinops.db happens to contain (order-dependent).
_TMP = tempfile.mkdtemp(prefix="costopt-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/tests.db"

import pytest  # noqa: E402


def pytest_sessionstart(session):
    from app.database import engine
    from app.models import Base

    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def _clear_perf_caches():
    # Process-global TTL caches are keyed by subscription id; tests reuse ids with different data.
    from app.perf_cache import clear_subscription_read_caches

    clear_subscription_read_caches()
    yield
