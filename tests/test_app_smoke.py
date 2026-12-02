"""Headless run of app.py (User Interface module) with scripted answers."""
import importlib
import sys
from pathlib import Path

from tests import fake_streamlit

import pytest

SAMPLES = Path(__file__).resolve().parent / "sample_images"


def scin_photo():
    photos = sorted(SAMPLES.glob("scin_sample_*"))
    if not photos:
        pytest.skip("No SCIN sample photo yet: run python tools/fetch_scin.py")
    return photos[0].name, photos[0].read_bytes()


def run_app(answers, uploads):
    st = fake_streamlit.make(answers, uploads)
    sys.modules["streamlit"] = st
    sys.modules.pop("app", None)
    app = importlib.import_module("app")
    app.main()
    return st


def texts(st, kind):
    return [str(text) for k, text in st.log if k == kind]


def test_full_run_ringworm():
    st = run_app({"lesion_types": ["round_patch"], "texture": ["scaly"], "symptoms": ["itching"],
                  "locations": ["arms"], "duration": "1 to 4 weeks",
                  "ring_raised_scaly_edge": "yes", "ring_clearer_center": "yes"},
                 [scin_photo()])
    assert "Follow-up questions" in texts(st, "subheader")
    assert any(t.startswith("Most likely: Ringworm") for t in texts(st, "subheader"))
    assert any("R4" in t for t in texts(st, "markdown"))
    assert "About each condition in the list" in texts(st, "subheader")
    assert any(t.startswith("- **Ringworm (tinea)** (80%): A common fungal") for t in texts(st, "markdown"))
    assert texts(st, "download_button") and texts(st, "bar_chart")


def test_labeled_examples_shown_with_questions():
    st = run_app({"lesion_types": ["mole"], "locations": ["back"], "duration": "1 to 4 weeks"}, [scin_photo()])
    images = texts(st, "image")
    assert any("reference_images" in t for t in images)        # labeled SCIN examples beside the questions


def test_full_run_tie_shows_all_tied_conditions():
    st = run_app({"lesion_types": ["rash"], "symptoms": ["itching"], "surface": ["redness"], "locations": ["face"],
                  "duration": "Less than 1 week", "new_contact_item": "yes", "rash_follows_contact_area": "yes"},
                 [scin_photo()])
    assert any(t.startswith("Tied for most likely") for t in texts(st, "subheader"))
    markdown = texts(st, "markdown")
    assert any(t.startswith("**Contact dermatitis:**") for t in markdown)
    assert any(t.startswith("**Rosacea / vascular pattern:**") for t in markdown)


def test_full_run_urgent():
    st = run_app({"lesion_types": ["mole"], "surface": ["bleeding"], "locations": ["back"],
                  "duration": "1 to 4 weeks"},
                 [scin_photo()])
    assert any("Urgent" in t for t in texts(st, "error"))


def test_missing_photo_is_blocked():
    st = run_app({"lesion_types": ["mole"], "locations": ["back"], "duration": "1 to 4 weeks"}, [])
    assert "Please upload at least one photo." in texts(st, "error")
    assert "result" not in st.session_state


def test_bad_photo_shows_error():
    st = run_app({"lesion_types": ["mole"], "locations": ["back"], "duration": "1 to 4 weeks"},
                 [("notes.txt", b"hello")])
    assert any("only PNG or JPEG" in t for t in texts(st, "error"))
