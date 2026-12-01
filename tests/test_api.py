import json

import pytest
from fastapi.testclient import TestClient

from udt.core.api import create_app
from udt.paths import REPORTS


@pytest.fixture(scope="module")
def client():
    if not (REPORTS / "snapshot.json").exists():
        pytest.skip("run `udt snapshot` first")
    return TestClient(create_app())


def test_health_and_reads(client):
    h = client.get("/health").json()
    assert h["ok"] and h["validation_errors"] == 0
    dmas = client.get("/dmas").json()
    assert dmas and client.get(f"/dmas/{dmas[0]['id']}").status_code == 200
    assert client.get("/dmas/DMA-Z").status_code == 404
    pid = client.get("/network").json()["pipes"][0]["id"]
    assert client.get(f"/objects/{pid}").json()["type"] == "Pipe"
    assert "@prefix" in client.get("/ontology.ttl").text


def test_ask_and_validation(client):
    r = client.post("/ask", json={"question": "What is the crew plan today?"}).json()
    assert r["tool"] == "plan" and not r["refused"]
    assert client.post("/ask", json={"question": ""}).status_code == 422


def test_truth_is_never_served(client):
    truth = json.loads((REPORTS / "snapshot.json").read_text())["lab_truth"]
    for path in ("/network", "/dmas", "/plan", "/integration", "/health"):
        body = client.get(path).text
        assert "lab_truth" not in body and "running_leak_pipes" not in body
    assert isinstance(truth["running_leak_pipes"], list)
