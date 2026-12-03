"""Unit and integration tests. Run with:  python -m pytest -v"""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from core.case import Case
from core.explanation_builder import ExplanationBuilder
from core.image_processor import ImageProcessor
from core.inference_engine import InferenceEngine
from core.knowledge_base import KnowledgeBase
from core.questions import follow_ups_for
from core.rule import Rule
from tools import fetch_scin

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "sample_images"
CASES = json.loads((ROOT / "tests" / "test_cases.json").read_text())["cases"]


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase().load()


@pytest.fixture(scope="module")
def engine(kb):
    return InferenceEngine(kb)


def make_case(**facts):
    case = Case()
    for name, value in facts.items():
        case.set_fact(name, value)
    return case


# ---------- Case (fact base) ----------
def test_case_normalizes_list_answers():
    case = make_case(colors=["Brown", "brown", " Black "])
    assert case.get_fact("colors") == ["black", "brown"]


def test_case_rejects_bad_yes_no_answer():
    with pytest.raises(ValueError):
        make_case(changed_recently="maybe")


def test_case_validate_answers_lists_missing_required():
    problems = make_case(lesion_types=["mole"]).validate_answers()
    assert "Please answer: duration" in problems and "Please answer: locations" in problems


def test_demographics_never_reach_the_engine():
    facts = make_case(lesion_types=["mole"], skin_type="Type V-VI (brown / dark brown)").get_facts()
    assert "skin_type" not in facts


# ---------- Rule ----------
def test_rule_matches_and_explains(kb):
    r5 = next(r for r in kb.rules if r.id == "R5")
    assert r5.matches({"changed_recently": "yes"})
    assert "changed_recently = yes" in r5.explain()
    assert not r5.matches({"changed_recently": "unsure"})


def test_rule_apply_keeps_highest_cf():
    """Execution flow: each condition is scored by its highest matched CF, in any order."""
    scores = {}
    for cf in (0.8, 0.9, 0.4):
        Rule(f"R{cf}", "r", [], "x", cf).apply(scores)
    assert scores["x"] == 0.9


def test_rule_rejects_invalid_cf():
    with pytest.raises(ValueError):
        Rule.from_dict({"id": "X", "name": "x", "conditions": [], "conclusion": "acne", "cf": 1.5})


# ---------- KnowledgeBase ----------
def test_knowledge_base_loads_12_rules_with_known_conditions(kb):
    assert len(kb.rules) == 12
    assert all(r.conclusion in kb.conditions for r in kb.rules)


# ---------- InferenceEngine ----------
def test_urgent_rule_overrides_everything(engine):
    result = engine.evaluate(make_case(lesion_types=["mole"], colors=["brown", "black"], changed_recently="yes",
                                       surface=["bleeding"], locations=["back"], duration="1 to 4 weeks"))
    assert result.status == "urgent" and result.top[0] == "urgent"


def test_no_rule_fired_gives_insufficient_info(engine):
    result = engine.evaluate(make_case(lesion_types=["flat_spot"], locations=["legs"], duration="1 to 4 weeks"))
    assert result.status == "insufficient_info" and result.ranked == []


def test_ranking_is_highest_cf_first(engine):
    result = engine.evaluate(make_case(lesion_types=["round_patch"], texture=["scaly"], symptoms=["itching"],
                                       locations=["arms"], duration="1 to 4 weeks",
                                       ring_raised_scaly_edge="yes", ring_clearer_center="yes"))
    cfs = [cf for _, cf in result.ranked]
    assert cfs == sorted(cfs, reverse=True) and result.top[0] == "ringworm"


def test_low_confidence_flag(engine):
    result = engine.evaluate(make_case(lesion_types=["rash"], symptoms=["itching"], locations=["legs"],
                                       duration="1 to 4 weeks"))
    assert result.top == ("inflamed_skin", 0.4) and result.low_confidence


@pytest.mark.parametrize("tc", CASES, ids=lambda c: c["id"])
def test_expert_cases(engine, tc):
    if tc["expected_status"] == "missing_answers":
        assert make_case(**tc["facts"]).validate_answers()       # blocked before inference
        return
    result = engine.evaluate(make_case(**tc["facts"]))
    assert result.status == tc["expected_status"]
    assert (result.top[0] if result.top else None) == tc["expected_top"]
    if "expected_low_confidence" in tc:
        assert result.low_confidence == tc["expected_low_confidence"]
    if "rule" in tc:
        assert tc["rule"] in [r.id for r in result.fired_rules]
    if "expected_tied" in tc:
        assert sorted(c for c, _ in result.tied_top) == sorted(tc["expected_tied"])
    else:
        assert not result.is_tie


