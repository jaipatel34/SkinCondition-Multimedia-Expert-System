"""Download real reference photos from the SCIN dataset (Google Research).

Run once from the project folder:   python tools/fetch_scin.py

What it does:
  1. Downloads scin_cases.csv and scin_labels.csv from the public dx-scin-public-data bucket.
  2. For each condition in data/conditions.json, finds cases whose dermatologist label
     (weighted_skin_condition_label) matches that condition with weight >= 0.5.
  3. Picks up to 3 close-up photos per condition, spread across Fitzpatrick skin types.
  4. Saves them to data/reference_images/ and updates the "media" list in conditions.json.
  5. Saves 2 photos to tests/sample_images/ for the image-processing tests.
  6. Writes data/reference_images/ATTRIBUTION.md with every case id used.

SCIN is released under the SCIN Data Use License (see the dataset's GitHub repository).
Read it before sharing the app. Do not try to identify any contributor.
Dataset: https://github.com/google-research-datasets/scin
Citation: Ward A, et al. Creating an Empirical Dermatology Dataset Through Crowdsourcing With
Web Search Advertisements. JAMA Netw Open. 2024. doi:10.1001/jamanetworkopen.2024.46615
"""
import ast
import csv
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUCKET = "dx-scin-public-data"
BASE_URL = f"https://storage.googleapis.com/{BUCKET}/"
CACHE = ROOT / "scin_cache"
REF_DIR = ROOT / "data" / "reference_images"
SAMPLE_DIR = ROOT / "tests" / "sample_images"
PER_CONDITION = 3
MIN_WEIGHT = 0.5

# Dermatologist label text (lowercase regex) -> our condition id.
# Run the script once and check the printed "most common labels" list; adjust patterns if needed.
LABEL_PATTERNS = {
    "acne": [r"^acne\b"],
    "contact_dermatitis": [r"contact dermatitis"],
    "ringworm": [r"^tinea(?! versicolor)", r"\bringworm\b"],
    "potential_malignancy": [r"\bmelanoma\b"],
    "suspicious_spot": [r"melanocytic n(a)?evus", r"atypical n(a)?evus", r"dysplastic n(a)?evus"],  # moles only, not epidermal nevus
    "actinic_damage_or_carcinoma": [r"basal cell", r"\bbcc\b"],
    "actinic_keratosis_or_scc": [r"actinic keratosis", r"\bscc\b", r"squamous cell"],
    "rosacea_vascular": [r"\brosacea\b", r"telangiectasia"],
    "inflamed_skin": [r"^eczema\b", r"irritant"],
    "nodular_growth": [r"prurigo nodularis", r"keratoacanthoma", r"dermatofibroma"],
    "urgent": [r"\bimpetigo\b", r"\bcellulitis\b", r"\babscess\b"],
}


