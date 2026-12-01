import pytest

from udt.lab.run import prepare


@pytest.fixture(scope="session")
def prep():
    return prepare("dev", 1)
