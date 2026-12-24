import hashlib
import json
import time
from copy import deepcopy
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from .db import (
    Message,
    Outbox,
    Profile,
    Receipt,
    Revision,
    Run,
    Search,
    Thread,
    lock_account,
    utcnow,
)
from .domain import (
    Mutation,
    RelativeBaseMismatch,
    Scope,
    Versions,
    apply_mutation,
    has_chat_evidence,
    merge_profiles,
    validate_related_fields,
)

Status = Literal[
    "SUCCESS",
    "NO_CHANGE",
    "INVALID_INPUT",
    "NEEDS_CLARIFICATION",
    "VERSION_CONFLICT",
    "FORBIDDEN",
    "SERVICE_UNAVAILABLE",
    "UNKNOWN_OUTCOME",
]


class Result(BaseModel):
    status: Status
    operation_id: str | None = None
    versions: dict[str, int] | None = None
    committed_changes: list[dict] = Field(default_factory=list)
    snapshot: dict | None = None
    detail: str | None = None


class RestorePreview(BaseModel):
    scope: Scope
    versions: Versions
    changes: list[dict]
    effective_changes: list[dict]


@dataclass(frozen=True)
class WriteContext:
    owner_id: str
    search_id: str
    run_id: str | None = None
    message_id: str | None = None


def fingerprint(value) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def blank() -> dict:
    return {"schema_version": 1, "items": {}, "unresolved_notes": []}


def scope_diff(before: dict, after: dict, scope: str) -> list[dict]:
    old, new = before["items"], after["items"]
    changes = [
        {"scope": scope, "field": key, "old": old.get(key), "new": new.get(key)}
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
    ]
    if before["unresolved_notes"] != after["unresolved_notes"]:
        changes.append(
            {
                "scope": scope,
                "field": "unresolved_notes",
                "old": before["unresolved_notes"],
                "new": after["unresolved_notes"],
            }
        )
    return changes


