"""Local private schedule queue, bounded retries and manual publishing handoff.

This module stores planned times, item versions, target platforms and approval
state. It does not call any social platform API, create cron jobs or publish.
Only transient provider failures are retried with bounded exponential backoff;
validation, policy, permission, credential and quota failures are terminal.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from production_reliability import sanitize_diagnostic_text, utc_now
from provider_orchestrator import classify_provider_error

DEFAULT_TIMEZONE = "Africa/Lagos"
RETRYABLE_CATEGORIES = frozenset({"outage", "rate_limited"})
MAX_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 60


def version_of(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Schedule time must include a timezone offset.")
    return parsed.astimezone(timezone.utc)


def load_queue(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    if not source.is_file():
        return []
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(data, list) and all(isinstance(item, dict) for item in data):
            return data
    except (OSError, ValueError):
        pass
    raise ValueError("Schedule queue file is unreadable; refusing to overwrite existing state.")


def save_queue(path: str | Path, entries: list[dict[str, Any]]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(destination)
    return destination


def enqueue(
    path: str | Path,
    *,
    item_id: str,
    item_version: str,
    planned_time: str,
    target_platform: str,
    approval_state: str = "pending",
    timezone_name: str = DEFAULT_TIMEZONE,
    manual_handoff_path: str | None = None,
) -> dict[str, Any]:
    """Add or return an existing idempotent queue entry for one item version."""
    if approval_state not in ("pending", "approved", "rejected"):
        raise ValueError("approval_state must be pending, approved or rejected.")
    scheduled = _parse_time(planned_time)
    entries = load_queue(path)
    for existing in entries:
        if (existing["item_id"] == item_id
                and existing["item_version"] == item_version
                and existing["target_platform"] == target_platform):
            return existing
    entry = {
        "item_id": sanitize_diagnostic_text(item_id, 120),
        "item_version": sanitize_diagnostic_text(item_version, 64),
        "planned_time": scheduled.isoformat(),
        "timezone": timezone_name,
        "target_platform": target_platform,
        "approval_state": approval_state,
        "status": "handoff_ready" if approval_state == "approved" else "awaiting_review" if approval_state == "pending" else "stopped",
        "attempt_count": 0,
        "max_attempts": MAX_ATTEMPTS,
        "next_attempt_at": None,
        "last_error": None,
        "last_error_category": None,
        "manual_handoff_path": manual_handoff_path,
        "publishing_connected": False,
        "created_at": utc_now(),
    }
    entries.append(entry)
    save_queue(path, entries)
    return entry


def record_failure(
    path: str | Path,
    item_id: str,
    item_version: str,
    target_platform: str,
    error: object,
    *,
    status_code: int | None = None,
    now: datetime | None = None,
    base_backoff_seconds: int = BASE_BACKOFF_SECONDS,
) -> dict[str, Any]:
    """Classify a failure and either schedule a bounded retry or mark terminal."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    entries = load_queue(path)
    matches = [
        entry for entry in entries
        if (entry["item_id"] == item_id and entry["item_version"] == item_version
            and entry["target_platform"] == target_platform)
    ]
    if not matches:
        raise ValueError("No matching schedule queue entry.")
    entry = matches[0]
    if entry["approval_state"] != "approved":
        entry["status"] = "stopped"
        entry["last_error"] = sanitize_diagnostic_text(error, 300)
        entry["last_error_category"] = "not_approved"
        save_queue(path, entries)
        return entry

    category = classify_provider_error(status_code, str(error))
    entry["last_error_category"] = category
    entry["last_error"] = sanitize_diagnostic_text(error, 300)
    entry["attempt_count"] += 1
    if category in RETRYABLE_CATEGORIES and entry["attempt_count"] < entry["max_attempts"]:
        delay = base_backoff_seconds * (2 ** (entry["attempt_count"] - 1))
        entry["status"] = "retrying"
        entry["next_attempt_at"] = (current + timedelta(seconds=delay)).isoformat()
    else:
        entry["status"] = "terminal_failed"
        entry["next_attempt_at"] = None
    save_queue(path, entries)
    return entry


