"""Score synthetic Vietnamese dialogues against a local HomeMatch F01 instance."""

import argparse
import json
import os
import re
import statistics
import sys
from collections import Counter
from http.cookiejar import CookieJar
from pathlib import Path
from time import perf_counter
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "agent_evals" / "f01_cases.jsonl"
SCOPES = ("CURRENT_SEARCH", "PERSISTENT")
TERMINAL = {"message.completed", "run.failed", "run.cancelled"}
PLAN_IDS = (
    {f"F01-T{i:02}" for i in range(1, 25)} - {"F01-T22"}
    | {"F01-T22a", "F01-T22b"}
    | {f"F01-E{i:02}" for i in range(1, 21)}
)
BUDGETS = {
    "model_decisions": 3, "model_transport_retries": 1, "logical_tool_calls": 3,
    "tool_transport_retries": 1, "get_preferences": 1, "update_preferences": 2,
}


def read_cases(path=CORPUS):
    cases, ids, covered, families = [], set(), set(), {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        row = json.loads(line)
        case_id = row["id"]
        refs = set(row["scenarios"])
        if case_id in ids or not refs or refs - PLAN_IDS:
            raise ValueError(f"{path}:{line_number}: duplicate ID or invalid scenario reference")
        if "turns" in row:
            family, split = row["family"], row["split"]
            if split not in {"dev", "holdout"} or families.setdefault(family, split) != split:
                raise ValueError(f"{case_id}: family must stay in one split")
            if not row["turns"]:
                raise ValueError(f"{case_id}: empty dialogue")
            for turn in row["turns"]:
                if not turn["text"].strip():
                    raise ValueError(f"{case_id}: empty turn")
                keys = {(item.get("scope", SCOPES[0]), item["field"]) for item in turn["changes"]}
                if len(keys) != len(turn["changes"]) or any(scope not in SCOPES for scope, _ in keys):
                    raise ValueError(f"{case_id}: duplicate changes or invalid scope")
        elif not row.get("evidence") or not row.get("expected"):
            raise ValueError(f"{case_id}: external scenario requires an expected outcome and evidence")
        ids.add(case_id)
        covered |= refs
        cases.append(row)
    if PLAN_IDS - covered:
        raise ValueError(f"Missing scenario IDs: {sorted(PLAN_IDS - covered)}")
    return cases


def normalized(value):
    if isinstance(value, str):
        return " ".join(value.casefold().split())
    if isinstance(value, list):
        return [normalized(item) for item in value]
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in value.items() if item is not None}
    return value


def scoped_changes(before, after):
    changed = {}
    fields = ("state", "value", "strength")
    for scope in SCOPES:
        old = before[scope]["profile"]["items"]
        new = after[scope]["profile"]["items"]
        for field in old.keys() | new.keys():
            if old.get(field) != new.get(field):
                changed[scope, field] = (
                    {key: new[field].get(key) for key in fields} if field in new
                    else {"state": "ABSENT", "value": None, "strength": None}
                )
    return changed


def sse_events(lines):
    data = []
    for line in lines:
        line = (line.decode("utf-8") if isinstance(line, bytes) else line).rstrip("\r\n")
        if not line and data:
            yield json.loads("\n".join(data))
            data.clear()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip(" "))
    if data:
        raise ValueError("Truncated SSE frame")


def label(item):
    value = normalized(item.get("value"))
    if isinstance(value, list) and item.get("field") in {
        "property_type", "commute.mode", "living_rules.pets",
    }:
        value.sort()
    return item.get("state", "KNOWN"), value


def strength_matches(expected, actual):
    if "allowed_strengths" in expected:
        return actual in expected["allowed_strengths"]
    return "strength" not in expected or expected["strength"] == actual


