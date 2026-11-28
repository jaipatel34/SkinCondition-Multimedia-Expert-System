"""Case: holds all the facts (answers) for one user session. Shared by the UI and the inference engine."""

# Questions where the user can pick several answers (stored as a list).
LIST_FACTS = ["lesion_types", "texture", "colors", "symptoms", "surface", "locations", "other_symptoms"]

# Questions answered with yes / no / unsure.
YES_NO_FACTS = ["changed_recently", "stands_out", "irregular_pattern",
                "ring_raised_scaly_edge", "ring_clearer_center",
                "new_contact_item", "rash_follows_contact_area"]
YES_NO_VALUES = ["yes", "no", "unsure"]

# Recorded only to check fairness. Never used to decide the result.
DEMOGRAPHIC_FACTS = ["age_group", "skin_type"]

# The user must answer these before the case can be checked.
REQUIRED_FACTS = ["duration", "lesion_types", "locations"]


class Case:
    def __init__(self, facts=None, images=None):
        # facts: fact name -> answer, for example "colors" -> ["black", "brown"]
        if facts is None:
            facts = {}
        # images: processed photos (numpy arrays). Kept in memory only, never saved.
        if images is None:
            images = []
        self.facts = facts
        self.images = images
        # sources: fact name -> where the answer came from ("questionnaire" or "follow_up")
        self.sources = {}

    def set_fact(self, name, value, source="questionnaire"):
        """Store one answer, cleaned up so the rules can compare it."""
        if name in LIST_FACTS:
            # Lowercase, trim spaces, remove duplicates, and sort.
            cleaned = []
            if value is None:
                value = []
            for item in value:
                item = str(item).strip().lower()
                if item not in cleaned:
                    cleaned.append(item)
            cleaned.sort()
            value = cleaned
        elif name in YES_NO_FACTS:
            # An empty answer counts as "unsure".
            if value:
                value = str(value).strip().lower()
            else:
                value = "unsure"
            if value not in YES_NO_VALUES:
                raise ValueError(f"{name} must be yes, no, or unsure (got {value!r})")
        self.facts[name] = value
        self.sources[name] = source

    def get_fact(self, name, default=None):
        """Return one answer, or default if it was never set."""
        if name in self.facts:
            return self.facts[name]
        return default

    def get_facts(self):
        """All answers the inference engine may use (demographics are left out)."""
        facts = {}
        for name in self.facts:
            if name not in DEMOGRAPHIC_FACTS:
                facts[name] = self.facts[name]
        return facts

    def validate_answers(self):
        """Return a list of problems. An empty list means the case is ready to check."""
        problems = []
        for name in REQUIRED_FACTS:
            value = self.get_fact(name)
            if value is None or value == "" or value == []:
                problems.append("Please answer: " + name.replace("_", " "))
        return problems

    def unsure_answers(self):
        """Names of the questions the user answered 'unsure'."""
        unsure = []
        for name in self.facts:
            if self.facts[name] == "unsure":
                unsure.append(name)
        return unsure
