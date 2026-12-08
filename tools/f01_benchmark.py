"""Measure F01 HTTP/SSE on an isolated local fixture or configured live instance."""

import argparse
import asyncio
import json
import math
import os
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx


def percentiles(values):
    ordered = sorted(values)
    if not ordered:
        return {"n": 0, "p50": None, "p95": None}

    def percentile(fraction):
        return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 2)

    return {"n": len(ordered), "p50": percentile(0.5), "p95": percentile(0.95)}


async def measure(client, thread, *, update, baseline, expected_strength):
    metrics = {"update": update}
    text = "Ngân sách tối đa 4 triệu" if update else "Xin chào"
    event_name = None
    tool_begin = None
    run_id = None
    terminal = None
    try:
        start = time.perf_counter()
        async with client.stream(
            "POST",
            "/v1/conversations/" + thread["id"] + "/messages:stream",
            json={"request_id": str(uuid4()), "content": text},
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:])
                run_id = event["run_id"]
                elapsed = (time.perf_counter() - start) * 1000
                if event_name == "run.accepted":
                    metrics["accepted_ms"] = elapsed
                if event_name == "tool.started" and event.get("name") == "update_preferences":
                    tool_begin = event["timestamp"]
                if (
                    event_name == "tool.finished"
                    and event.get("name") == "update_preferences"
                    and tool_begin
                ):
                    metrics["mcp_commit_ms"] = (event["timestamp"] - tool_begin) * 1000
                if event_name == "message.delta" and event.get("text", "").strip():
                    metrics.setdefault("useful_text_ms", elapsed)
                if event_name in ("message.completed", "run.failed", "run.cancelled"):
                    terminal = event_name
                    metrics["finished_ms"] = elapsed
        if not run_id:
            raise RuntimeError("missing run")
        status = (await client.get("/v1/runs/" + run_id)).raise_for_status().json()
        counter = status["counters"]
        metrics["counters"] = counter
        if bool(counter.get("get_preferences")) != baseline:
            metrics["mode_mismatch"] = True
        metrics["terminal"] = terminal
        metrics["timed_out"] = status["result"].get("error") == "DEADLINE"
        read = time.perf_counter()
        snapshot = (
            (await client.get("/v1/preferences", params={"search_id": thread["search_id"]}))
            .raise_for_status()
            .json()
        )
        metrics["profile_ms"] = (time.perf_counter() - read) * 1000
        items = snapshot["profile"]["items"]
        metrics["correct"] = (
            items.get("budget.max", {}).get("value") == 4_000_000
            and items["budget.max"].get("strength") == expected_strength
            if update
            else snapshot["versions"]["current_search"] == 0
        )
    except (httpx.HTTPError, ValueError, KeyError, RuntimeError) as error:
        metrics["error"] = type(error).__name__
    return metrics


async def main(options):
    expected_mode = "live" if options.live else "fixture"
    host = urlparse(options.base_url)
    if host.scheme not in ("http", "https") or host.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):
        raise SystemExit("Use an isolated localhost HomeMatch instance.")
    if options.samples < 100 or options.samples % 12:
        raise SystemExit("Sample count must be at least 100 and divisible by 12.")
    counts = options.samples // 12
    baseline = options.path == "baseline"
    async with httpx.AsyncClient(base_url=options.base_url, timeout=20) as shared:
        response = await shared.post(
            "/v1/auth/login",
            json={
                "account": options.account,
                "password": os.getenv("DEMO_PASSWORD", "homematch-demo"),
            },
        )
        response.raise_for_status()
        mode = (await shared.get("/v1/auth/session")).raise_for_status().json()["model_mode"]
        if mode != expected_mode:
            raise SystemExit(f"Expected model mode {expected_mode!r}, got {mode!r}.")

        groups = []
        for concurrent in (1, 5, 10):
            for fresh in (False, True):
                sem = asyncio.Semaphore(concurrent)
                # Create independent search/thread fixtures before timing each workload.
                threads = []
                for _ in range(counts * 2):
                    response = await shared.post(
                        "/v1/conversations", json={"title": "F01 benchmark"}
                    )
                    threads.append(response.raise_for_status().json())

                async def run(thread, update, limiter=sem, fresh_connection=fresh):
                    async with limiter:
                        if not fresh_connection:
                            return await measure(
                                shared,
                                thread,
                                update=update,
                                baseline=baseline,
                                expected_strength="HARD" if options.live else None,
                            )
                        async with httpx.AsyncClient(
                            base_url=options.base_url,
                            cookies=shared.cookies,
                            timeout=20,
                        ) as connection:
                            return await measure(
                                connection,
                                thread,
                                update=update,
                                baseline=baseline,
                                expected_strength="HARD" if options.live else None,
                            )

                samples = await asyncio.gather(
                    *(run(thread, index % 2 == 1) for index, thread in enumerate(threads))
                )
                groups.append(
                    {
                        "concurrency": concurrent,
                        "connection": "fresh" if fresh else "reused",
                        "samples": samples,
                    }
                )
        all_rows = [row for group in groups for row in group["samples"]]
        if any(row.get("mode_mismatch") for row in all_rows):
            raise SystemExit("Run counters do not match the requested benchmark path.")
        errors = sum(row.get("terminal") != "message.completed" for row in all_rows)
        summary = {
            metric: percentiles([row[metric] for row in all_rows if metric in row])
            for metric in (
                "accepted_ms",
                "useful_text_ms",
                "profile_ms",
                "mcp_commit_ms",
            )
        }
        for kind, expected in (("ordinary", False), ("update", True)):
            summary[kind + "_finished_ms"] = percentiles(
                [
                    row["finished_ms"]
                    for row in all_rows
                    if row["update"] == expected and "finished_ms" in row
                ]
            )
        counters = [row["counters"] for row in all_rows if "counters" in row]
        summary["queue_delay_ms"] = percentiles([row.get("queue_delay_ms", 0) for row in counters])
        summary.update(
            {
                "sample_count": len(all_rows),
                "errors": errors,
                "timeouts": sum(bool(row.get("timed_out")) for row in all_rows),
                "correct_profiles": sum(bool(row.get("correct")) for row in all_rows),
                "fallbacks": sum(bool(row.get("fallback")) for row in counters),
                "total_counters": {
                    key: sum(row.get(key, 0) for row in counters)
                    for key in (
                        "model_http_attempts",
                        "model_decisions",
                        "logical_tool_calls",
                        "tool_http_attempts",
                        "input_tokens",
                        "output_tokens",
                        "envelope_errors",
                    )
                },
            }
        )
        result = {
            "path": options.path,
            "model_mode": mode,
            "summary": summary,
            "groups": groups,
        }
        if options.output:
            options.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
        return int(errors > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:3030/api")
    parser.add_argument("--path", choices=("baseline", "optimized"), required=True)
    parser.add_argument("--account", choices=("an", "binh"), default="an")
    parser.add_argument("--samples", type=int, default=120)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    raise SystemExit(asyncio.run(main(parser.parse_args())))