class Score:
    def __init__(self, mode):
        self.mode = mode
        self.counts = Counter()
        self.rates = {name: [0, 0] for name in (
            "strength", "scope", "optional_recall", "false_extraction", "stop_decisions",
            "optional_value_scope_recall", "fixture_strength_violations",
            "structural_question_violations", "labeled_question_mismatches",
            "repeated_question_turns", "budget_violations", "fallbacks",
            "dialogues_with_skip", "dialogues_with_useful_core", "false_save_confirmation",
        )}
        self.usage = []
        self.core_turns = []

    def rate(self, name, matched):
        self.rates[name][0] += bool(matched)
        self.rates[name][1] += 1

    def extraction(self, expected, actual, mutated):
        known = [(item, item.get("scope", SCOPES[0])) for item in expected["changes"]
                 if item.get("state", "KNOWN") == "KNOWN"]
        predictions = [(scope, field, item) for (scope, field), item in sorted(actual.items())
                       if item["state"] == "KNOWN"]
        for item, expected_scope in known:
            matches = [
                (scope, field, observed) for scope, field, observed in predictions
                if item["field"] == field and label(item) == label({"field": field, **observed})
            ]
            match = next((match for match in matches if match[0] == expected_scope), None)
            match = match or (matches[0] if matches else None)
            if match:
                predictions.remove(match)
            self.counts["tp" if match else "fn"] += 1
            # Strength and scope use all eligible gold labels, including missed extractions.
            correct_strength = match and strength_matches(item, match[2]["strength"])
            correct_scope = match and match[0] == expected_scope
            if self.mode == "live" and "strength" in item:
                self.rate("strength", correct_strength)
            self.rate("scope", correct_scope)
            if item.get("optional"):
                self.rate("optional_value_scope_recall", correct_scope)
                if self.mode == "live":
                    self.rate("optional_recall", correct_scope and correct_strength)
        self.counts["fp"] += len(predictions)
        if not expected["changes"] and not expected.get("notes_terms"):
            self.rate("false_extraction", mutated)

    def fixture_strength_violations(self, actual, receipts):
        if self.mode != "fixture":
            return set()
        self.counts["fixture_profile_field_writes"] += sum(
            item["state"] != "ABSENT" for item in actual.values()
        )
        violations = {key for key, item in actual.items() if item["strength"] is not None}
        for receipt in receipts:
            for change in receipt["committed_changes"]:
                item = change["new"]
                if isinstance(item, dict) and item.get("strength") is not None:
                    violations.add((change["scope"], change["field"]))
        self.rate("fixture_strength_violations", bool(violations))
        return violations

    def report(self):
        tp, fp, fn = (self.counts[key] for key in ("tp", "fp", "fn"))
        summary = {"value_extraction": {"tp": tp, "fp": fp, "fn": fn,
                    "f1": (2 * tp / (2 * tp + fp + fn)) if tp or fp or fn else None}}
        summary.update({name: {"matches": n, "sample": total, "rate": n / total if total else None}
                        for name, (n, total) in self.rates.items()})
        if self.mode == "fixture":
            summary["fixture_profile_field_writes"] = self.counts["fixture_profile_field_writes"]
        summary["runtime_counters"] = {
            key: {"sample": len(values), "total": sum(values), "max": max(values)}
            for key in BUDGETS.keys() | {
                "model_http_attempts", "tool_http_attempts", "graph_steps", "envelope_errors",
            }
            if (values := [usage[key] for usage in self.usage if key in usage])
        }
        ordered = sorted(self.core_turns)
        summary["turns_to_useful_core"] = {
            "sample": len(ordered),
            "median": statistics.median(ordered) if ordered else None,
            "p95": ordered[(95 * len(ordered) + 99) // 100 - 1] if ordered else None,
        }
        return summary


class LocalApi:
    def __init__(self, base_url, timeout):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

    def request(self, route, method="GET", body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base_url + route, method=method, data=data,
                          headers={"Content-Type": "application/json"} if data is not None else {})
        response = self.client.open(request, timeout=self.timeout)
        if urlsplit(response.url).netloc != urlsplit(self.base_url).netloc:
            response.close()
            raise ValueError("Unexpected API redirect")
        return response

    def json(self, route, method="GET", body=None):
        with self.request(route, method, body) as response:
            return json.load(response)

    def scoped(self, search_id):
        return {scope: self.json("/preferences?" + urlencode({"search_id": search_id, "scope": scope}))
                for scope in SCOPES}

    def turn(self, thread_id, text):
        body = {"request_id": str(uuid4()), "content": text}
        route = f"/conversations/{thread_id}/messages:stream"
        with self.request(route, "POST", body) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise ValueError("Expected SSE content type")
            events = list(sse_events(response))
        terminals = [event for event in events if event["type"] in TERMINAL]
        if len(terminals) != 1:
            raise ValueError("Expected one terminal event")
        return events, self.json(f"/runs/{terminals[0]['run_id']}")


def same_chat_outcome(terminal, persisted):
    if "research" not in terminal or "research" not in persisted:
        return terminal == persisted
    if terminal["research"] != {"status": "QUEUED"} or persisted["research"].get("status") not in {
        "QUEUED", "READING", "COMPLETED", "STALE", "FAILED",
    }:
        return False
    return {**persisted, "research": terminal["research"]} == terminal


def search_state_matches(expected, state, result):
    wanted = {"IDLE": (False, False, False), "WAITING": (True, False, False),
              "DISPATCHED": (False, True, True)}[expected]
    return (bool(state.get("pending_search")), bool(result.get("research")),
            bool(result.get("handoff_requested"))) == wanted


def note_labels(expected):
    return expected.get("notes", [
        {"scope": SCOPES[0], "terms": expected["notes_terms"]}
    ] if expected.get("notes_terms") else [])


def note_changes_match(expected, actual):
    wanted = note_labels(expected)
    if len(wanted) != len(actual):
        return False

    def matches(labels, notes):
        if not labels:
            return True
        label, *rest = labels
        return any(
            scope == label["scope"] and note["state"] == "UNRESOLVED"
            and all(normalized(term) in normalized(note["text"]) for term in label["terms"])
            and matches(rest, notes[:index] + notes[index + 1:])
            for index, (scope, note) in enumerate(notes)
        )

    return matches(wanted, actual)


def search_job_issues(expected, result, before, after):
    added = {key: row for key, row in after.items() if key not in before}
    job_id = result.get("research_job_id")
    count = expected.get("jobs")
    if count is None:
        search_state = expected.get("search_state")
        count = int(search_state == "DISPATCHED") if search_state else int(bool(job_id))
    issues = []
    if len(added) != count:
        issues.append(f"persisted new jobs {len(added)}; expected {count}")
    if job_id and (
        job_id not in added or added[job_id]["origin"] != "CHAT"
        or added[job_id]["versions"] != result["versions"]
    ):
        issues.append("job ID, origin or profile versions disagree with committed turn")
    if bool(added) != bool(job_id):
        issues.append("persisted jobs and terminal job reference disagree")
    return issues


def check_turn(expected, before, after, events, run, state, revisions, score, seen_questions):
    issues = []

    def check(ok, issue):
        if not ok:
            issues.append(issue)
        return bool(ok)

    result = run["result"]
    profile_versions = after[SCOPES[0]]["versions"]
    previous_versions = before[SCOPES[0]]["versions"]
    actual = scoped_changes(before, after)
    mutated = previous_versions != profile_versions
    score.extraction(expected, actual, mutated or bool(actual))
    labels = {(item.get("scope", SCOPES[0]), item["field"]): item for item in expected["changes"]}
    check(actual.keys() == labels.keys(),
          f"changed fields {sorted(actual)}; expected {sorted(labels)}")
    for key in labels.keys() & actual.keys():
        item = labels[key]
        observed_label = label({"field": key[1], **actual[key]})
        check(observed_label == label(item),
              f"{key} state/value {observed_label!r}; expected {label(item)!r}")
        if score.mode == "live":
            check(strength_matches(item, actual[key]["strength"]), f"{key} strength mismatch")

    new_notes = []
    for scope in SCOPES:
        old, new = (snapshot[scope]["profile"]["unresolved_notes"] for snapshot in (before, after))
        new_notes.extend((scope, note) for note in new if note not in old)
    notes = note_labels(expected)
    check(note_changes_match(expected, new_notes), "unresolved notes differ in count, meaning or scope")

    receipts = result["receipts"]
    violations = score.fixture_strength_violations(actual, receipts)
    check(not violations, f"fixture assigned non-null strength in {sorted(violations)}")
    receipt_ids = [receipt["operation_id"] for receipt in receipts]
    event_receipts = [event["receipt"] for event in events if event["type"] == "profile.updated"]
    success_ids = {receipt["operation_id"] for receipt in receipts if receipt["status"] == "SUCCESS"}
    error = result.get("error")
    completed = check(
        run["status"] == "COMPLETED",
        f"run ended {run['status']}" + (f" ({error})" if error else ""),
    )
    # F02 is asynchronous. Only its report can advance after the terminal chat event.
    terminal_result = events[-1].get("result", {})
    check(same_chat_outcome(terminal_result, result)
          and result["versions"] == profile_versions,
          "terminal event, persisted run and profile versions disagree")
    check(len(receipt_ids) == len(set(receipt_ids))
          and set(receipt_ids) == set(result["committed_operation_ids"])
          and sorted(event_receipts, key=lambda item: item["operation_id"])
          == sorted(receipts, key=lambda item: item["operation_id"]), "receipt event mismatch")
    response_start = next((event["sequence"] for event in events
                           if event["type"] in TERMINAL | {"message.delta"}), None)
    check(response_start is not None and all(event["sequence"] < response_start for event in events
          if event["type"] == "profile.updated"), "response text arrived before its receipt")
    revision_ids = {revision["operation_id"] for revision in revisions
                    if revision["version"] > previous_versions[revision["scope"].lower()]}
    check(success_ids == revision_ids, "successful receipt and database revisions disagree")
    check(sum(profile_versions[key] - previous_versions[key] for key in profile_versions)
          == len(success_ids), "profile version increments and successful receipts disagree")
    default_commits = len({item.get("scope", SCOPES[0]) for item in expected["changes"]}
                          | {note["scope"] for note in notes})
    check(len(success_ids) == expected.get("commits", default_commits),
          f"successful receipts {len(success_ids)}; expected {expected.get('commits', default_commits)}")
    if expected.get("no_receipts"):
        check(not receipts, "unexpected update receipt")
    text = result["text"]
    if not success_ids:
        confirmed = re.search(r"\bđã (?:lưu|ghi vào hồ sơ|cập nhật)\b", text, re.IGNORECASE)
        score.rate("false_save_confirmation", confirmed)
        check(not confirmed, "save confirmation without successful receipt")

    usage = run["counters"]
    score.usage.append(usage)
    score.rate("fallbacks", usage["fallback"])
    budget_ok = all(0 <= usage.get(key, limit + 1) <= limit for key, limit in BUDGETS.items())
    score.rate("budget_violations", not check(budget_ok, "runtime budget exceeded"))
    if not completed:
        return issues
    if "search_state" in expected:
        check(search_state_matches(expected["search_state"], state, result),
              f"expected {expected['search_state']}, pending={bool(state.get('pending_search'))}, "
              f"job={bool(result.get('research'))}, handoff={result.get('handoff_requested')}")
    pending = state["pending_questions"]
    fields = [item["field"] for item in pending]
    structural_ok = (text.count("?") == len(pending) <= 2 and state["consecutive_question_turns"] <= 3
                     and (not pending or state["mode"] == "ACTIVE"))
    score.rate("structural_question_violations",
               not check(structural_ok, "structural question budget/integrity violation"))
    current_questions = {(state["episode_id"], field) for field in fields}
    score.rate("repeated_question_turns", bool(current_questions & seen_questions))
    seen_questions.update(current_questions)
    if {"questions", "forbidden_questions", "allowed_questions"} & expected.keys():
        questions_ok = ("questions" not in expected or set(fields) == set(expected["questions"]))
        questions_ok = questions_ok and not set(fields).intersection(expected.get("forbidden_questions", []))
        questions_ok = questions_ok and set(fields) <= set(expected.get("allowed_questions", fields))
        score.rate("labeled_question_mismatches",
                   not check(questions_ok, f"unexpected question fields {fields}"))
    if any(key in expected for key in ("mode", "stop_reason", "handoff")):
        observed = {"mode": state["mode"], "stop_reason": state["stop_reason"],
                    "handoff": result["handoff_requested"]}
        matches = all(observed[key] == expected[key] for key in observed.keys() & expected.keys())
        score.rate("stop_decisions", check(matches, f"mode/reason/handoff mismatch: {observed}"))
    for key in ("deferred_fields", "skipped_fields"):
        if key in expected:
            check(set(expected[key]) <= set(state[key]), f"{key} mismatch")
    if "unresolved" in expected:
        check(set(expected["unresolved"]) <= set(result["unresolved_fields"]),
              "handoff lost unresolved fields")
    for fragment in expected.get("reply_terms", []):
        check(normalized(fragment) in normalized(text), f"missing reply term {fragment!r}")
    return issues


def history(api, search_id):
    return api.json(f"/preferences/revisions?search_id={search_id}")["revisions"]


def research_history(api, search_id):
    jobs, cursor = {}, None
    while True:
        query = {"search_id": search_id}
        if cursor:
            query["before"] = cursor
        page = api.json("/research/jobs?" + urlencode(query))
        for job in page["jobs"]:
            jobs[job["id"]] = job
        cursor = page["next"]
        if not cursor:
            return jobs


def evaluate_case(api, case, score):
    thread = api.json("/conversations", "POST", {"title": f"F01 eval {case['id']}"})
    search_id = thread["search_id"]
    initial = api.scoped(search_id)
    persistent = initial["PERSISTENT"]
    baseline = persistent["versions"]["persistent"]
    if persistent["profile"]["items"] or persistent["profile"]["unresolved_notes"]:
        raise ValueError("Evaluation requires an empty persistent profile on the local demo account")
    before, failures, seen_questions, own_operations = initial, [], set(), set()
    try:
        if "seed" in case:
            operation_id = str(uuid4())
            own_operations.add(operation_id)
            seed = api.json(f"/preferences?search_id={search_id}", "PATCH", {
                **case["seed"], "operation_id": operation_id,
                "expected_versions": before[SCOPES[0]]["versions"],
            })
            if seed["status"] != "SUCCESS":
                raise ValueError(f"Fixture seed returned {seed['status']}")
            before = api.scoped(search_id)
        jobs_before = research_history(api, search_id)
        useful_core, skipped = None, False
        for i, expected in enumerate(case["turns"], 1):
            events, run = api.turn(thread["id"], expected["text"])
            own_operations.update(run["result"]["committed_operation_ids"])
            after = api.scoped(search_id)
            state = api.json(f"/conversations/{thread['id']}")["state"]
            failures.extend(f"turn {i}: {issue}" for issue in check_turn(
                expected, before, after, events, run, state, history(api, search_id), score,
                seen_questions,
            ))
            jobs_after = research_history(api, search_id)
            failures.extend(f"turn {i}: {issue}" for issue in search_job_issues(
                expected, run["result"], jobs_before, jobs_after
            ))
            jobs_before = jobs_after
            if run["status"] != "COMPLETED":
                break
            effective = api.json(f"/preferences?search_id={search_id}")["profile"]["items"]
            if useful_core is None and all(
                any(effective.get(field, {}).get("state") == "KNOWN" for field in group)
                for group in (("location.area", "location.anchor"), ("budget.target", "budget.max"), ("property_type",))
            ):
                useful_core = i
            skipped = skipped or bool(state["skipped_fields"])
            before = after
        score.rate("dialogues_with_skip", skipped)
        score.rate("dialogues_with_useful_core", useful_core is not None)
        if useful_core is not None:
            score.core_turns.append(useful_core)
    finally:
        current = api.json(f"/preferences?search_id={search_id}&scope=PERSISTENT")
        if current["versions"]["persistent"] > baseline:
            revisions = [row for row in history(api, search_id)
                         if row["scope"] == "PERSISTENT" and row["version"] > baseline]
            observed_versions = {row["version"] for row in revisions}
            new_versions = set(range(baseline + 1, current["versions"]["persistent"] + 1))
            if observed_versions != new_versions or any(
                row["operation_id"] not in own_operations for row in revisions
            ):
                raise ValueError("Unexpected persistent revision; automatic restoration stopped")
            revision = min(revisions, key=lambda row: row["version"])
            restored = api.json(f"/preferences:restore?search_id={search_id}", "POST", {
                "revision_id": revision["id"], "operation_id": str(uuid4()),
                "expected_versions": current["versions"],
            })
            if restored["status"] != "SUCCESS":
                raise ValueError(f"Persistent profile restoration returned {restored['status']}")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3030/api/v1")
    parser.add_argument("--mode", choices=("fixture", "live"), default="fixture")
    parser.add_argument("--split", choices=("dev", "holdout", "all"), default="holdout")
    parser.add_argument("--limit", type=int, help="maximum number of matching dialogues to run")
    parser.add_argument("--case", action="append", help="dialogue ID to run; repeat for multiple cases")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--timeout", type=float, default=25)
    parser.add_argument("--account", choices=("an", "binh"), default="binh")
    args = parser.parse_args()
    target = urlsplit(args.url)
    if target.scheme not in {"http", "https"} or target.hostname not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("Evaluation uses a loopback URL with a local synthetic demo account")
    if (args.limit is not None and args.limit < 1) or args.timeout <= 0:
        parser.error("limit and timeout must be positive")
    all_cases = read_cases()
    cases = [case for case in all_cases if "turns" in case]
    if args.case and set(args.case) - {case["id"] for case in cases}:
        parser.error("Unknown dialogue in --case")
    selected = [case for case in cases if args.split in ("all", case["split"])
                and (not args.case or case["id"] in args.case)][:args.limit]
    if not selected:
        parser.error("No dialogues match this selection")
    external = [case["id"] for case in all_cases if "turns" not in case]
    if args.validate_only:
        print(json.dumps({"dialogues": len(cases), "turns": sum(len(case["turns"]) for case in cases),
                          "splits": Counter(case["split"] for case in cases),
                          "selected": len(selected), "external_scenarios": external}, indent=2))
        return 0
    api = LocalApi(args.url, args.timeout)
    score, results = Score(args.mode), []
    started = perf_counter()
    try:
        api.json("/auth/login", "POST", {
            "account": args.account, "password": os.getenv("DEMO_PASSWORD", "homematch-demo"),
        })
        mode = api.json("/auth/session")["model_mode"]
        if mode != args.mode:
            raise ValueError(f"Server model mode {mode!r} differs from requested {args.mode!r}")
        for case in selected:
            issues = evaluate_case(api, case, score)
            results.append({"id": case["id"], "issues": issues})
    except (OSError, KeyError, ValueError) as error:
        print(f"Evaluation stopped after {len(results)} completed dialogues: {error}", file=sys.stderr)
        return 2
    issues = [result for result in results if result["issues"]]
    print(json.dumps({
        "mode": mode, "split": args.split, "sample": len(results), "failed": len(issues),
        "turn_sample": len(score.usage), "wall_seconds": round(perf_counter() - started, 2),
        "external_scenarios_not_run": external, "metrics": score.report(), "failures": issues,
    }, ensure_ascii=False, indent=2))
    return int(bool(issues))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