def test_tie_for_highest_cf_reports_every_tied_condition(kb, engine):
    # Itchy red rash on the face after a new face cream: R2 and R10 both fire at 0.75.
    result = engine.evaluate(make_case(**{'lesion_types': ['rash'], 'symptoms': ['itching'], 'surface': ['redness'], 'locations': ['face'], 'duration': 'Less than 1 week', 'new_contact_item': 'yes', 'rash_follows_contact_area': 'yes'}))
    assert result.is_tie and result.tied_top == [("contact_dermatitis", 0.75), ("rosacea_vascular", 0.75)]
    exp = ExplanationBuilder(kb).build_explanation(result)
    assert exp["headline"].startswith("Tied for most likely: Contact dermatitis and Rosacea")
    assert [c["name"] for c in exp["conditions"]] == ["Contact dermatitis", "Rosacea / vascular pattern"]
    assert exp["care"]["label"] == "Schedule a doctor visit"      # most serious care level of the tied pair
    assert set(ExplanationBuilder(kb).select_media(result)) >= {"contact_dermatitis", "rosacea_vascular"}


def test_no_tie_shows_single_condition(kb, engine):
    result = engine.evaluate(make_case(lesion_types=["mole"], colors=["brown", "black", "blue"],
                                       changed_recently="yes", locations=["back"], duration="More than 6 months"))
    assert result.ranked == [("potential_malignancy", 0.9)] and not result.is_tie   # max(0.80, 0.90)
    assert len(ExplanationBuilder(kb).build_explanation(result)["conditions"]) == 1


@pytest.mark.xfail(reason="Known limitation: R9 treats any blistering as urgent, including poison ivy")
def test_poison_ivy_blisters(engine):
    # Blistering rash after touching a plant: should be contact dermatitis, but R9 makes it urgent.
    assert engine.evaluate(make_case(**{'lesion_types': ['rash'], 'symptoms': ['itching'], 'surface': ['blistering'], 'locations': ['legs'], 'duration': 'Less than 1 week', 'new_contact_item': 'yes', 'rash_follows_contact_area': 'yes'})).top[0] == "contact_dermatitis"


# ---------- ExplanationBuilder ----------
def test_explanation_lists_fired_rules_and_media(kb, engine):
    result = engine.evaluate(make_case(lesion_types=["mole"], colors=["brown", "black", "blue"],
                                       changed_recently="yes", locations=["back"], duration="More than 6 months"))
    explainer = ExplanationBuilder(kb)
    exp = explainer.build_explanation(result)
    assert exp["headline"].startswith("Most likely: Warning signs of skin cancer")
    assert any(line.startswith("R3") for line in exp["reasons"]) and any(l.startswith("R5") for l in exp["reasons"])
    assert explainer.summarize_matches(result)[0]["rules"] == ["R3", "R5"]
    assert "potential_malignancy" in explainer.select_media(result)
    html = explainer.render_html(result, b"\x89PNG fake bytes")
    assert "data:image/png;base64" in html and "not a medical diagnosis" in html


def test_every_ranked_condition_has_a_short_description(kb, engine):
    # Scaly, itchy ring: ringworm first, with two runner-up conditions.
    result = engine.evaluate(make_case(lesion_types=["round_patch"], texture=["raised", "scaly"],
                                       colors=["red", "white"], symptoms=["itching"], locations=["arms"],
                                       duration="1 to 4 weeks", ring_raised_scaly_edge="yes",
                                       ring_clearer_center="yes"))
    explainer = ExplanationBuilder(kb)
    rows = explainer.summarize_matches(result)
    assert len(rows) == 3 and all(r["description"] == kb.get_condition(r["id"])["description"] for r in rows)
    html = explainer.render_html(result)
    assert all(r["description"] in html for r in rows)


def test_growing_or_darkening_spot_fires_r5(engine):
    from core.questions import MULTI_QUESTIONS
    assert {"growth", "darkening"} <= set(MULTI_QUESTIONS["symptoms"][1])
    result = engine.evaluate(make_case(lesion_types=["flat_spot"], symptoms=["darkening"],
                                       locations=["legs"], duration="1 to 6 months"))
    assert result.top == ("potential_malignancy", 0.9) and [r.id for r in result.fired_rules] == ["R5"]
    assert "lesion_types: flat_spot and symptoms: darkening" in result.explanation_lines()[0]


def test_growing_rash_or_ring_does_not_fire_r5(engine):
    result = engine.evaluate(make_case(lesion_types=["round_patch"], symptoms=["growth"], locations=["arms"],
                                       duration="1 to 4 weeks", ring_raised_scaly_edge="yes", ring_clearer_center="yes"))
    assert result.top == ("ringworm", 0.8) and "R5" not in [r.id for r in result.fired_rules]


def test_any_of_and_all_of_condition_groups():
    rule = Rule("X", "x", [{"any_of": [{"fact": "a", "op": "equals", "value": "yes"},
                                       {"all_of": [{"fact": "b", "op": "includes_any", "value": ["1"]},
                                                   {"fact": "c", "op": "includes_any", "value": ["2"]}]}]}], "acne", 0.5)
    assert rule.matches({"a": "yes"})
    assert rule.matches({"b": ["1"], "c": ["2"]})
    assert not rule.matches({"b": ["1"]}) and not rule.matches({"a": "unsure", "c": ["2"]})


