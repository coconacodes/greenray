"""Rulebook and rule engine tests (Module 3)."""
from __future__ import annotations

import json

import pytest
import yaml

from greenray import config
from greenray.ocr import normalize
from greenray.rule_engine import RuleEngine
from tests.conftest import load


def _flags(pipeline, name):
    return pipeline.scan(load(name)).flags


def _phr(*texts):
    """Phrases as PhraseBuilder would return them, stacked far apart."""
    return [{"text": t, "norm": normalize(t), "box": [0, i * 200, 600, i * 200 + 50],
             "confidence": 0.99, "conf_class": "READABLE"} for i, t in enumerate(texts)]


def _find(flags, text):
    return [f for f in flags if text in f["matched"].replace(" ", "") or text in f["phrase"].lower()]


def test_rules_load(engine):
    assert len(engine.rules) == config.EXPECTED_RULE_COUNT == 31
    assert engine.skipped == []


def test_rule_coverage_by_point(engine):
    by_group = {}
    for r in engine.rules:
        by_group[r.group] = by_group.get(r.group, 0) + 1
    assert by_group == {"4a_generic": 16, "4a_specify": 3, "4c_offset": 7, "2a_label": 2,
                        "4b_whole": 1, "10a_legal": 2}


def test_every_rule_carries_its_quote(engine):
    quotes = json.loads(config.QUOTES_PATH.read_text(encoding="utf-8"))["quotes"]
    for r in engine.rules:
        assert r.quote == quotes[r.annex_point]["quote"]
        assert r.quote_url.startswith("https://eur-lex.europa.eu/")


def test_rule_4a_eco_friendly(pipeline):
    hits = [f for f in _flags(pipeline, "mock_01_water.png") if f["rule_id"] == "r4a_001"]
    assert len(hits) == 1 and hits[0]["severity"] == "RED" and hits[0]["annex_point"] == "4a"


def test_rule_4c_carbon_neutral(pipeline):
    hits = [f for f in _flags(pipeline, "mock_02_snack.png") if f["rule_id"] == "r4c_001"]
    assert len(hits) == 1 and hits[0]["severity"] == "AMBER"


def test_rule_4c_with_offsets(pipeline):
    result = pipeline.scan(load("mock_04_coffee.png"))
    assert any("offset" in p["norm"] for p in result.phrases)
    cn = [f for f in result.flags if f["rule_id"] == "r4c_001"]
    assert len(cn) == 1 and cn[0]["severity"] == "RED"
    assert any(f["rule_id"] == "r4c_007" and f["severity"] == "RED" for f in result.flags)


def test_rule_2a_label(pipeline):
    hits = [f for f in _flags(pipeline, "mock_03_soap.png") if f["annex_point"] == "2a"]
    assert len(hits) == 1
    assert hits[0]["rule_id"] == "r2a_001" and hits[0]["severity"] == "RED"


def test_rule_10a_cfc_free(pipeline):
    hits = [f for f in _flags(pipeline, "mock_03_soap.png") if f["rule_id"] == "r10a_001"]
    assert len(hits) == 1 and hits[0]["severity"] == "AMBER"


def test_rule_4b_100_percent(pipeline):
    hits = [f for f in _flags(pipeline, "mock_03_soap.png") if f["rule_id"] == "r4b_001"]
    assert len(hits) == 1 and hits[0]["severity"] == "AMBER"
    assert hits[0]["matched"].replace(" ", "") == "100%sustainable"


def test_rule_malay(pipeline):
    flags = _flags(pipeline, "mock_05_shirt.png")
    ids = {f["rule_id"] for f in flags}
    assert {"r4a_013", "r4a_014", "r4c_006"} <= ids   # mesra alam, lestari, neutral karbon
    assert any(f["rule_id"] == "r4c_001" for f in flags)  # carbon neutral, glued by OCR


def test_rule_green_tea_not_flagged(pipeline):
    result = pipeline.scan(load("clean_01_greentea.png"))
    assert any("green tea" in p["norm"] for p in result.phrases)
    assert result.flags == []
    assert result.state == "NOTHING_FLAGGED"


@pytest.mark.parametrize("name", ["clean_02_rice.png", "clean_03_milk.png", "clean_04_bread.png",
                                  "clean_05_salt.png"])
