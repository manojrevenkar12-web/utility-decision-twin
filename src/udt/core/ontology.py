"""A typed semantic model of the network: classes and relations from config/ontology.yaml, instances from integration,
validation against the schema, graph queries, and an RDF (Turtle) export for other tools.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import networkx as nx

from udt.core.integrate import Integrated, Lineage
from udt.paths import load


@dataclass
class Obj:
    id: str
    type: str
    attrs: dict
    rel: dict = field(default_factory=dict)
    lineage: dict = field(default_factory=dict)


class Ontology:
    def __init__(self):
        self.schema = load("ontology")
        self.objs: dict[str, Obj] = {}
        self.by_type: dict[str, list[str]] = defaultdict(list)
        self.graph = nx.Graph()

    def add(self, o: Obj) -> Obj:
        if o.type not in self.schema["classes"]:
            raise ValueError(f"unknown class {o.type}")
        self.objs[o.id] = o
        self.by_type[o.type].append(o.id)
        return o

    def get(self, oid: str) -> Obj | None:
        return self.objs.get(oid)

    def of(self, t: str) -> list[Obj]:
        return [self.objs[i] for i in self.by_type.get(t, [])]

    def validate(self) -> list[str]:
        errs = []
        for o in self.objs.values():
            c = self.schema["classes"][o.type]
            for a, typ in c.get("attributes", {}).items():
                if a not in o.attrs:
                    continue
                v = o.attrs[a]
                if typ in ("float", "int") and not isinstance(v, int | float):
                    errs.append(f"{o.id}.{a} is not numeric")
            for a, (lo, hi) in c.get("ranges", {}).items():
                v = o.attrs.get(a)
                if v is not None and not lo <= v <= hi:
                    errs.append(f"{o.id}.{a}={v} outside [{lo}, {hi}]")
            for rname, target in c.get("relations", {}).items():
                ref = o.rel.get(rname)
                if ref is None:
                    continue
                if ref not in self.objs and ref != "SOURCE":
                    errs.append(f"{o.id}.{rname} -> {ref} does not exist")
                elif ref in self.objs and self.objs[ref].type != target:
                    errs.append(f"{o.id}.{rname} -> {ref} is a {self.objs[ref].type}, not a {target}")
        return errs

    # ------------------------------------------------------------------ queries
    def pipes_in(self, dma: str) -> list[Obj]:
        return [o for o in self.of("Pipe") if o.rel.get("inDMA") == dma]

    def pipes_at(self, junction: str) -> list[Obj]:
        return [self.objs[p] for p in self.graph.adj[junction] if p in self.objs] if junction in self.graph else []

    def pipes_on_street(self, street: str) -> list[Obj]:
        s = street.strip().lower()
        return [o for o in self.of("Pipe") if o.attrs["street"].lower() == s]

    def junctions_where(self, street_a: str, street_b: str) -> list[str]:
        a = {p.rel["from"] for p in self.pipes_on_street(street_a)} | {p.rel["to"] for p in self.pipes_on_street(street_a)}
        b = {p.rel["from"] for p in self.pipes_on_street(street_b)} | {p.rel["to"] for p in self.pipes_on_street(street_b)}
        return sorted(a & b - {"SOURCE"})

    def explain(self, oid: str, attr: str) -> Lineage | None:
        return self.objs[oid].lineage.get(attr) if oid in self.objs else None

    def to_json(self) -> dict:
        """Objects with attributes, relations and lineage; enough to rebuild the model without the source exports."""
        return {"namespace": self.schema["namespace"], "objects": [
            {"id": o.id, "type": o.type, "attrs": o.attrs, "rel": o.rel,
             "lineage": {k: {"source": v.source, "row": v.row, "rule": v.rule, "original": v.original} for k, v in o.lineage.items()}}
            for o in self.objs.values()]}

    @classmethod
    def from_json(cls, d: dict) -> Ontology:
        on = cls()
        for r in d["objects"]:
            o = on.add(Obj(r["id"], r["type"], r["attrs"], r["rel"], {k: Lineage(**v) for k, v in r.get("lineage", {}).items()}))
            if o.type == "Junction":
                on.graph.add_node(o.id)
            elif o.type == "Pipe":
                for end in (o.rel["from"], o.rel["to"]):
                    if end != "SOURCE":
                        on.graph.add_edge(o.id, end)
        return on

    def to_turtle(self) -> str:
        from rdflib import RDF, Graph, Literal, Namespace

        ns = Namespace(self.schema["namespace"])
        g = Graph()
        g.bind("udt", ns)
        for o in self.objs.values():
            s = ns[o.id]
            g.add((s, RDF.type, ns[o.type]))
            for k, v in o.attrs.items():
                g.add((s, ns[k], Literal(v)))
            for k, v in o.rel.items():
                g.add((s, ns[k], ns[v]))
        return g.serialize(format="turtle")


def from_integrated(I: Integrated, risk: dict[str, float] | None = None) -> Ontology:
    on = Ontology()
    nodes = I.nodes
    for code, grp in nodes.groupby("dma_code"):
        props = int(grp["properties"].sum())
        on.add(Obj(code, "DMA", {"code": code, "properties": props, "metered_share": float(grp["metered_properties"].sum() / max(props, 1))}))
    for r in nodes.itertuples(index=False):
        on.add(Obj(r.node_id, "Junction", {"elevation_m": float(r.elevation_m), "properties": int(r.properties), "metered_properties": int(r.metered_properties)},
                   {"inDMA": r.dma_code}))
        on.graph.add_node(r.node_id)
    for r in I.pipes.itertuples(index=False):
        lin = {k[1]: v for k, v in I.lineage.items() if k[0] == r.id}
        rel = {"from": r.a, "to": r.b}
        if r.dma != "TRUNK":
            rel["inDMA"] = r.dma
        on.add(Obj(r.id, "Pipe", {"length_m": float(r.length_m), "diameter_m": float(r.diameter_m), "material": r.material, "year": int(r.year),
                                  "street": r.street, "risk": float((risk or {}).get(r.id, 0.0))}, rel, lin))
        for end in (r.a, r.b):
            if end != "SOURCE":
                on.graph.add_edge(r.id, end)
    for lid, node in I.logger_node.items():
        on.add(Obj(lid, "Logger", {"unit_factor": I.logger_factor.get(lid, 1.0)}, {"observes": node}))
    for tag, f in I.flow_unit_factor.items():
        on.add(Obj(tag, "FlowMeter", {"tag": tag, "unit_factor": f}, {"measures": "DMA-" + tag[3]}))
    for i, (pid, wgt, day) in enumerate(I.repairs):
        if pid in on.objs:
            on.add(Obj(f"WO-{i:05d}", "WorkOrder", {"day": day, "weight": wgt}, {"on": pid}))
    return on
