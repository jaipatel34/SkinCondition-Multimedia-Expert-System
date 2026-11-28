"""InferenceEngine: checks the IF/THEN rules against the user's facts. Shared core class.

Follows the execution flow:
  1. Check urgent rules first, so an emergency is never outranked.
  2. Check every other rule and record each one that matches.
  3. If no rule matches, the result is "insufficient information".
  4. Score each condition by its highest matched CF.
  5. Report every condition tied for the highest CF.
"""
import time

# Lower number = more serious. Used to order conditions that have the same CF.
PRIORITY_ORDER = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
LOW_CONFIDENCE = 0.50


class DiagnosisResult:
    """Everything the engine found for one case."""

    def __init__(self, status, ranked=None, fired_rules=None, unsure=None,
                 low_confidence=False, seconds=0.0, evidence=None):
        if ranked is None:
            ranked = []
        if fired_rules is None:
            fired_rules = []
        if unsure is None:
            unsure = []
        if evidence is None:
            evidence = {}
        self.status = status                  # "urgent", "ok", or "insufficient_info"
        self.ranked = ranked                  # [(condition_id, cf), ...] highest CF first
        self.fired_rules = fired_rules        # Rule objects that matched
        self.unsure = unsure                  # questions the user answered "unsure"
        self.low_confidence = low_confidence  # True when the top CF is below 50%
        self.seconds = seconds                # how long the inference took
        self.evidence = evidence              # rule id -> list of matched facts

        # The top condition, or None when nothing matched.
        if ranked:
            self.top = ranked[0]
        else:
            self.top = None

        # Every condition tied for the highest CF (just one item when there is no tie).
        self.tied_top = []
        if ranked:
            best_cf = ranked[0][1]
            for condition_id, cf in ranked:
                if cf == best_cf:
                    self.tied_top.append((condition_id, cf))
        self.is_tie = len(self.tied_top) > 1

    def explanation_lines(self):
        """One line per fired rule, saying why it fired."""
        lines = []
        for rule in self.fired_rules:
            lines.append(rule.explain(self.evidence.get(rule.id)))
        return lines


class InferenceEngine:
    def __init__(self, kb):
        self.kb = kb

    def check_urgent_rules(self, facts):
        """Return the urgent rules that match. These are checked before anything else."""
        matched = []
        for rule in self.kb.rules:
            if rule.priority == "urgent" and rule.matches(facts):
                matched.append(rule)
        return matched

    def evaluate(self, case):
        """Run all the rules on a case and return a DiagnosisResult."""
        start = time.perf_counter()
        facts = case.get_facts()

        # Step 1: urgent rules win right away.
        urgent = self.check_urgent_rules(facts)
        if urgent:
            scores = {}
            for rule in urgent:
                rule.apply(scores)
            return DiagnosisResult("urgent", self.rank_results(scores, urgent), urgent,
                                   case.unsure_answers(), seconds=time.perf_counter() - start,
                                   evidence=self.collect_evidence(urgent))

        # Step 2: check every other rule and keep the ones that match.
        scores = {}
        fired = []
        for rule in self.kb.rules:
            if rule.priority != "urgent" and rule.matches(facts):
                rule.apply(scores)
                fired.append(rule)

        # Step 3: nothing matched.
        if not fired:
            return DiagnosisResult("insufficient_info", unsure=case.unsure_answers(),
                                   seconds=time.perf_counter() - start)

        # Steps 4 and 5: rank by CF. DiagnosisResult works out the ties.
        ranked = self.rank_results(scores, fired)
        top_cf = ranked[0][1]
        return DiagnosisResult("ok", ranked, fired, case.unsure_answers(),
                               low_confidence=top_cf < LOW_CONFIDENCE,
                               seconds=time.perf_counter() - start,
                               evidence=self.collect_evidence(fired))

    @staticmethod
    def collect_evidence(rules):
        """rule id -> the facts that made that rule fire."""
        evidence = {}
        for rule in rules:
            evidence[rule.id] = list(rule.matched_evidence)
        return evidence

    def rank_results(self, scores, fired):
        """Sort conditions by CF, highest first.

        When two conditions have the same CF, the one from the more serious rule comes first,
        then they are sorted by name.
        """
        # The most serious priority of the rules that support each condition.
        best_priority = {}
        for rule in fired:
            priority = PRIORITY_ORDER[rule.priority]
            if rule.conclusion not in best_priority or priority < best_priority[rule.conclusion]:
                best_priority[rule.conclusion] = priority

        # Sorting a list of tuples compares the first item, then the second, then the third.
        # The CF is made negative so the highest CF comes first.
        rows = []
        for condition_id, cf in scores.items():
            cf = round(cf, 4)
            rows.append((-cf, best_priority[condition_id], condition_id))
        rows.sort()

        ranked = []
        for negative_cf, priority, condition_id in rows:
            ranked.append((condition_id, -negative_cf))
        return ranked
