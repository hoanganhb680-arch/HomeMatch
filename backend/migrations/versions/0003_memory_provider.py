"""Bind legacy memory references without transferring consent to a new provider."""

import sqlalchemy as sa
from alembic import op

revision = "0003_memory_provider"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("privacy_settings", sa.Column("memory_provider", sa.String(16), nullable=True))
    db = op.get_bind()
    # Graphiti generated hm_<uuid hex>. The Cloud SDK returned user UUIDs.
    db.execute(
        sa.text("""
        UPDATE privacy_settings SET memory_provider = CASE
          WHEN substr(zep_user_id, 1, 3) = 'hm_' THEN 'graphiti' ELSE 'zep' END
        WHERE zep_user_id IS NOT NULL
    """)
    )
    # Without a durable remote mapping we cannot attribute the old opt-in or queued
    # message to either backend. The environment at upgrade time is not evidence.
    db.execute(
        sa.text("""
        UPDATE privacy_settings SET memory_enabled = false, consent_revision = consent_revision + 1
        WHERE zep_user_id IS NULL AND memory_enabled
    """)
    )
    db.execute(
        sa.text("""
        UPDATE outbox_events SET state = 'CANCELLED', payload = '{}'
        WHERE kind = 'ZEP_INGEST' AND state = 'QUEUED' AND EXISTS (
          SELECT 1 FROM privacy_settings p WHERE p.owner_id = outbox_events.owner_id
          AND p.zep_user_id IS NULL
        )
    """)
    )
    # Unknown dispatch outcomes must never be replayed or treated as deleted. Keep
    # their operation/task IDs for an operator, and block a new opt-in until reconciled.
    db.execute(
        sa.text("""
        UPDATE privacy_settings SET memory_provider = 'unresolved'
        WHERE zep_user_id IS NULL AND EXISTS (
          SELECT 1 FROM outbox_events e WHERE e.owner_id = privacy_settings.owner_id
          AND e.kind = 'ZEP_INGEST' AND e.state IN ('DISPATCHING','ACCEPTED','UNKNOWN')
        )
    """)
    )

    privacy = sa.table(
        "privacy_settings",
        sa.column("owner_id", sa.String()),
        sa.column("memory_provider", sa.String()),
        sa.column("deletion", sa.JSON()),
    )
    for owner, deletion in db.execute(
        sa.select(privacy.c.owner_id, privacy.c.deletion).where(
            privacy.c.memory_provider == "unresolved"
        )
    ):
        if deletion.get("status") in {"WAITING", "SUBMITTING", "DELETING"}:
            db.execute(
                privacy.update()
                .where(privacy.c.owner_id == owner)
                .values(deletion={**deletion, "status": "NEEDS_RECONCILIATION"})
            )
    events = sa.table(
        "outbox_events",
        sa.column("id", sa.Integer()),
        sa.column("owner_id", sa.String()),
        sa.column("kind", sa.String()),
        sa.column("state", sa.String()),
        sa.column("payload", sa.JSON()),
    )
    for event_id, payload in db.execute(
        sa.select(events.c.id, events.c.payload).where(
            events.c.kind == "ZEP_INGEST",
            events.c.state == "DISPATCHING",
            events.c.owner_id.in_(
                sa.select(privacy.c.owner_id).where(privacy.c.memory_provider == "unresolved")
            ),
        )
    ):
        db.execute(
            events.update()
            .where(events.c.id == event_id)
            .values(state="UNKNOWN", payload={k: v for k, v in payload.items() if k != "messages"})
        )


def downgrade():
    op.drop_column("privacy_settings", "memory_provider")
