"""Persist source jobs independently of conversation runs."""

import time
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_research_jobs"
down_revision = "0003_memory_provider"
branch_labels = None
depends_on = None


def upgrade():
    document = sa.JSON().with_variant(JSONB(), "postgresql")
    jobs = op.create_table(
        "research_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(60), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("search_id", sa.String(36), sa.ForeignKey("search_contexts.id"), nullable=False),
        sa.Column("run_id", sa.String(36), sa.ForeignKey("agent_runs.id"), unique=True),
        sa.Column(
            "snapshot_id", sa.String(36), sa.ForeignKey("profile_snapshots.id"), nullable=False
        ),
        sa.Column("versions", document, nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("inputs", document, nullable=False),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("deadline", sa.Float(), nullable=False),
        sa.Column("lease", sa.String(36)),
        sa.Column("lease_until", sa.Float()),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("report", document, nullable=False),
        sa.Column("expires_at", sa.Float()),
        sa.UniqueConstraint("owner_id", "request_id"),
    )
    op.create_index("ix_research_queue", "research_jobs", ["status", "created_at"])
    op.create_index("ix_research_history", "research_jobs", ["search_id", "created_at"])
    op.create_index("ix_research_jobs_expires_at", "research_jobs", ["expires_at"])
    db = op.get_bind()
    runs = sa.table(
        "agent_runs",
        sa.column("id"),
        sa.column("owner_id"),
        sa.column("created_at"),
        sa.column("result", document),
    )
    snapshots = sa.table(
        "profile_snapshots", sa.column("id"), sa.column("owner_id"), sa.column("search_id")
    )
    now = time.time()
    # Old source payloads lived only in Run.result; the SSE completion event held the queued receipt.
    for run in db.execute(
        sa.select(runs).where(runs.c.result["research"]["status"].as_string().is_not(None))
    ).mappings():
        result = dict(run["result"])
        report = dict(result.pop("research"))
        snapshot_id = result.get("profile_snapshot_ref")
        search_id = db.scalar(
            sa.select(snapshots.c.search_id).where(
                snapshots.c.id == snapshot_id, snapshots.c.owner_id == run["owner_id"]
            )
        )
        if search_id:
            status = report.pop("status")
            deadline = run["created_at"] + 120
            expires = None
            if report.get("checked_at"):
                expires = min(now, datetime.fromisoformat(report["checked_at"]).timestamp()) + 86400
            if status in {"QUEUED", "READING"}:
                status = "QUEUED" if deadline > now else "FAILED"
                report = {}
            elif report and (expires is None or expires <= now):
                status, expires, report = "EXPIRED", None, {}
            db.execute(
                jobs.insert().values(
                    id=run["id"],
                    run_id=run["id"],
                    owner_id=run["owner_id"],
                    search_id=search_id,
                    snapshot_id=snapshot_id,
                    versions=result["versions"],
                    request_id=run["id"],
                    fingerprint=run["id"],
                    inputs={},
                    origin="CHAT",
                    status=status,
                    created_at=run["created_at"],
                    deadline=deadline,
                    attempts=0,
                    report=report,
                    expires_at=expires,
                )
            )
            result["research_job_id"] = run["id"]
        db.execute(runs.update().where(runs.c.id == run["id"]).values(result=result))


def downgrade():
    db = op.get_bind()
    metadata = sa.MetaData()
    runs = sa.Table("agent_runs", metadata, autoload_with=db)
    jobs = sa.Table("research_jobs", metadata, autoload_with=db)
    for job in db.execute(sa.select(jobs).where(jobs.c.run_id.is_not(None))).mappings():
        result = dict(db.scalar(sa.select(runs.c.result).where(runs.c.id == job["run_id"])))
        result.pop("research_job_id", None)
        if job["status"] in {"QUEUED", "READING"}:
            report = {"status": "QUEUED"}
        elif (
            job["status"] in {"CANCELLED", "EXPIRED"}
            or (job["expires_at"] or float("inf")) <= time.time()
        ):
            report = {"status": "FAILED"}
        else:
            report = {**job["report"], "status": job["status"]}
        db.execute(
            runs.update()
            .where(runs.c.id == job["run_id"])
            .values(result={**result, "research": report})
        )
    op.drop_table("research_jobs")
