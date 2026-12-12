"""Context rule tests (Module 3)."""
from __future__ import annotations

from greenray.context import NOTE_ECOLABEL, NOTE_OFFSET, NOTE_QUANTIFIER, ContextRules
from greenray.ocr import normalize


def _phr(*texts):
    return [{"text": t, "norm": normalize(t), "box": [0, i * 200, 600, i * 200 + 50],
             "confidence": 0.99, "conf_class": "READABLE"} for i, t in enumerate(texts)]


def _run(engine, *texts):
    phrases = _phr(*texts)
    return ContextRules().apply(engine.match(phrases), phrases)


def test_ecolabel_downgrade(engine):
    flags = _run(engine, "Eco-friendly detergent", "EU Ecolabel", "UK-12345")
    f = [x for x in flags if x["rule_id"] == "r4a_001"][0]
    assert f["severity"] == "AMBER" and f["context_note"] == NOTE_ECOLABEL


def test_ecolabel_without_code_no_downgrade(engine):
    flags = _run(engine, "Eco-friendly detergent", "EU Ecolabel")
    assert [x["severity"] for x in flags if x["rule_id"] == "r4a_001"] == ["RED"]


def test_specific_quantifier_downgrade(engine):
    flags = _run(engine, "Eco-friendly: 80% recycled PET")
    f = [x for x in flags if x["rule_id"] == "r4a_001"][0]
    assert f["severity"] == "AMBER" and f["context_note"] == NOTE_QUANTIFIER


def test_quantifier_far_away_no_downgrade(engine):
    flags = _run(engine, "Eco-friendly", "Made in Malaysia since 1987 by a family business",
                 "Bottle cap 80% recycled PET")
    assert [x["severity"] for x in flags if x["rule_id"] == "r4a_001"] == ["RED"]


def test_offset_upgrade(engine):
    flags = _run(engine, "Carbon neutral", "We offset all emissions")
    f = [x for x in flags if x["rule_id"] == "r4c_001"][0]
    assert f["severity"] == "RED" and f["context_note"] == NOTE_OFFSET


def test_offset_upgrade_malay_claim(engine):
    flags = _run(engine, "Neutral karbon", "Emissions compensation programme")
    assert [x["severity"] for x in flags if x["rule_id"] == "r4c_006"] == ["RED"]


def test_no_context_no_downgrade(engine):
    flags = _run(engine, "Eco-friendly")
    assert [(x["rule_id"], x["severity"], x["context_note"]) for x in flags] == [("r4a_001", "RED", "")]


def test_carbon_neutral_alone_stays_amber(engine):
    flags = _run(engine, "Carbon neutral")
    assert [x["severity"] for x in flags] == ["AMBER"]


def test_unrelated_compensation_does_not_upgrade(engine):
    flags = _run(engine, "Carbon neutral", "Payment compensation policy")
    assert [x["severity"] for x in flags if x["rule_id"] == "r4c_001"] == ["AMBER"]


def test_negated_offset_does_not_upgrade(engine):
    for line in ("Not offset", "We do not offset emissions", "Without offsetting", "Tanpa offset"):
        flags = _run(engine, "Carbon neutral", line)
        assert [x["severity"] for x in flags if x["rule_id"] == "r4c_001"] == ["AMBER"], line


def test_offset_printing_does_not_upgrade(engine):
    flags = _run(engine, "Carbon neutral", "Offset printed in Malaysia")
    assert [x["severity"] for x in flags if x["rule_id"] == "r4c_001"] == ["AMBER"]


def test_offset_on_claim_line_or_linked_next_line_upgrades(engine):
    for lines in (("Carbon neutral through offsetting",), ("Carbon neutral", "through offsetting"),
                  ("Carbon neutral", "CO2 compensation via certified projects")):
        flags = _run(engine, *lines)
        assert [x["severity"] for x in flags if x["rule_id"] == "r4c_001"] == ["RED"], lines
