# Skin Condition Multimedia Expert System

CIS 4930 Multimedia Expert Systems, Fall 2026 · Team: Jai Patel (lead), Tommy Lin, Charan Sriram, Ahsan Hoq, Joshua Betska · Domain expert: Saim Shaikh

A rule-based expert system that takes skin photos plus questionnaire answers, runs 12 expert IF/THEN rules with certainty factors, and returns a ranked list of possible conditions with an explanation, reference images, and next steps. **For education only; not a medical diagnosis.**

## Run it

```bash
pip install -r requirements.txt
python tools/fetch_scin.py        # one time: downloads real reference photos from SCIN
python -m streamlit run app.py              # opens the app at http://localhost:8501
python -m pytest -v               # 55 tests + 1 known-limitation test (xfail); photo tests need fetch_scin first
python evaluate.py                # 18 expert test cases: accuracy and speed
python demo.py TC04 tests/sample_images/scin_sample_1.png   # end-to-end run in the terminal, saves an HTML report
```

## Project layout

| Path | Module | What it does |
| --- | --- | --- |
| `app.py` | 1. User Interface (Streamlit) | Photo upload, questionnaire with follow-ups, results page |
| `core/image_processor.py` | 2. Image Processing (OpenCV) | `validate_file()`, `check_quality()`, `resize_image()`, `dominant_colors()` |
| `core/knowledge_base.py`, `data/*.json` | 3. Knowledge Base | `load_rules()`, `get_condition()`, `get_media()`; rules and conditions live in JSON |
| `core/inference_engine.py`, `core/rule.py` | 4. Inference Engine | `check_urgent_rules()`, `evaluate()`, `rank_results()`; `Rule.matches()/apply()/explain()` |
| `core/explanation_builder.py` | 5. Explanation and Output | `summarize_matches()`, `build_explanation()`, `select_media()`, `render_html()` |
| `core/case.py` | Shared core | `Case.set_fact()`, `get_facts()`, `validate_answers()` |
| `core/questions.py` | UI support | Question text, options, and follow-up triggers |
| `tests/` | Testing | Unit tests, headless app test, 18 expert test cases |
| `tools/fetch_scin.py` | Assets | Downloads reference photos and test photos from the SCIN dataset |

## Before real use

- All images come from the **SCIN dataset** (Google Research, https://github.com/google-research-datasets/scin), downloaded by `tools/fetch_scin.py`. No images are generated. Read the SCIN Data Use License before sharing the app, never try to identify contributors, and keep `data/reference_images/ATTRIBUTION.md`.
- If a condition shows "0 images" when you run the script, check the printed list of dermatologist labels and adjust `LABEL_PATTERNS` in `tools/fetch_scin.py`.
- Rule changes go in `data/rules.json` only 