def test_clean_packs_not_flagged(pipeline, name):
    result = pipeline.scan(load(name))
    assert result.flags == [] and result.state == "NOTHING_FLAGGED"


def test_rule_bare_eco_amber(engine):
    flags = engine.match(_phr("ECO range"))
    assert len(flags) == 1 and flags[0]["rule_id"] == "r4a_012" and flags[0]["severity"] == "AMBER"
    # inside "eco-friendly" the more specific RED rule wins; "economy" never matches
    assert [f["rule_id"] for f in engine.match(_phr("Eco-friendly"))] == ["r4a_001"]
    assert engine.match(_phr("Economy pack")) == []


def test_unverified_rule_rejected(tmp_path):
    rules = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    rules["rules"] = [dict(rules["rules"][0], verification_status="VERIFY ON DAY 1"),
                      rules["rules"][1]]
    p = tmp_path / "rules.yaml"
    p.write_text(yaml.safe_dump(rules), encoding="utf-8")
    eng = RuleEngine(rules_path=p)
    assert [r.id for r in eng.rules] == ["r4a_002"]
    assert eng.skipped[0][0] == "r4a_001" and "VERIFY ON DAY 1" in eng.skipped[0][1]


def test_rule_with_mismatched_quote_rejected(tmp_path):
    q = json.loads(config.QUOTES_PATH.read_text(encoding="utf-8"))
    q["quotes"]["4c"]["status"] = "MISMATCH"
    qp = tmp_path / "quotes.json"
    qp.write_text(json.dumps(q), encoding="utf-8")
    eng = RuleEngine(quotes_path=qp)
    assert not any(r.annex_point == "4c" for r in eng.rules)
    assert len(eng.skipped) == 7


@pytest.mark.parametrize("text", [
    "Jasmine green tea", "Teh hijau", "Kek hijau pandan", "Unsustainable fishing harms reefs",
    "Non-biodegradable film", "Net zero by 2040", "Dermatologist approved", "EU Ecolabel certified",
    "Ecology lesson", "Free delivery", "Green apple flavour",
    # brutal-test regressions: names, addresses, near-words, seal look-alikes, negations
    "Made by Lestari Sdn Bhd", "Taman Lestari Putra, Selangor", "No. 5, Jalan Lestari 3, 47100 Puchong",
    "Dewi Lestari", "Novel oleh Sri Lestari", "SitiLestari",
    "Dermatologist recommended and approved", "Greenhouse grown, USDA certified", "Decor approved",
    "Second-hand, quality certified", "Unstainable fabric", "Stainable wood filler",
    "Isn't carbon neutral", "Isn’t carbon neutral", "Evergreen products", "Go greenhouse",
    "Unsustainablefishing", "Antisustainable", "Isnotsustainablecotton", "Lestarikan alam",
    "Kelestarian", "Net zero 2050", "Net zero target", "EcoLeaf",
    "MadebyLestariSdnBhd", "TamanLestariPutra,Selangor", "No. 5, JalanLestari 3, 47100Puchong",
])
def test_not_flagged(engine, text):
    assert engine.match(_phr(text)) == [], text


@pytest.mark.parametrize("text,rule", [
    ("Eco-frlendly packaging", "r4a_001"),          # OCR typo, fuzzy
    ("Carbonneutral", "r4c_001"),                    # OCR dropped the space
    ("Our planet-friendly pouch", "r4a_006"),
    ("PRODUK HIJAU", "r4a_015"),
    ("Baik untuk alam sekitar", "r4a_016"),
    ("Climate Positive", "r4c_003"),
    ("Net zero product", "r4c_005"),
    ("Bio-based plastic", "r4a_019"),
    ("Lead-free glaze", "r10a_002"),
    ("Ocean Kind Certified", "r2a_002"),
    # OCR glued the claim to the next or previous word
    ("100%sustainablecotton", "r4b_001"),
    ("100%sustainablecotton", "r4a_003"),
    ("ECO-FRIENDLYFORMULA", "r4a_001"),
    ("Madewithsustainablefarming", "r4a_003"),
    ("Carbonneutralcompany", "r4c_001"),
    ("Leadfreepaint", "r10a_002"),
    ("worstco2neutralharsh", "r4c_001"),
    # claims added after the brutal test
    ("Ozone friendly", "r4a_006"), ("Nature friendly", "r4a_006"), ("Ocean friendly", "r4a_006"),
    ("Eco-conscious brand", "r4a_001"), ("Ecologically sound", "r4a_001"),
    ("Mesra bumi", "r4a_013"), ("Net zero", "r4c_005"), ("Zero emissions", "r4c_005"),
    ("Net zero product by 2030", "r4c_005"), ("Carbon free", "r4c_001"), ("CO₂-free", "r4c_001"),
    ("Bebas CFC", "r10a_001"), ("Tanpa plumbum", "r10a_002"),
    ("PRODUK LESTARI", "r4a_014"), ("Pembungkusan lestari", "r4a_014"),
    ("Perjalanan lestari", "r4a_014"), ("Lestari 500 kg", "r4a_014"),
])
def test_flagged(engine, text, rule):
    assert rule in {f["rule_id"] for f in engine.match(_phr(text))}, text


