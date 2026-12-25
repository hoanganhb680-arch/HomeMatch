"""Re-evaluate individual, still-authorized observations. Never replay a ranking."""

import time
from collections import Counter

from pydantic import ValidationError

from .domain import open_conditions
from .listing_evidence import Lead
from .preferences import fingerprint
from .research_matching import assess_leads
from .research_plan import compile_search
from .research_runtime import evidence_version
from .research_web import publisher_url


def eligible_report(job, now: float) -> bool:
    return bool(
        job.status == "COMPLETED"
        and job.expires_at
        and job.expires_at > now
        and job.report.get("schema_version") == 2
        and job.report.get("evidence_policy") == evidence_version()
        and (job.report.get("leads") or job.report.get("uncertain"))
        and reusable(job, now)
    )


def publication_key(row: Lead):
    # Only the two attributed public readers. No reassessment of private
    # inventory, a locator hit, or merged observations spanning publications.
    if row.physical_unit or row.range_card or set(row.publication_urls) - {row.url}:
        return None
    if row.source == "Trọ Hà Nội" and publisher_url(row.url) == row.url:
        publication = row.url
    elif (
        row.source == "eno.vn"
        and row.publication_id
        and row.url.startswith("https://eno.vn/listings/")
    ):
        publication = row.publication_id
    else:
        return None
    if bool(row.room_code) != bool(row.offer_id):
        return None
    return (row.source, publication, row.room_code)


def observations(job):
    return [*job.report["leads"], *job.report.get("uncertain", [])]


def reusable(job, now, ttl=None):
    try:
        candidates = [Lead.model_validate(v) for v in observations(job)]
    except (KeyError, TypeError, ValidationError):
        return []
    keys = Counter(map(publication_key, candidates))
    return [
        row
        for row in candidates
        if (key := publication_key(row))
        and keys[key] == 1
        and row.observed_at
        and row.observed_at.tzinfo
        and row.observed_at.timestamp() <= now
        and (ttl is None or now < row.observed_at.timestamp() + ttl)
    ]


def reassess(job, snapshot, profile, ttl: int):
    now = time.time()
    if (
        not eligible_report(job, now)
        or not snapshot
        or (
            snapshot.owner_id != job.owner_id
            or snapshot.search_id != job.search_id
            or snapshot.document["versions"] != job.versions
        )
    ):
        return None
    previous = compile_search(snapshot.document, job.origin, job.inputs)
    if job.report.get("input_digest") != fingerprint(previous.document):
        return None
    current = compile_search(profile, "CHAT", {})
    rows = reusable(job, now, ttl)
    if not rows:
        return None
    expiry = min(job.expires_at, *(row.observed_at.timestamp() + ttl for row in rows))
    # Discard all old verdicts and gaps. Compare with the saved profile only.
    assessments = assess_leads(rows, current.document, current.area, strict_region=True)
    if expiry <= time.time():
        return None
    return {
        "source_job_id": job.id,
        "source_versions": job.versions,
        "versions": profile["versions"],
        "expires_at": expiry,
        "same_inputs": previous == current,
        "skipped": len(observations(job)) - len(rows),
        "conditions": open_conditions(current.document),
        "assessments": assessments,
    }