def test_explanation_for_unsure_answers(kb, engine):
    result = engine.evaluate(make_case(lesion_types=["round_patch"], symptoms=["itching"], locations=["legs"],
                                       duration="1 to 4 weeks", ring_raised_scaly_edge="unsure",
                                       ring_clearer_center="unsure"))
    notes = ExplanationBuilder(kb).build_explanation(result)["notes"]
    assert any("unsure" in n for n in notes) and any("below 50%" in n for n in notes)


# ---------- ImageProcessor ----------
# Photo tests use a real SCIN photo downloaded by tools/fetch_scin.py. Blurry, dark, tiny, and large
# versions are made in memory from that photo; nothing is saved.
def scin_photo_bytes():
    photos = sorted(SAMPLES.glob("scin_sample_*"))
    if not photos:
        pytest.skip("No SCIN sample photo yet: run python tools/fetch_scin.py")
    return photos[0].read_bytes()


def variant(kind):
    image = cv2.imdecode(np.frombuffer(scin_photo_bytes(), np.uint8), cv2.IMREAD_COLOR)
    image = ImageProcessor(max_side=512).resize_image(image)
    if kind == "blurry":
        image = cv2.GaussianBlur(image, (41, 41), 0)
    elif kind == "dark":
        image = (image * 0.12).astype(np.uint8)
    elif kind == "tiny":
        image = cv2.resize(image, (120, 120))
    elif kind == "large":
        scale = 2400 / max(image.shape[:2])
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
    return cv2.imencode(".png", image)[1].tobytes()


def test_real_photo_is_accepted_and_resized():
    result = ImageProcessor(max_side=512).process("scin.png", variant("large"))
    assert "image" in result and max(result["image"].shape[:2]) == 512 and max(result["width"], result["height"]) == 2400


@pytest.mark.parametrize("kind,issue", [("blurry", "blurry"), ("dark", "too dark"), ("tiny", "too small")])
def test_bad_photos_are_rejected(kind, issue):
    result = ImageProcessor().process(f"{kind}.png", variant(kind))
    assert result["ok"] is False and any(issue in i for i in result["issues"])


def test_blur_lowers_sharpness():
    p = ImageProcessor()
    assert p.process("b.png", variant("blurry"))["sharpness"] < p.process("o.png", variant("original"))["sharpness"]


@pytest.mark.parametrize("name,data,issue", [
    ("corrupted.jpg", b"this is not really an image file", "could not be opened"),
    ("notes.txt", b"wrong file type", "only PNG or JPEG"),
])
def test_invalid_files_are_rejected(name, data, issue):
    result = ImageProcessor().process(name, data)
    assert result["ok"] is False and issue in result["issues"][0]


def test_dominant_colors_shares_sum_to_one():
    result = ImageProcessor().process("scin.png", variant("original"))
    assert result["colors"] and abs(sum(s for _, s in result["colors"]) - 1) < 0.01


# ---------- SCIN downloader (no network needed) ----------
def test_scin_label_matching():
    assert fetch_scin.match_condition("Acne") == "acne"
    assert fetch_scin.match_condition("Allergic Contact Dermatitis") == "contact_dermatitis"
    assert fetch_scin.match_condition("Tinea") == "ringworm"
    assert fetch_scin.match_condition("Tinea Versicolor") is None
    assert fetch_scin.match_condition("Melanoma") == "potential_malignancy"
    assert fetch_scin.match_condition("Melanocytic Nevus") == "suspicious_spot"
    assert fetch_scin.match_condition("Epidermal nevus") is None


def test_scin_candidates_and_diverse_pick():
    cases = [{"case_id": str(i), "image_1_path": f"dataset/images/{i}.png", "image_1_shot_type": "CLOSE_UP",
              "fitzpatrick_skin_type": fst} for i, fst in enumerate(["FST1", "FST1", "FST4", "FST6"])]
    labels = [{"case_id": "0", "weighted_skin_condition_label": "{'Tinea': 0.9}"},
              {"case_id": "1", "weighted_skin_condition_label": "{'Tinea': 0.8}"},
              {"case_id": "2", "weighted_skin_condition_label": "{'Tinea': 0.6, 'Eczema': 0.4}"},
              {"case_id": "3", "weighted_skin_condition_label": "{'Tinea': 0.3, 'Eczema': 0.7}"}]
    found = fetch_scin.candidates(cases, labels)
    assert [c[3] for c in found["ringworm"]] == ["0", "1", "2"]
    assert [c[3] for c in fetch_scin.pick_diverse(found["ringworm"], 2)] == ["0", "2"]   # FST1 then FST4
    assert [c[3] for c in found["inflamed_skin"]] == ["3"]


def test_reference_images_listed_in_conditions_exist(kb):
    for condition_id, info in kb.conditions.items():
        assert len(kb.get_media(condition_id)) == len(info.get("media", [])), f"missing file for {condition_id}"


# ---------- Questionnaire ----------
def test_follow_ups_only_when_triggered():
    assert follow_ups_for(["mole"]) == {}
    assert "ring_clearer_center" in follow_ups_for(["round_patch"])
    assert "new_contact_item" in follow_ups_for(["rash"])
