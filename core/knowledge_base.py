"""KnowledgeBase: loads the rules and condition details from the JSON files in data/. Shared core class."""
import json
from pathlib import Path

from .rule import Rule

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class KnowledgeBase:
    def __init__(self, data_dir=DATA_DIR):
        self.data_dir = Path(data_dir)
        self.rules = []          # list of Rule objects
        self.conditions = {}     # condition id -> name, description, care level, next steps, media
        self.care_levels = {}    # care level id -> label, color, advice

    def load_rules(self, filename="rules.json"):
        """Read the rules file and turn each entry into a Rule."""
        with open(self.data_dir / filename, encoding="utf-8") as f:
            data = json.load(f)

        self.rules = []
        seen_ids = []
        for entry in data["rules"]:
            rule = Rule.from_dict(entry)
            if rule.id in seen_ids:
                raise ValueError("Duplicate rule ids in rules.json")
            seen_ids.append(rule.id)
            self.rules.append(rule)
        return self.rules

    def load_conditions(self, filename="conditions.json"):
        """Read the conditions file. Every rule's conclusion must be a known condition."""
        with open(self.data_dir / filename, encoding="utf-8") as f:
            data = json.load(f)
        self.conditions = data["conditions"]
        self.care_levels = data["care_levels"]

        missing = []
        for rule in self.rules:
            if rule.conclusion not in self.conditions and rule.conclusion not in missing:
                missing.append(rule.conclusion)
        if missing:
            missing.sort()
            raise ValueError(f"Rules conclude unknown conditions: {missing}")
        return self.conditions

    def load(self):
        """Load both files. Returns the knowledge base so it can be used right away."""
        self.load_rules()
        self.load_conditions()
        return self

    def get_condition(self, condition_id):
        """Details for one condition, including its id and its care level info."""
        info = dict(self.conditions[condition_id])     # a copy, so the original is not changed
        info["id"] = condition_id
        info["care"] = self.care_levels[info["care_level"]]
        return info

    def get_media(self, condition_id):
        """File paths of the reference photos for one condition (only photos that exist)."""
        paths = []
        for filename in self.conditions[condition_id].get("media", []):
            path = self.data_dir / "reference_images" / filename
            if path.exists():
                paths.append(path)
        return paths
