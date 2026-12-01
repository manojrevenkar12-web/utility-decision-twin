import pytest
from rdflib import Graph

from udt.core.ontology import Obj, Ontology


def test_model_validates(prep):
    on = prep.data["integrated"][1]
    assert on.validate() == []
    assert {"DMA", "Junction", "Pipe", "Logger", "FlowMeter", "WorkOrder"} <= set(on.by_type)


def test_validation_catches_bad_relation_and_range():
    on = Ontology()
    on.add(Obj("J1", "Junction", {"elevation_m": 10.0, "properties": 5, "metered_properties": 1}, {"inDMA": "DMA-Z"}))
    on.add(Obj("P1", "Pipe", {"length_m": 100.0, "diameter_m": 9.0, "material": "CI", "year": 1950, "street": "X", "risk": 0.0},
               {"from": "J1", "to": "J1"}))
    errs = on.validate()
    assert any("DMA-Z" in e for e in errs) and any("diameter_m" in e for e in errs)
    with pytest.raises(ValueError):
        on.add(Obj("Q", "Spaceship", {}))


def test_json_round_trip_and_turtle(prep):
    on = prep.data["integrated"][1]
    back = Ontology.from_json(on.to_json())
    assert back.to_json() == on.to_json()
    assert set(back.graph.edges) == set(on.graph.edges)
    g = Graph().parse(data=on.to_turtle(), format="turtle")
    assert len(g) > 5 * len(on.objs)
