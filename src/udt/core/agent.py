"""Operator assistant: questions in plain language, answers from the ontology and today's decisions, every claim cited.

The agent never answers from its own knowledge. A question is mapped to one of a few tools over the model; the tool's
result is the answer, and the object IDs it touched (and, for a field, the lineage of the value) are the citations.
Routing is deterministic by default, so it runs air-gapped. With UDT_LLM_BASE_URL set (an OpenAI-compatible endpoint,
for example a model served inside the customer's network) the model chooses the tool and fills its arguments; the
tools, the answer and the citations stay the same.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from udt.core.ontology import Ontology

TOOLS = {
    "find_pipes": {"description": "Pipes matching filters", "parameters": {"dma": "DMA code, e.g. DMA-C", "material": "CI, AC, DI or PE",
                                                                            "before": "installed before this year", "min_repairs": "at least this many repairs",
                                                                            "street": "street name"}},
    "lineage": {"description": "Where a stored value came from", "parameters": {"object": "object id", "attribute": "attribute name"}},
    "dma_status": {"description": "Latest leakage estimate and alarm for a DMA", "parameters": {"dma": "DMA code"}},
    "plan": {"description": "Today's crew plan", "parameters": {}},
}
MATERIAL_WORDS = {"cast iron": "CI", "ci": "CI", "asbestos": "AC", "asbestos cement": "AC", "ac": "AC", "ductile": "DI", "ductile iron": "DI", "di": "DI",
                  "polyethylene": "PE", "pe": "PE", "plastic": "PE"}


@dataclass
class Answer:
    text: str
    tool: str | None
    args: dict = field(default_factory=dict)
    result: object = None
    cites: list[str] = field(default_factory=list)
    refused: bool = False


class Agent:
    def __init__(self, on: Ontology, status: dict | None = None, plan: list[dict] | None = None, llm=None):
        self.on, self.status, self.today = on, status or {}, plan or []
        self.llm = llm if llm is not None else (OpenAICompatible.from_env() if os.environ.get("UDT_LLM_BASE_URL") else None)
        self.streets = sorted({p.attrs["street"] for p in on.of("Pipe")}, key=len, reverse=True)
        self.repairs: dict[str, float] = {}
        for wo in on.of("WorkOrder"):
            self.repairs[wo.rel["on"]] = self.repairs.get(wo.rel["on"], 0.0) + wo.attrs["weight"]

    # ------------------------------------------------------------------ tools
    def find_pipes(self, dma=None, material=None, before=None, min_repairs=None, street=None) -> Answer:
        before = int(before) if before not in (None, "") else None              # an LLM router may send strings
        min_repairs = float(min_repairs) if min_repairs not in (None, "") else None
        out = []
        for p in self.on.of("Pipe"):
            a = p.attrs
            if dma and p.rel.get("inDMA") != dma:
                continue
            if material and a["material"] != material:
                continue
            if before and a["year"] >= int(before):
                continue
            if street and a["street"].lower() != street.lower():
                continue
            if min_repairs and self.repairs.get(p.id, 0.0) < float(min_repairs):
                continue
            out.append(p.id)
        args = {k: v for k, v in dict(dma=dma, material=material, before=before, min_repairs=min_repairs, street=street).items() if v is not None}
        km = sum(self.on.get(x).attrs["length_m"] for x in out) / 1000
        names = {"CI": "cast iron", "AC": "asbestos cement", "DI": "ductile iron", "PE": "polyethylene"}
        where = [f"in {dma}" if dma else "", names.get(material, material or ""), f"laid before {before}" if before else "",
                 f"with at least {min_repairs:g} repairs" if min_repairs else "", f"on {street}" if street else ""]
        desc = ", ".join(w for w in where if w) or "in the network"
        text = f"{len(out)} pipes ({km:.1f} km) {desc}." + (f" First: {', '.join(out[:5])}." if out else "")
        return Answer(text, "find_pipes", args, out, out)

    def lineage(self, object: str, attribute: str) -> Answer:  # noqa: A002
        o = self.on.get(object)
        if o is None or attribute not in o.attrs:
            return Answer(f"There is no {attribute} on {object} in the model.", "lineage", {"object": object, "attribute": attribute}, None, [], True)
        lin = o.lineage.get(attribute) or o.lineage.get(attribute.removesuffix("_m"))
        v = o.attrs[attribute]
        if lin is None:
            text = f"{object}.{attribute} = {v}, as exported in the GIS."
        else:
            text = f"{object}.{attribute} = {v}: {lin.rule} (source {lin.source}, row {lin.row}, original value {lin.original!r})."
        return Answer(text, "lineage", {"object": object, "attribute": attribute}, v, [object])

    def dma_status(self, dma: str) -> Answer:
        if dma not in self.on.objs:
            return Answer(f"{dma} is not a DMA in the model.", "dma_status", {"dma": dma}, None, [], True)
        s = self.status.get(dma)
        if not s:
            return Answer(f"No leakage estimate for {dma} yet.", "dma_status", {"dma": dma}, None, [dma])
        text = (f"{dma}: night flow is {s['excess_ls']:.2f} l/s above metered use and background (latest complete meter day {s['date']}); "
                f"alarm {'on' if s['alarm'] else 'off'}.")
        return Answer(text, "dma_status", {"dma": dma}, s, [dma])

    def plan(self) -> Answer:
        if not self.today:
            return Answer("No crew work is planned today.", "plan", {}, [], [])
        lines = [f"{j['kind']} {j['ref']} ({j['hours']:.1f} h)" for j in self.today]
        cites = sorted({p for j in self.today for p in j.get("pipes", [])[:3]})
        return Answer("Today: " + "; ".join(lines) + ".", "plan", {}, self.today, cites)

    # ------------------------------------------------------------------ routing
    def route(self, q: str) -> tuple[str | None, dict]:
        s = q.lower()
        m = re.search(r"where does the (\w+) of (p\d{5}|old-\d+) come from", s) or re.search(r"why is (p\d{5}).*?(diameter|material)", s)
        if m:
            obj, attr = (m[2], m[1]) if m.re.pattern.startswith("where") else (m[1], m[2])
            attr = {"diameter": "diameter_m", "length": "length_m", "year": "year"}.get(attr, attr)
            return "lineage", {"object": obj.upper(), "attribute": attr}
        m = re.search(r"(dma-[a-z])", s)
        if re.search(r"\b(leak|status|alarm|excess)\b", s) and m and not re.search(r"\bpipes?\b", s):
            return "dma_status", {"dma": m[1].upper()}
        if re.search(r"\b(plan|today|crews?|schedule)\b", s) and not re.search(r"\bpipes?\b", s):
            return "plan", {}
        asks = re.match(r"\s*(which|what|list|show|find|how many|are there|give me)\b", s)
        if asks and re.search(r"\bpipes?\b|\bmains?\b", s):
            args: dict = {}
            if m:
                args["dma"] = m[1].upper()
            for w in sorted(MATERIAL_WORDS, key=len, reverse=True):
                if re.search(rf"\b{re.escape(w)}\b", s):
                    args["material"] = MATERIAL_WORDS[w]
                    break
            if y := re.search(r"(?:before|older than|pre-?)\s*(\d{4})", s):
                args["before"] = int(y[1])
            if r := re.search(r"(?:at least|more than)\s*(\d+)\s*repairs?", s):
                args["min_repairs"] = int(r[1]) + (1 if "more than" in r[0] else 0)
            if st := next((x for x in self.streets if re.search(rf"\bon {re.escape(x.lower())}\b", s)), None):
                args["street"] = st
            return "find_pipes", args
        return None, {}

    def ask(self, q: str) -> Answer:
        tool, args = self.llm.choose(q, TOOLS) if self.llm else self.route(q)
        if tool is None or tool not in TOOLS:
            return Answer("I can answer about the network model, where a value came from, DMA leakage alarms and today's plan.", None, refused=True)
        return getattr(self, tool)(**args)


class OpenAICompatible:
    """Tool choice by a model behind an OpenAI-compatible /chat/completions endpoint (e.g. one hosted on-premises)."""

    def __init__(self, base_url: str, model: str, api_key: str = ""):
        self.base_url, self.model, self.api_key = base_url.rstrip("/"), model, api_key

    @classmethod
    def from_env(cls) -> OpenAICompatible:
        return cls(os.environ["UDT_LLM_BASE_URL"], os.environ.get("UDT_LLM_MODEL", "local"), os.environ.get("UDT_LLM_API_KEY", ""))

    def choose(self, q: str, tools: dict) -> tuple[str | None, dict]:
        import httpx

        spec = [{"type": "function", "function": {"name": n, "description": t["description"],
                                                  "parameters": {"type": "object", "properties": {k: {"type": "string", "description": d}
                                                                                                  for k, d in t["parameters"].items()}}}} for n, t in tools.items()]
        r = httpx.post(f"{self.base_url}/chat/completions", timeout=30, headers={"Authorization": f"Bearer {self.api_key}"} if self.api_key else {},
                       json={"model": self.model, "messages": [{"role": "system", "content": "Pick exactly one tool for the operator's question."},
                                                                {"role": "user", "content": q}], "tools": spec, "tool_choice": "auto"})
        r.raise_for_status()
        calls = r.json()["choices"][0]["message"].get("tool_calls") or []
        if not calls:
            return None, {}
        fn = calls[0]["function"]
        return fn["name"], json.loads(fn.get("arguments") or "{}")
