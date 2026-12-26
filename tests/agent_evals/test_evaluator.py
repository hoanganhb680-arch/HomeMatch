import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.f01_evaluate import (
    BUDGETS,
    Score,
    check_turn,
    note_changes_match,
    read_cases,
    same_chat_outcome,
    scoped_changes,
    search_job_issues,
    search_state_matches,
    sse_events,
)


def profile(items):
    return {scope: {"profile": {"items": values, "unresolved_notes": []}}
            for scope, values in items.items()}


class EvaluatorTests(unittest.TestCase):
    def test_notes_check_both_scopes_and_distinct_matches(self):
        def note(body):
            return {"text": body, "state": "UNRESOLVED"}
        actual = [("CURRENT_SEARCH", note("balcony only with safety lock")),
                  ("PERSISTENT", note("independent entrance only"))]
        expected = {"notes": [{"scope": "PERSISTENT", "terms": ["entrance", "only"]},
                              {"scope": "CURRENT_SEARCH", "terms": ["balcony", "lock"]}]}
        self.assertTrue(note_changes_match(expected, actual))
        self.assertFalse(note_changes_match(expected, [("CURRENT_SEARCH", n) for _, n in actual]))

    def test_actual_jobs_and_versions_have_to_match_intent(self):
        versions = {"current_search": 1, "persistent": 1}
        job = {"id": "job", "origin": "CHAT", "versions": versions}
        result = {"research_job_id": "job", "versions": versions, "handoff_requested": True}
        self.assertFalse(search_job_issues({"search_state": "DISPATCHED"}, result, {}, {"job": job}))
        self.assertTrue(search_job_issues({"search_state": "IDLE"}, result, {}, {"job": job}))
        self.assertTrue(search_job_issues({"search_state": "DISPATCHED"}, result, {},
                                          {"job": job, "second": {**job, "id": "second"}}))
        self.assertTrue(search_job_issues({"search_state": "DISPATCHED"}, result, {},
                                          {"job": {**job, "versions": {"persistent": 0}}}))

    def test_grade_persisted_search_separately_from_a_profile_edit(self):
        queued = {"research": {"status": "QUEUED"}, "handoff_requested": True, "receipts": []}
        done = {**queued, "research": {"status": "COMPLETED", "leads": []}}
        self.assertTrue(same_chat_outcome(queued, done))
        self.assertFalse(same_chat_outcome(queued, {**done, "receipts": ["unexpected"]}))
        self.assertFalse(same_chat_outcome(queued, {"handoff_requested": True, "receipts": []}))
        pending = {"pending_search": {"waiting_for": "budget.max"}}
        self.assertTrue(search_state_matches("DISPATCHED", {}, done))
        self.assertFalse(search_state_matches("IDLE", pending, {}))
        self.assertFalse(search_state_matches("IDLE", {}, done))
        self.assertTrue(search_state_matches("WAITING", pending, {}))

    def test_first_turn_provider_deadline_is_scored_without_dialogue_state(self):
        snapshot = profile({"CURRENT_SEARCH": {}, "PERSISTENT": {}})
        for scope in snapshot.values():
            scope["profile"]["unresolved_notes"] = []
            scope["versions"] = {"persistent": 0, "current_search": 0}
        result = {
            "error": "MODEL_DEADLINE", "text": "", "receipts": [], "committed_operation_ids": [],
            "versions": snapshot["CURRENT_SEARCH"]["versions"],
        }
        counters = dict.fromkeys(BUDGETS, 0)
        counters.update(model_http_attempts=1, fallback=True)
        run = {"status": "FAILED", "counters": counters, "result": result}
        event = {"type": "run.failed", "result": result, "sequence": 1}
        score = Score("live")
        issues = check_turn(
            {"changes": []}, snapshot, snapshot, [event], run, {}, [], score, set(),
        )
        self.assertEqual(issues, ["run ended FAILED (MODEL_DEADLINE)"])
        self.assertEqual(score.report()["runtime_counters"]["model_http_attempts"]["total"], 1)

    def test_corpus_has_disjoint_families_and_all_plan_scenarios(self):
        cases = read_cases()
        dialogue = [case for case in cases if "turns" in case]
        self.assertGreaterEqual(len(dialogue), 95)
        groups = {split: {case["family"] for case in dialogue if case["split"] == split}
                  for split in ("dev", "holdout")}
        self.assertTrue(all(groups.values()))
        self.assertFalse(groups["dev"] & groups["holdout"])

    def test_scope_move_is_detected_even_when_effective_value_is_identical(self):
        target = {"state": "KNOWN", "value": 3_000_000, "strength": "SOFT"}
        before = profile({"PERSISTENT": {"budget.target": target}, "CURRENT_SEARCH": {}})
        after = profile({"PERSISTENT": {"budget.target": target},
                         "CURRENT_SEARCH": {"budget.target": target}})
        self.assertEqual(scoped_changes(before, after), {
            ("CURRENT_SEARCH", "budget.target"): target,
        })

    def test_separate_value_and_scope_denominators(self):
        score = Score("live")
        actual = {("PERSISTENT", "budget.target"): {
            "state": "KNOWN", "value": 3_000_000, "strength": "HARD",
        }}
        score.extraction({"changes": [{"field": "budget.target", "value": 3_000_000,
                                       "strength": "SOFT"}]}, actual, True)
        score.extraction({"changes": []}, actual, True)
        metrics = score.report()
        self.assertEqual(metrics["value_extraction"], {"tp": 1, "fp": 1, "fn": 0, "f1": 2/3})
        self.assertEqual(metrics["strength"]["sample"], 1)
        self.assertEqual(metrics["strength"]["matches"], 0)
        self.assertEqual(metrics["scope"]["matches"], 0)
        self.assertEqual(metrics["false_extraction"]["sample"], 1)
        self.assertEqual(metrics["false_extraction"]["matches"], 1)
        self.assertIsNone(metrics["stop_decisions"]["rate"])

    def test_fixture_extraction_skips_semantic_strength_and_still_checks_optional_values(self):
        score = Score("fixture")
        actual = {("CURRENT_SEARCH", "amenities.parking"): {
            "state": "KNOWN", "value": True, "strength": None,
        }}
        expected = {"changes": [{"field": "amenities.parking", "value": True,
                                 "strength": "HARD", "optional": True}]}
        score.extraction(expected, actual, True)
        metrics = score.report()
        self.assertIsNone(metrics["strength"]["rate"])
        self.assertIsNone(metrics["optional_recall"]["rate"])
        self.assertEqual(metrics["optional_value_scope_recall"]["rate"], 1)

    def test_fixture_rejects_non_null_strength_in_receipt_even_after_correction(self):
        score = Score("fixture")
        actual = {("CURRENT_SEARCH", "budget.max"): {
            "state": "KNOWN", "value": 3_000_000, "strength": None,
        }}
        receipt = {"committed_changes": [{
            "scope": "CURRENT_SEARCH", "field": "budget.max", "new": {"strength": "HARD"},
        }]}
        self.assertEqual(score.fixture_strength_violations(actual, [receipt]),
                         {("CURRENT_SEARCH", "budget.max")})
        self.assertEqual(score.report()["fixture_strength_violations"]["rate"], 1)

    def test_sse_parser_ignores_comments_and_collects_event_json(self):
        event = {"run_id": "abc", "type": "message.completed"}
        lines = [": keep-alive", "", "id: 1", f"data: {json.dumps(event)}", ""]
        self.assertEqual(list(sse_events(lines)), [event])
