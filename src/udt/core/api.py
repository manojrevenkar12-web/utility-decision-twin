"""Engine API: the semantic model, the day's DMA status and plan, lineage, and the grounded assistant over HTTP.

It reads a snapshot file (UDT_SNAPSHOT, default reports/snapshot.json), so it starts in a second with no simulator and
no outbound network. The hidden truth in the snapshot is never served. The operator-facing API in
services/operator-api sits in front of this one and adds roles and an audit log.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from udt.core.agent import Agent
from udt.core.ontology import Ontology
from udt.paths import REPORTS


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def create_app(snapshot: str | Path | None = None) -> FastAPI:
    path = Path(snapshot or os.environ.get("UDT_SNAPSHOT", REPORTS / "snapshot.json"))
    snap = json.loads(path.read_text())
    snap.pop("lab_truth", None)
    on = Ontology.from_json(snap["ontology"])
    agent = Agent(on, snap["status"], snap["plan"])
    app = FastAPI(title="utility-decision-twin engine", version="0.1.0")

    @app.get("/health")
    def health():
        return {"ok": True, "date": snap["meta"]["date"], "objects": len(on.objs), "validation_errors": len(on.validate())}

    @app.get("/network")
    def network():
        return snap["network"]

    @app.get("/dmas")
    def dmas():
        return snap["dmas"]

    @app.get("/dmas/{code}")
    def dma(code: str):
        for d in snap["dmas"]:
            if d["id"] == code:
                return d
        raise HTTPException(404, f"{code} is not a DMA")

    @app.get("/plan")
    def plan():
        return {"date": snap["meta"]["date"], "jobs": snap["plan"]}

    @app.get("/objects/{oid}")
    def obj(oid: str):
        o = on.get(oid)
        if o is None:
            raise HTTPException(404, f"no object {oid}")
        return {"id": o.id, "type": o.type, "attrs": o.attrs, "rel": o.rel, "lineage": {k: v.__dict__ for k, v in o.lineage.items()}}

    @app.get("/integration")
    def integration():
        return snap["integration"]

    @app.post("/ask")
    def ask(body: Ask):
        a = agent.ask(body.question)
        return {"answer": a.text, "tool": a.tool, "args": a.args, "cites": a.cites[:50], "refused": a.refused}

    @app.get("/ontology.ttl", response_class=PlainTextResponse)
    def turtle():
        return on.to_turtle()

    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host=os.environ.get("UDT_HOST", "127.0.0.1"), port=int(os.environ.get("UDT_PORT", "8700")))