def download(path: str, dest: Path) -> Path:
    """Fetch one object from the public bucket (HTTPS first, then the Google Cloud client)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return dest
    try:
        with urllib.request.urlopen(BASE_URL + path, timeout=60) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
        return dest
    except Exception as http_error:
        try:
            from google.cloud import storage  # pip install google-cloud-storage
            storage.Client.create_anonymous_client().bucket(BUCKET).blob(path).download_to_filename(dest)
            return dest
        except Exception as gcs_error:
            sys.exit(f"Could not download {path}.\n  HTTPS: {http_error}\n  GCS client: {gcs_error}\n"
                     f"Try: pip install google-cloud-storage   or   gsutil cp gs://{BUCKET}/{path} {dest}")


def read_csv(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_weights(text: str) -> dict:
    if not text or text.strip() in ("", "{}", "nan"):
        return {}
    try:
        return {str(k): float(v) for k, v in ast.literal_eval(text).items()}
    except (ValueError, SyntaxError):
        return {}


def match_condition(label: str):
    label = label.lower().strip()
    for condition_id, patterns in LABEL_PATTERNS.items():
        if any(re.search(p, label) for p in patterns):
            return condition_id
    return None


def candidates(cases: list, labels: list) -> dict:
    """condition id -> list of (weight, fitzpatrick, image path), best first."""
    case_by_id = {c["case_id"]: c for c in cases}
    found = {cid: [] for cid in LABEL_PATTERNS}
    for row in labels:
        weights = parse_weights(row.get("weighted_skin_condition_label", ""))
        if not weights:
            continue
        top_label, top_weight = max(weights.items(), key=lambda kv: kv[1])
        condition_id = match_condition(top_label)
        case = case_by_id.get(row["case_id"])
        if condition_id is None or top_weight < MIN_WEIGHT or case is None:
            continue
        for i in (1, 2, 3):
            path = (case.get(f"image_{i}_path") or "").strip()
            if path and case.get(f"image_{i}_shot_type") == "CLOSE_UP":
                found[condition_id].append((top_weight, case.get("fitzpatrick_skin_type", "NONE_SELECTED"),
                                            path, row["case_id"], top_label))
                break
    for items in found.values():
        items.sort(key=lambda t: -t[0])
    return found


def pick_diverse(items: list, n: int) -> list:
    """Highest-weight photos first, but at most one per Fitzpatrick type until n are chosen."""
    chosen, seen = [], set()
    for item in items:
        if item[1] not in seen:
            chosen.append(item)
            seen.add(item[1])
        if len(chosen) == n:
            return chosen
    for item in items:
        if item not in chosen:
            chosen.append(item)
        if len(chosen) == n:
            break
    return chosen


def main():
    cases = read_csv(download("dataset/scin_cases.csv", CACHE / "dataset" / "scin_cases.csv"))
    labels = read_csv(download("dataset/scin_labels.csv", CACHE / "dataset" / "scin_labels.csv"))
    print(f"Loaded {len(cases)} cases and {len(labels)} label rows")

    counts = {}
    for row in labels:
        for label in parse_weights(row.get("weighted_skin_condition_label", "")):
            counts[label] = counts.get(label, 0) + 1
    print("Most common dermatologist labels:", ", ".join(f"{k} ({v})" for k, v in
                                                         sorted(counts.items(), key=lambda kv: -kv[1])[:25]))

    conditions_path = ROOT / "data" / "conditions.json"
    data = json.loads(conditions_path.read_text())
    REF_DIR.mkdir(parents=True, exist_ok=True)
    attribution = ["# Reference image attribution", "",
                   "All images are from the SCIN dataset (Google Research), released under the SCIN Data Use License.",
                   "Ward A, et al. JAMA Netw Open. 2024. doi:10.1001/jamanetworkopen.2024.46615", "",
                   "| File | SCIN case id | Dermatologist label | Weight | Fitzpatrick (self-reported) |",
                   "| --- | --- | --- | --- | --- |"]
    samples = []
    for condition_id, items in candidates(cases, labels).items():
        chosen = pick_diverse(items, PER_CONDITION)
        files = []
        for weight, fst, path, case_id, label in chosen:
            name = f"{condition_id}_{case_id}{Path(path).suffix.lower()}"
            shutil.copy(download(path, CACHE / path), REF_DIR / name)
            files.append(name)
            attribution.append(f"| {name} | {case_id} | {label} | {weight:.2f} | {fst} |")
        data["conditions"][condition_id]["media"] = files
        print(f"{condition_id:30} {len(files)} image(s)" + ("   <-- none found, check LABEL_PATTERNS" if not files else ""))
        if files and len(samples) < 2 and condition_id in ("ringworm", "suspicious_spot", "acne", "potential_malignancy"):
            samples.append(REF_DIR / files[0])

    conditions_path.write_text(json.dumps(data, indent=2))
    (REF_DIR / "ATTRIBUTION.md").write_text("\n".join(attribution) + "\n")
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(samples, 1):
        shutil.copy(src, SAMPLE_DIR / f"scin_sample_{i}{src.suffix}")
    print(f"Saved {len(samples)} test photo(s) to tests/sample_images/. Done.")


if __name__ == "__main__":
    main()