def due_entries(path: str | Path, now: datetime | None = None) -> list[dict[str, Any]]:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        raise ValueError("now must be timezone-aware.")
    result = []
    for entry in load_queue(path):
        if entry["status"] == "retrying" and entry["next_attempt_at"]:
            if _parse_time(entry["next_attempt_at"]) <= current:
                result.append(entry)
    return result


def record_approval(path: str | Path, item_id: str, item_version: str,
                    review_decision: str) -> dict[str, Any]:
    """Record a human review approval without granting any publish command."""
    if review_decision != "approved":
        raise ValueError("Only an approved human review can update approval state.")
    entries = load_queue(path)
    matches = [e for e in entries if e["item_id"] == item_id and e["item_version"] == item_version]
    if not matches:
        raise ValueError("No matching schedule queue entry.")
    for entry in matches:
        entry["approval_state"] = "approved"
        if entry["status"] == "awaiting_review":
            entry["status"] = "handoff_ready"
    save_queue(path, entries)
    return matches[0]


def confirm_manual_publish(path: str | Path, item_id: str, item_version: str,
                           target_platform: str, *, operator_confirmed: bool) -> dict[str, Any]:
    """Record an operator-entered manual publish; never calls a platform API."""
    if not operator_confirmed:
        raise ValueError("Manual publication requires explicit operator confirmation.")
    entries = load_queue(path)
    matches = [
        entry for entry in entries
        if (entry["item_id"] == item_id and entry["item_version"] == item_version
            and entry["target_platform"] == target_platform)
    ]
    if not matches:
        raise ValueError("No matching schedule queue entry.")
    entry = matches[0]
    if entry["approval_state"] != "approved":
        raise ValueError("Cannot confirm publication without human review approval.")
    entry["status"] = "published_manual_confirmed"
    entry["manual_publish_confirmed_at"] = utc_now()
    save_queue(path, entries)
    return entry


def recovery_report(path: str | Path) -> dict[str, Any]:
    entries = load_queue(path)
    counts: dict[str, int] = {}
    for entry in entries:
        counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    return {
        "entries": len(entries),
        "by_status": counts,
        "terminal_failures": [
            {"item_id": e["item_id"], "target_platform": e["target_platform"],
             "category": e["last_error_category"], "error": e["last_error"]}
            for e in entries if e["status"] == "terminal_failed"
        ],
        "retry_pending": [e["item_id"] for e in entries if e["status"] == "retrying"],
        "publishing_connected": False,
        "secrets_exposed": False,
    }


def write_manual_handoff(package: dict[str, Any], platform: str,
                         media_paths: dict[str, str], destination: str | Path) -> Path:
    """Write a complete manual upload handoff with copy, disclosure and status."""
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Nūr manual upload handoff — {platform}",
        "",
        "Status: awaiting founder review; publishing is NOT connected.",
        "Reddit is text-first and always manual.",
        "",
        "## Copy",
        package.get("video_caption") or package.get("image_caption") or "",
        "",
        "## AI disclosure",
        (package.get("ai_media_disclosure") or {}).get("status", "pending_human_confirmation"),
        "",
        "## Media files",
    ]
    for label, path in media_paths.items():
        lines.append(f"- {label}: {path}")
    lines.extend([
        "",
        "## Checklist",
        "- [ ] Human phone review of media, captions and pronunciation",
        "- [ ] Explicit founder approval for this destination and item version",
        "- [ ] Confirm no secrets, internal labels or unsupported claims in the post",
        "- [ ] Manual upload through the platform app/web UI",
        "- [ ] Record any real metrics in results_ledger.jsonl afterwards",
    ])
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Inspect the private local schedule queue")
    parser.add_argument("path", help="Path to schedule_queue.json")
    args = parser.parse_args()
    print(json.dumps(recovery_report(args.path), indent=2, ensure_ascii=False))