class PreferenceService:
    def __init__(self, sessions):
        self.sessions = sessions

    def owned_search(self, db, owner: str, search_id: str) -> Search | None:
        return db.scalar(select(Search).where(Search.id == search_id, Search.owner_id == owner))

    def rows(self, db, owner: str, search_id: str) -> dict[str, Profile]:
        profiles = db.scalars(
            select(Profile).where(
                Profile.owner_id == owner,
                or_(Profile.scope == "PERSISTENT", Profile.search_id == search_id),
            )
        )
        return {profile.scope: profile for profile in profiles}

    def snapshot(self, profiles: dict[str, Profile], scope: str = "EFFECTIVE") -> dict:
        persistent = profiles.get("PERSISTENT")
        current = profiles.get("CURRENT_SEARCH")
        baseline = persistent.document if persistent else blank()
        overrides = current.document if current else blank()
        document = {"PERSISTENT": baseline, "CURRENT_SEARCH": overrides}.get(scope)
        return {
            "scope": scope,
            "versions": {
                "persistent": persistent.version if persistent else 0,
                "current_search": current.version if current else 0,
            },
            "profile": merge_profiles(baseline, overrides) if document is None else document,
        }

    def read(self, owner: str, search_id: str, scope: str = "EFFECTIVE") -> dict | None:
        with self.sessions() as db:
            if self.owned_search(db, owner, search_id):
                return self.snapshot(self.rows(db, owner, search_id), scope)
        return None

    def update(
        self,
        owner: str,
        search_id: str,
        mutation: Mutation,
        *,
        run_id: str | None = None,
        message_id: str | None = None,
    ) -> Result:
        context = WriteContext(owner, search_id, run_id, message_id)
        scope, operation_id = mutation.scope.value, str(mutation.operation_id)
        body = mutation.model_dump(mode="json")
        # Preserve operation fingerprints from before ordered alternatives.
        for operation in body["operations"]:
            if operation.get("option_order") is None:
                operation.pop("option_order", None)
        for item in body["operations"] + body["unresolved_notes"]:
            if item["scope_evidence"] is None:
                # An omitted optional quote keeps the pre-upgrade receipt fingerprint.
                item.pop("scope_evidence")
        for note in body["unresolved_notes"]:
            if note["strength"] is None:
                note.pop(
                    "strength"
                )  # Preserve receipts created before note strength was supported.
        payload = fingerprint({"type": "update", "search_id": search_id, "mutation": body})
        with self.sessions.begin() as db:
            early, profiles, snapshot = self.prepare(
                db, context, operation_id, payload, mutation.expected_versions.model_dump()
            )
            if early is not None:
                return early
            evidence = self.evidence(db, context, mutation)
            if evidence is None:
                return Result(
                    status="INVALID_INPUT",
                    operation_id=operation_id,
                    detail="Thiếu căn cứ trong tin nhắn người dùng.",
                )

            before = profiles[scope].document if scope in profiles else blank()
            base = profiles.get("PERSISTENT")
            try:
                after = apply_mutation(
                    before,
                    mutation,
                    source="USER_MESSAGE" if run_id else "FORM_EDIT",
                    evidence_ref=evidence,
                    updated_at=utcnow(),
                    base_document=base.document if base and scope == "CURRENT_SEARCH" else None,
                )
            except RelativeBaseMismatch as error:
                return Result(
                    status="NEEDS_CLARIFICATION", operation_id=operation_id, detail=str(error)
                )
            except ValueError as error:
                return Result(status="INVALID_INPUT", operation_id=operation_id, detail=str(error))
            return self.commit(
                db, context, profiles, snapshot, scope, operation_id, payload, before, after
            )

    def prepare(self, db, context, operation_id, payload, expected):
        owner, search_id = context.owner_id, context.search_id
        if lock_account(db, owner) is None or self.owned_search(db, owner, search_id) is None:
            return Result(status="FORBIDDEN", operation_id=operation_id), None, None
        old = db.get(Receipt, (owner, operation_id))
        if old:
            if old.fingerprint != payload or old.run_id != context.run_id:
                return (
                    Result(
                        status="INVALID_INPUT",
                        operation_id=operation_id,
                        detail="Mã thao tác đã được sử dụng.",
                    ),
                    None,
                    None,
                )
            return Result.model_validate(old.result), None, None
        if context.run_id:
            run = db.get(Run, context.run_id)
            thread = db.get(Thread, run.thread_id) if run else None
            if not run or not thread or run.owner_id != owner or thread.search_id != search_id:
                return Result(status="FORBIDDEN", operation_id=operation_id), None, None
            if run.cancelled or run.status != "RUNNING" or time.time() >= run.deadline:
                return (
                    Result(
                        status="SERVICE_UNAVAILABLE",
                        operation_id=operation_id,
                        detail="Lượt chat đã dừng hoặc hết thời gian.",
                    ),
                    None,
                    None,
                )
        profiles = self.rows(db, owner, search_id)
        current = self.snapshot(profiles)
        if expected != current["versions"]:
            return (
                Result(
                    status="VERSION_CONFLICT",
                    operation_id=operation_id,
                    versions=current["versions"],
                    snapshot=current,
                ),
                None,
                None,
            )
        return None, profiles, current

    def evidence(self, db, context, mutation) -> str | None:
        if not context.run_id:
            return f"form:{mutation.operation_id}"
        message = db.get(Message, context.message_id)
        if not message or message.run_id != context.run_id or message.role != "user":
            return None
        items = (*mutation.operations, *mutation.unresolved_notes)
        if not items or not all(
            has_chat_evidence(message.text, mutation.scope, item) for item in items
        ):
            return None
        return message.id

    def commit(self, db, context, profiles, snapshot, scope, operation_id, payload, before, after):
        changes = scope_diff(before, after, scope)
        changed_fields = {change["field"] for change in changes}
        if changes:
            try:
                if scope == "PERSISTENT":
                    searches = db.scalars(
                        select(Profile).where(
                            Profile.owner_id == context.owner_id, Profile.scope == "CURRENT_SEARCH"
                        )
                    )
                    for overrides in searches:
                        validate_related_fields(
                            merge_profiles(after, overrides.document)["items"], changed_fields
                        )
                else:
                    persistent = profiles.get("PERSISTENT")
                    base = persistent.document if persistent else blank()
                    validate_related_fields(merge_profiles(base, after)["items"], changed_fields)
            except ValueError:
                return Result(
                    status="NEEDS_CLARIFICATION",
                    operation_id=operation_id,
                    detail="Thay đổi mâu thuẫn với tiêu chí đang dùng trong một đợt tìm nhà.",
                )
        if changes:
            profile = profiles.get(scope)
            if profile is None:
                persistent = scope == "PERSISTENT"
                profile = Profile(
                    owner_id=context.owner_id,
                    scope=scope,
                    scope_key="default" if persistent else context.search_id,
                    search_id=None if persistent else context.search_id,
                    document=before,
                    version=0,
                )
                db.add(profile)
                db.flush()
                profiles[scope] = profile
            previous_version = profile.version
            profile.document = after
            profile.version += 1
            db.add(
                Revision(
                    profile_id=profile.id,
                    version=profile.version,
                    previous_version=previous_version,
                    before=before,
                    after=after,
                    changes=changes,
                    operation_id=operation_id,
                )
            )
            feedback = [
                c
                for c in changes
                if c["field"] == "priorities"
                or (
                    c["field"] != "unresolved_notes"
                    and (c.get("old") or {}).get("option_order")
                    != (c.get("new") or {}).get("option_order")
                )
            ]
            if feedback:
                db.add(
                    Outbox(
                        owner_id=context.owner_id,
                        kind="PRIORITY_FEEDBACK",
                        state="RECORDED",
                        payload={
                            "operation_id": operation_id,
                            "scope": scope,
                            "version": profile.version,
                            "changes": feedback,
                        },
                    )
                )
            snapshot = self.snapshot(profiles)
        result = Result(
            status="SUCCESS" if changes else "NO_CHANGE",
            operation_id=operation_id,
            versions=snapshot["versions"],
            committed_changes=changes,
            snapshot=snapshot,
        )
        db.add(
            Receipt(
                owner_id=context.owner_id,
                run_id=context.run_id,
                operation_id=operation_id,
                fingerprint=payload,
                result=result.model_dump(mode="json"),
            )
        )
        return result

    def history(self, owner: str, search_id: str) -> list[dict] | None:
        with self.sessions() as db:
            if self.owned_search(db, owner, search_id) is None:
                return None
            profiles = {
                profile.id: profile.scope for profile in self.rows(db, owner, search_id).values()
            }
            revisions = db.scalars(
                select(Revision)
                .where(Revision.profile_id.in_(profiles))
                .order_by(Revision.created_at.desc(), Revision.id.desc())
                .limit(100)
            )
            return [
                {
                    "id": row.id,
                    "scope": profiles[row.profile_id],
                    "version": row.version,
                    "operation_id": row.operation_id,
                    "changes": row.changes,
                    "timestamp": row.created_at,
                }
                for row in revisions
            ]

    def restore_target(
        self, db, profiles: dict[str, Profile], revision_id: str
    ) -> tuple[Profile, Revision] | None:
        by_id = {profile.id: profile for profile in profiles.values()}
        revision = db.scalar(
            select(Revision).where(Revision.id == revision_id, Revision.profile_id.in_(by_id))
        )
        return (by_id[revision.profile_id], revision) if revision is not None else None

    def restore_preview(
        self, owner: str, search_id: str, revision_id: str
    ) -> RestorePreview | None:
        with self.sessions() as db:
            if self.owned_search(db, owner, search_id) is None:
                return None
            profiles = self.rows(db, owner, search_id)
            target = self.restore_target(db, profiles, revision_id)
            if target is None:
                return None
            profile, revision = target
            current = self.snapshot(profiles)
            projected = {name: row.document for name, row in profiles.items()}
            projected[profile.scope] = revision.before
            effective = merge_profiles(
                projected.get("PERSISTENT", blank()), projected.get("CURRENT_SEARCH", blank())
            )
            return RestorePreview(
                scope=profile.scope,
                versions=current["versions"],
                changes=deepcopy(scope_diff(profile.document, revision.before, profile.scope)),
                effective_changes=scope_diff(current["profile"], effective, profile.scope),
            )

    def restore(
        self, owner: str, search_id: str, revision_id: str, operation_id: str, expected: dict
    ) -> Result:
        context = WriteContext(owner, search_id)
        payload = fingerprint(
            {
                "type": "restore",
                "search_id": search_id,
                "revision_id": revision_id,
                "versions": expected,
            }
        )
        with self.sessions.begin() as db:
            early, profiles, snapshot = self.prepare(db, context, operation_id, payload, expected)
            if early is not None:
                return early
            target = self.restore_target(db, profiles, revision_id)
            if target is None:
                return Result(status="FORBIDDEN", operation_id=operation_id)
            profile, revision = target
            return self.commit(
                db,
                context,
                profiles,
                snapshot,
                profile.scope,
                operation_id,
                payload,
                profile.document,
                revision.before,
            )