def test_claim_split_over_two_lines(engine):
    phrases = [{"text": "Carbon", "norm": "carbon", "box": [100, 100, 300, 150], "confidence": 0.99},
               {"text": "neutral", "norm": "neutral", "box": [100, 160, 320, 210], "confidence": 0.98}]
    flags = engine.match(phrases)
    assert [f["rule_id"] for f in flags] == ["r4c_001"]
    assert flags[0]["box"] == [100, 100, 320, 210]


def test_glued_claim_is_red_not_bare_eco_amber(engine):
    """"ECO-FRIENDLYFORMULA" (OCR dropped the space) was only AMBER 'eco' before."""
    assert [(f["rule_id"], f["severity"]) for f in engine.match(_phr("ECO-FRIENDLYFORMULA"))] == \
        [("r4a_001", "RED")]


def test_bare_eco_dropped_inside_seal(engine):
    assert [f["rule_id"] for f in engine.match(_phr("Eco certified"))] == ["r2a_002"]


def test_claim_hyphen_split_over_two_lines_flagged_once(engine):
    phrases = [{"text": "Eco-", "norm": "eco", "box": [100, 100, 200, 150], "confidence": 0.99},
               {"text": "friendly", "norm": "friendly", "box": [100, 160, 320, 210], "confidence": 0.98}]
    assert [f["rule_id"] for f in engine.match(phrases)] == ["r4a_001"]


def test_fuzzy_allows_one_changed_letter_only(engine):
    assert {f["rule_id"] for f in engine.match(_phr("Sustainabie"))} == {"r4a_003"}
    assert engine.match(_phr("Unstainable")) == []        # two letters changed: another word
    assert engine.match(_phr("stainable")) == []          # two letters missing


def test_long_unbroken_text_is_fast(engine):
    """The 2a seal regex used to take minutes on a long run of letters."""
    import time
    t0 = time.perf_counter()
    engine.match_text("eco" + "a" * 5000)
    engine.match_text("green " * 1000)
    assert time.perf_counter() - t0 < 1.0


def test_patterns_are_normalised():
    data = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    for r in data["rules"]:
        if r["pattern_type"] == "exact":
            for p in r["pattern"]:
                assert p == normalize(p), (r["id"], p)


def test_no_bare_green_or_hijau_rule():
    data = yaml.safe_load(config.RULES_PATH.read_text(encoding="utf-8"))
    pats = {p for r in data["rules"] for p in r["pattern"]}
    assert "green" not in pats and "hijau" not in pats


def test_rules_md_in_sync():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import make_rules_md
    assert (config.DOCS_DIR / "RULES.md").read_text(encoding="utf-8") == make_rules_md.render(), \
        "docs/RULES.md is stale: run python tools/make_rules_md.py"


def test_verify_quotes_checker(tmp_path):
    """The EUR-Lex checker accepts excerpts and catches a changed word."""
    from greenray.verify_quotes import check_quote, html_to_text
    page = tmp_path / "d.html"
    page.write_text("<html><body><p>4c. Claiming, based on the offsetting of greenhouse gas "
                    "emissions, that a product has a neutral, reduced or positive impact on the "
                    "environment in terms of greenhouse gas emissions.</p></body></html>")
    text = html_to_text(page)
    q = json.loads(config.QUOTES_PATH.read_text(encoding="utf-8"))["quotes"]["4c"]["quote"]
    assert check_quote(q, text)[0]
    assert not check_quote(q.replace("offsetting", "offset"), text)[0]
