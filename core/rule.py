"""Rule: one IF/THEN rule with a certainty factor (CF). Shared by the inference engine and the explanation builder."""


class Rule:
    def __init__(self, id, name, conditions, conclusion, cf, priority="normal",
                 explanation="", source="", expert_review="pending"):
        self.id = id                      # for example "R5"
        self.name = name                  # short name, for example "Recent change"
        self.conditions = conditions      # the IF part: a list of conditions that must all be true
        self.conclusion = conclusion      # the THEN part: a condition id, for example "acne"
        self.cf = cf                      # certainty factor from 0 to 1
        self.priority = priority          # "urgent", "high", "normal", or "low"
        self.explanation = explanation    # plain-language reason shown to the user
        self.source = source
        self.expert_review = expert_review
        self.matched_evidence = []        # filled in by matches(): which answers made the rule fire

    @staticmethod
    def from_dict(data):
        """Build a Rule from one entry in rules.json."""
        if data["cf"] <= 0 or data["cf"] > 1:
            raise ValueError(f"Rule {data['id']}: CF must be between 0 and 1")
        return Rule(data["id"], data["name"], data["conditions"], data["conclusion"], data["cf"],
                    data.get("priority", "normal"), data.get("explanation", ""),
                    data.get("source", ""), data.get("expert_review", "pending"))

    def check_condition(self, condition, facts):
        """Check one condition against the user's facts.

        Returns two things: whether it passed, and a short text describing the evidence.

        A condition looks like {"fact": ..., "op": ..., "value": ...}, or it can be a group:
          {"any_of": [...]}  passes when at least one condition inside passes (OR)
          {"all_of": [...]}  passes when every condition inside passes (AND)
        """
        if "any_of" in condition:
            passed_texts = []
            for part in condition["any_of"]:
                passed, text = self.check_condition(part, facts)
                if passed:
                    passed_texts.append(text)
            return len(passed_texts) > 0, " or ".join(passed_texts)

        if "all_of" in condition:
            all_passed = True
            texts = []
            for part in condition["all_of"]:
                passed, text = self.check_condition(part, facts)
                if not passed:
                    all_passed = False
                if text:
                    texts.append(text)
            return all_passed, " and ".join(texts)

        fact = condition["fact"]
        op = condition["op"]
        target = condition["value"]
        value = facts.get(fact)
        if value is None:             # the question was never answered
            return False, None

        if op == "includes_any":
            # Passes if the user picked at least one of the target answers.
            hits = sorted(set(value) & set(target))
            return len(hits) > 0, fact + ": " + ", ".join(hits)

        if op == "count_at_least":
            # Passes if the user picked at least `target` answers from the "among" list.
            among = condition.get("among", value)
            hits = sorted(set(value) & set(among))
            return len(hits) >= target, f"{fact}: {', '.join(hits)} ({len(hits)} found)"

        if op == "equals":
            return value == target, f"{fact} = {value}"

        raise ValueError(f"Unknown operator {op!r}")

    def matches(self, facts):
        """True when every IF condition is true. 'Unsure' answers never make a condition true."""
        evidence = []
        for condition in self.conditions:
            passed, text = self.check_condition(condition, facts)
            if not passed:
                self.matched_evidence = []
                return False
            evidence.append(text)
        self.matched_evidence = evidence
        return True

    def apply(self, scores):
        """Give this rule's conclusion a score. Each condition keeps its highest matched CF."""
        old_score = scores.get(self.conclusion, 0.0)
        if self.cf > old_score:
            scores[self.conclusion] = self.cf
        else:
            scores[self.conclusion] = old_score
        return scores[self.conclusion]

    def explain(self, evidence=None):
        """One line saying why this rule fired."""
        if evidence is None:
            evidence = self.matched_evidence
        evidence_text = "; ".join(evidence)
        return f"{self.id} ({self.name}, CF {self.cf:.2f}): {self.explanation} [Evidence: {evidence_text}]"
