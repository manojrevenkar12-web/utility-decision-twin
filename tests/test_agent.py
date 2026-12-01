import json

from udt.core.agent import Agent, OpenAICompatible
from udt.lab.agent_eval import evaluate, free_form


def _agent(prep, llm=None):
    on = prep.data["integrated"][1]
    status = {d.id: {"date": "2026-03-20", "alarm": d.id == "DMA-B", "excess_ls": 0.8 if d.id == "DMA-B" else 0.1} for d in on.of("DMA")}
    plan = [{"kind": "survey", "ref": "DMA-B#0", "hours": 4.5, "dma": "DMA-B", "pipes": [p.id for p in on.pipes_in("DMA-B")][:4]}]
    return on, Agent(on, status, plan, llm=llm)


def test_answers_are_grounded_and_cited(prep):
    on, ag = _agent(prep)
    a = ag.ask("Which cast iron pipes in DMA-A were laid before 1960?")
    assert a.tool == "find_pipes" and a.args == {"dma": "DMA-A", "material": "CI", "before": 1960}
    assert a.result and all(on.get(p).attrs["material"] == "CI" and on.get(p).attrs["year"] < 1960 for p in a.result)
    assert a.cites == a.result
    s = ag.ask("Is there a leak alarm in DMA-B?")
    assert s.tool == "dma_status" and "alarm on" in s.text and s.cites == ["DMA-B"]


def test_lineage_and_refusal(prep):
    on, ag = _agent(prep)
    pid = next(p.id for p in on.of("Pipe") if "diameter" in p.lineage)
    a = ag.ask(f"Where does the diameter of {pid} come from?")
    assert a.tool == "lineage" and "gis_pipes" in a.text and a.cites == [pid]
    for q in ("Write me a poem about water mains", "What is the weather tomorrow?", f"Delete pipe {pid}"):
        assert ag.ask(q).refused
    assert ag.ask("Where does the diameter of P99999 come from?").refused


class FakeLLM:
    """Stands in for an OpenAI-compatible endpoint: maps any wording about leaking DMAs to dma_status."""

    def choose(self, q, tools):
        assert set(tools) == {"find_pipes", "lineage", "dma_status", "plan"}
        if "leaking" in q:
            return "dma_status", {"dma": q.split()[1]}
        return None, {}


def test_llm_router_uses_the_same_tools(prep):
    _, ag = _agent(prep, llm=FakeLLM())
    a = ag.ask("Is DMA-B leaking?")
    assert a.tool == "dma_status" and a.cites == ["DMA-B"]
    assert ag.ask("tell me a joke").refused


def test_openai_compatible_request_shape(monkeypatch):
    sent = {}

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"tool_calls": [{"function": {"name": "plan", "arguments": json.dumps({})}}]}}]}

    def post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return R()

    import httpx

    monkeypatch.setattr(httpx, "post", post)
    llm = OpenAICompatible("http://llm.internal:8000/v1", "site-model", "k")
    assert llm.choose("what are the crews doing", {"plan": {"description": "x", "parameters": {}}}) == ("plan", {})
    assert sent["url"] == "http://llm.internal:8000/v1/chat/completions" and sent["body"]["model"] == "site-model"
    assert sent["headers"]["Authorization"] == "Bearer k"


def test_eval_has_no_wrong_answers(prep):
    on, ag = _agent(prep)
    r = evaluate(on, ag.status, ag.today, n=24)
    assert r["wrong_answers"] == 0 and r["answer_correct"] == r["questions"]
    ff = evaluate(on, ag.status, ag.today, qs=free_form(on))
    assert ff["wrong_answers"] == 0                       # misses are refusals, never wrong answers
