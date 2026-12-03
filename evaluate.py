"""Run every test case through the full pipeline and report accuracy and speed.

Usage:  python evaluate.py [rules_file.json] [--out results.json]
"""
import argparse
import json
import statistics
import time
from pathlib import Path

from core.case import Case
from core.explanation_builder import ExplanationBuilder
from core.image_processor import ImageProcessor
from core.inference_engine import InferenceEngine
from core.knowledge_base import KnowledgeBase

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT / "tests" / "test_cases.json").read_text())["cases"]


def build_case(facts: dict) -> Case:
    case = Case()
    for name, value in facts.items():
        case.set_fact(name, value)
    return case


def run(rules_file: str = "rules.json") -> dict:
    kb = KnowledgeBase()
    kb.load_rules(rules_file)
    kb.load_conditions()
    engine, explainer = InferenceEngine(kb), ExplanationBuilder(kb)

    rows = []
    for tc in CASES:
        case = build_case(tc["facts"])
        if tc["expected_status"] == "missing_answers":
            # The app blocks these before inference: validate_answers() must list what is missing.
            problems = case.validate_answers()
            rows.append({"id": tc["id"], "title": tc["title"], "expected": "missing_answers",
                         "got": "missing_answers" if problems else "accepted", "cf": None, "tied": None,
                         "runner_up": None, "rules": [], "missing": problems, "passed": bool(problems)})
            continue
        result = engine.evaluate(case)
        top = result.top[0] if result.top else None
        passed = result.status == tc["expected_status"] and top == tc["expected_top"]
        if "expected_low_confidence" in tc:
            passed = passed and result.low_confidence == tc["expected_low_confidence"]
        tied = [c for c, _ in result.tied_top]
        if "expected_tied" in tc:
            passed = passed and sorted(tied) == sorted(tc["expected_tied"])
        explainer.render_html(result)                    # make sure the output stage works for every case
        rows.append({"id": tc["id"], "title": tc["title"], "expected": tc["expected_top"] or tc["expected_status"],
                     "got": top or result.status, "cf": result.top[1] if result.top else None,
                     "tied": tied if len(tied) > 1 else None,
                     "runner_up": list(result.ranked[1]) if len(result.ranked) > 1 else None,
                     "rules": [r.id for r in result.fired_rules], "passed": passed})

    # Speed: full inference (facts -> ranked result) and the full output stage, 1,000 repeats.
    case = build_case(CASES[3]["facts"])
    timings = []
    for _ in range(1000):
        t = time.perf_counter()
        explainer.build_explanation(engine.evaluate(case))
        timings.append((time.perf_counter() - t) * 1000)

    # Image speed uses a real SCIN photo (from tools/fetch_scin.py), if one has been downloaded.
    processor, image_ms = ImageProcessor(), []
    photos = sorted((ROOT / "tests" / "sample_images").glob("scin_sample_*"))
    if photos:
        data = photos[0].read_bytes()
        for _ in range(20):
            t = time.perf_counter()
            processor.process(photos[0].name, data)
            image_ms.append((time.perf_counter() - t) * 1000)

    passed = sum(r["passed"] for r in rows)
    return {"rules_file": rules_file, "cases": rows, "passed": passed, "total": len(rows),
            "accuracy": round(passed / len(rows), 3),
            "inference_ms_mean": round(statistics.mean(timings), 3),
            "inference_ms_p95": round(sorted(timings)[int(0.95 * len(timings))], 3),
            "image_ms_mean": round(statistics.mean(image_ms), 1) if image_ms else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rules_file", nargs="?", default="rules.json")
    parser.add_argument("--out")
    args = parser.parse_args()
    report = run(args.rules_file)
    print(f"{'ID':5} {'Expected':22} {'Got':22} {'CF':>5}  {'Rules fired':18} Result")
    for r in report["cases"]:
        cf = f"{r['cf']:.2f}" if r["cf"] is not None else "-"
        tie = f"  (tied with {', '.join(r['tied'][1:])})" if r["tied"] else ""
        print(f"{r['id']:5} {r['expected']:22} {r['got']:22} {cf:>5}  {','.join(r['rules']):18} "
              f"{'PASS' if r['passed'] else 'FAIL'}{tie}")
    print(f"\nAccuracy: {report['passed']}/{report['total']} ({report['accuracy']:.1%})")
    print(f"Inference + explanation: mean {report['inference_ms_mean']} ms, p95 {report['inference_ms_p95']} ms")
    if report["image_ms_mean"] is None:
        print("Image processing: skipped (run python tools/fetch_scin.py to get a SCIN photo)")
    else:
        print(f"Image processing (SCIN photo): mean {report['image_ms_mean']} ms")
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
