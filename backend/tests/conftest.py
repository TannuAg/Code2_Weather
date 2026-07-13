import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    # Session-scoped and used as a context manager: TestClient opens one
    # event loop for its whole "with" block, and the DB engine / Redis
    # client's connection pools bind to whichever loop first uses them. A
    # function-scoped fixture would tear down and recreate that loop per
    # test, breaking those pools on the next test that touches them.
    with TestClient(app) as c:
        yield c
