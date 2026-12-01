from udt.core.feeds import geocode


def test_corner_report_resolves_to_pipes_at_that_junction(prep):
    on = prep.data["integrated"][1]
    p = next(x for x in on.of("Pipe") if x.rel["from"] != "SOURCE")
    j = p.rel["from"]
    streets = sorted({q.attrs["street"] for q in on.pipes_at(j)})
    if len(streets) < 2:
        return
    cand = geocode(f"Water bubbling up on the corner of {streets[0]} and {streets[1]}", on)
    assert cand and set(cand) <= {q.id for jj in on.junctions_where(streets[0], streets[1]) for q in on.pipes_at(jj)}
    assert any(q.id in cand for q in on.pipes_at(j))


def test_unknown_place_gives_nothing(prep):
    assert geocode("Something odd near the park", prep.data["integrated"][1]) == []
