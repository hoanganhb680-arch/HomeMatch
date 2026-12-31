import unittest
from pathlib import Path

from tools.f02_eval.f02_blind_score import evaluate, grade
from tools.f02_eval.f02_compare import compare, score


class RentalComparisonTests(unittest.TestCase):
    def test_blind_judgments_cover_all_returned_slots_and_keep_unknown_distinct(self):
        dataset = Path(__file__).resolve().parents[2] / "reports" / "f02-blind-hanoi"
        self.assertTrue(evaluate(dataset))
        fields = ("rent", "size")
        for size, expected in [("FAIL", "FAIL"), ("UNKNOWN", "UNKNOWN"), ("PASS", "PASS")]:
            self.assertEqual(grade({"id": "x", "size": size, "rent": "PASS"}, fields), expected)
        self.assertEqual(grade({"id": "x", "size": "FAIL", "rent": "UNKNOWN"}, fields), "FAIL")
        with self.assertRaises(ValueError):
            grade({"id": "x", "size": "assumed", "rent": "PASS"}, fields)

    def test_rank_changes_when_the_same_verified_room_appears_later(self):
        room = {"verdict": "VERIFIED", "unit_id": "room", "source_url": "https://example.org/r"}
        uncertain = {"verdict": "UNVERIFIED"}
        self.assertEqual(score([room, uncertain])["reciprocal_rank_first_verified"], 1)
        self.assertEqual(score([uncertain, room])["reciprocal_rank_first_verified"], 0.5)
        self.assertEqual(score([uncertain])["reciprocal_rank_first_verified"], 0)

    def test_duplicate_rooms_count_once_and_missing_run_is_not_an_empty_answer(self):
        entry = {
            "verdict": "VERIFIED",
            "unit_id": "one",
            "source_url": "https://example.org/a",
        }
        judged = [
            entry,
            dict(entry, source_url="https://example.org/b"),
            {"verdict": "VIOLATES_HARD"},
        ]
        runs = [
            {"case_id": "one", "system": "A", "status": "OK", "rows": judged},
            {"case_id": "one", "system": "B", "status": "OK", "rows": []},
            {"case_id": "two", "system": "A", "status": "OK", "rows": []},
            {"case_id": "two", "system": "B", "status": "UNAVAILABLE"},
        ]
        result = compare(runs, ["A", "B"])
        self.assertEqual(result["incomplete_cases"], {"two": ["B"]})
        self.assertEqual(result["paired_cases"], 1)
        self.assertEqual(result["means_per_paired_case"]["A"]["hard_violations"], 1)
        self.assertEqual(result["verified_unit_differences"][0]["mean_difference"], 1)
        self.assertIsNone(
            result["verified_unit_differences"][0]["paired_95pct_interval"]
        )
        self.assertEqual(compare(runs[:1], ["A", "B"])["verified_unit_differences"], [])

    def test_invalid_or_unjudged_shortlists_cannot_be_scored_as_verified(self):
        for entries in (
            [
                {
                    "verdict": "VERIFIED",
                    "unit_id": "",
                    "source_url": "https://example.org",
                }
            ],
            [{"verdict": "UNKNOWN"}],
            [{"verdict": "UNVERIFIED"}] * 6,
        ):
            with self.assertRaises(ValueError):
                score(entries)
