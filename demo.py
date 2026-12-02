"""Command-line demo: run a test case end to end (photo + answers) and save the HTML report.

Usage:  python demo.py TC04 tests/sample_images/scin_sample_1.png
"""
import json
import sys
from pathlib import Path

import cv2

from core.explanation_builder import ExplanationBuilder
from core.image_processor import ImageProcessor
from core.inference_engine import InferenceEngine
from core.knowledge_base import KnowledgeBase
from evaluate import build_case

ROOT = Path(__file__).resolve().parent


def main(case_id: str, photo_path: str, out_dir: str = "docs/results"):
    tc = next(c for c in json.loads((ROOT / "tests/test_cases.json").read_text())["cases"] if c["id"] == case_id)
    kb = KnowledgeBase().load()
    engine, explainer, processor = InferenceEngine(kb), ExplanationBuilder(kb), ImageProcessor()

    photo = processor.process(Path(photo_path).name, Path(photo_path).read_bytes())
    print(f"[ImageProcessor] {photo_path}: ok={photo['ok']} sharpness={photo['sharpness']} "
          f"brightness={photo['brightness']} colors={[c for c, _ in photo['colors']]}")

    case = build_case(tc["facts"])
    case.images.append(photo["image"])
    print(f"[Case] {len(case.get_facts())} facts: {case.get_facts()}")

    result = engine.evaluate(case)
    print(f"[InferenceEngine] status={result.status} ranked={result.ranked} "
          f"fired={[r.id for r in result.fired_rules]} time={result.seconds * 1000:.3f} ms")

    exp = explainer.build_explanation(result)
    print(f"[ExplanationBuilder] {exp['headline']}")
    for line in exp["reasons"]:
        print("   -", line)
    out = ROOT / out_dir / f"report_{case_id}.html"
    out.write_text(explainer.render_html(result, cv2.imencode(".png", photo["image"])[1].tobytes()))
    print(f"[Output] report saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
