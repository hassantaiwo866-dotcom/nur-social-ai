"""Append-only human-entered results ledger and advisory learning loop.

Nūr does not connect to platform analytics APIs in this build. Every result
row is explicitly operator-entered, bounded and sanitised. Summaries are
advisory only: they never invent engagement, change pillar shares or schedule
publications.
"""
from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any

from campaign_plan import PACKAGING_PLATFORMS, REHEARSAL_DAYS
from media_rulebook import PILLARS, POST_TYPES
from production_reliability import sanitize_diagnostic_text, utc_now

RESULT_STATUSES = ("not_published", "manual_publish_confirmed", "manual_publish_failed")
METRIC_KEYS = ("views", "likes", "comments", "shares", "saves", "follows_gained")
MIN_OBSERVATION_SAMPLE = 4
_PILLAR_IDS = {pillar["id"] for pillar in PILLARS}


def _clean_text(value: Any, field: str, maximum: int, *, optional: bool = False) -> str:
    if value is None or value == "":
        if optional:
            return ""
        raise ValueError(f"{field} is required.")
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    cleaned = sanitize_diagnostic_text(" ".join(value.split()), maximum).strip()
    if not cleaned:
        raise ValueError(f"{field} is required.")
    return cleaned


def _validate_date(value: Any, field: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must use YYYY-MM-DD.")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} is not a valid calendar date.") from None
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must use the exact YYYY-MM-DD format.")
    return value


def _validate_utc_time(value: Any, field: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must use UTC ISO-8601.")
    try:
        parsed = date.fromisoformat(value[:10])
    except ValueError:
        raise ValueError(f"{field} must use UTC ISO-8601.") from None
    if not value.startswith(parsed.isoformat() + "T") or not (
        value.endswith("Z") or value.endswith("+00:00")
    ):
        raise ValueError(f"{field} must use UTC ISO-8601 ending in Z or +00:00.")
    try:
        from datetime import datetime
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{field} is not a valid UTC timestamp.") from None
    return value


def build_result_entry(*, topic: str, status: str,
                       campaign_day: int | None = None,
                       pillar: str | None = None,
                       platforms: list[str] | None = None,
                       published_on: str | None = None,
                       metrics: dict[str, Any] | None = None,
                       content_id: str | None = None,
                       collection_time: str | None = None,
                       measurement_window: str | None = None,
                       format: str | None = None,
                       notes: str = "") -> dict[str, Any]:
    """Validate one human-entered result row without inventing any data."""
    if status not in RESULT_STATUSES:
        raise ValueError("Result status must be not_published, manual_publish_confirmed or manual_publish_failed.")
    clean_topic = _clean_text(topic, "topic", 120)
    clean_published_on = _validate_date(published_on, "published_on")
    if status == "manual_publish_confirmed":
        if clean_published_on is None:
            raise ValueError("published_on is required for a confirmed publication.")
        if not platforms:
            raise ValueError("At least one platform is required for a confirmed publication.")
    elif clean_published_on is not None or metrics:
        raise ValueError("Publication date and metrics are only valid for a confirmed publication.")
    if campaign_day is not None:
        if not isinstance(campaign_day, int) or isinstance(campaign_day, bool) or not 1 <= campaign_day <= 30:
            raise ValueError("campaign_day must be an integer from 1 to 30.")
    if pillar is not None and pillar not in _PILLAR_IDS:
        raise ValueError("Unknown campaign pillar.")
    if format is not None and format not in POST_TYPES:
        raise ValueError("Unknown campaign format.")
    clean_content_id = _clean_text(content_id, "content_id", 120, optional=True) if content_id is not None else None
    clean_collection_time = _validate_utc_time(collection_time, "collection_time")
    clean_window = _clean_text(measurement_window, "measurement_window", 120, optional=True) if measurement_window is not None else None
    clean_platforms: list[str] = []
    if platforms is not None:
        if not isinstance(platforms, list):
            raise ValueError("platforms must be a list.")
        for platform in platforms:
            if platform not in PACKAGING_PLATFORMS:
                raise ValueError(f"Unsupported result platform: {platform}")
            if platform not in clean_platforms:
                clean_platforms.append(platform)
    clean_metrics: dict[str, int] = {}
    if metrics is not None:
        if not isinstance(metrics, dict):
            raise ValueError("metrics must be an object.")
        for key, value in metrics.items():
            if key not in METRIC_KEYS:
                raise ValueError(f"Unsupported operator-entered metric: {key}")
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{key} must be a non-negative whole number.")
            clean_metrics[key] = value
    return {
        "recorded_at": utc_now(),
        "topic": clean_topic,
        "campaign_day": campaign_day,
        "pillar": pillar,
        "platforms": clean_platforms,
        "status": status,
        "published_on": clean_published_on,
        "metrics": clean_metrics,
        "metrics_source": "operator_entered" if clean_metrics else None,
        "content_id": clean_content_id,
        "collection_time": clean_collection_time,
        "measurement_window": clean_window,
        "format": format,
        "missing_fields": [
            key for key, value in (
                ("content_id", clean_content_id),
                ("collection_time", clean_collection_time),
                ("measurement_window", clean_window),
                ("format", format),
            ) if clean_metrics and not value
        ],
        "notes": _clean_text(notes, "notes", 500, optional=True),
        "analytics_api_connected": False,
        "publishing_connected": False,
        "rehearsal_day": campaign_day in REHEARSAL_DAYS if campaign_day is not None else False,
    }


def append_result(ledger_path: str | Path, entry: dict[str, Any]) -> Path:
    destination = Path(ledger_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return destination


def load_results(ledger_path: str | Path) -> list[dict[str, Any]]:
    source = Path(ledger_path)
    if not source.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def summarize_learning(ledger_path: str | Path) -> dict[str, Any]:
    """Return descriptive, advisory learning from operator-entered results."""
    rows = load_results(ledger_path)
    confirmed = [row for row in rows if row.get("status") == "manual_publish_confirmed"]
    by_pillar: dict[str, dict[str, Any]] = {}
    by_platform: dict[str, dict[str, Any]] = {}
    observations: dict[str, dict[str, Any]] = {"by_platform": {}, "by_format": {}}
    metrics_count = 0
    provenance_complete_rows = 0
    metric_row_counts: dict[str, dict[str, int]] = {}
    for row in confirmed:
        pillar = row.get("pillar")
        if pillar:
            bucket = by_pillar.setdefault(pillar, {"publishes": 0, "metric_totals": {}})
            bucket["publishes"] += 1
        provenance_complete = bool(
            row.get("metrics")
            and not row.get("missing_fields")
            and all(row.get(key) for key in ("content_id", "collection_time", "measurement_window"))
        )
        group_keys: list[tuple[str, str]] = [("by_platform", p) for p in (row.get("platforms") or [])]
        if row.get("format"):
            group_keys.append(("by_format", str(row["format"])))
        for group, label in group_keys:
            target = observations[group].setdefault(label, {
                "confirmed_publishes": 0, "metric_rows": 0,
                "provenance_complete_metric_rows": 0, "metric_totals": {}, "metric_row_counts": {},
            })
            target["confirmed_publishes"] += 1
            if row.get("metrics"):
                target["metric_rows"] += 1
                if provenance_complete:
                    target["provenance_complete_metric_rows"] += 1
                    for key, value in row["metrics"].items():
                        target["metric_totals"][key] = target["metric_totals"].get(key, 0) + value
                        target["metric_row_counts"][key] = target["metric_row_counts"].get(key, 0) + 1
        for platform in row.get("platforms") or []:
            bucket = by_platform.setdefault(platform, {"publishes": 0})
            bucket["publishes"] += 1
        if row.get("metrics"):
            metrics_count += 1
            if provenance_complete:
                provenance_complete_rows += 1
            for key, value in row["metrics"].items():
                if pillar:
                    totals = by_pillar[pillar]["metric_totals"]
                    totals[key] = totals.get(key, 0) + value
                    counts = metric_row_counts.setdefault(pillar, {})
                    counts[key] = counts.get(key, 0) + 1

    for pillar_id, bucket in by_pillar.items():
        if bucket["metric_totals"]:
            bucket["average_per_observed_entry"] = {
                key: round(total / metric_row_counts[pillar_id][key], 2)
                for key, total in bucket["metric_totals"].items()
            }
    for group, buckets in observations.items():
        for label, bucket in buckets.items():
            adequate = (
                bucket["provenance_complete_metric_rows"] >= MIN_OBSERVATION_SAMPLE
                and bucket["confirmed_publishes"] >= MIN_OBSERVATION_SAMPLE
            )
            bucket["minimum_sample_size"] = MIN_OBSERVATION_SAMPLE
            bucket["adequate_sample_size"] = adequate
            bucket["observation"] = (
                "advisory_observation_only" if adequate else "insufficient_sample_size_or_provenance"
            )
            bucket["average_per_provenance_complete_entry"] = (
                {
                    key: round(total / bucket["metric_row_counts"][key], 2)
                    for key, total in bucket["metric_totals"].items()
                }
                if adequate else None
            )
            bucket.pop("metric_totals", None)
            bucket.pop("metric_row_counts", None)

    if len(confirmed) < 4 or metrics_count == 0:
        confidence = "insufficient_data"
        recommendations = [
            "Keep the starting rulebook pillar shares; too few human-confirmed results with operator-entered metrics exist to draw a conclusion.",
            "Record manual publication outcomes and only numbers directly observed on the platform; do not infer reach or engagement.",
        ]
    else:
        confidence = "advisory"
        recommendations = [
            "Use the operator-entered averages as a discussion aid for the next 30-day plan; do not automatically change pillar shares.",
            "Keep human review, rulebook gates and AI disclosure unchanged regardless of engagement results.",
        ]
    return {
        "rows": len(rows),
        "manual_publish_confirmed": len(confirmed),
        "operator_metric_rows": metrics_count,
        "provenance_complete_metric_rows": provenance_complete_rows,
        "minimum_observation_sample": MIN_OBSERVATION_SAMPLE,
        "by_pillar": by_pillar,
        "by_platform": by_platform,
        "observations": observations,
        "confidence": confidence,
        "advisory_recommendations": recommendations,
        "pillar_shares_changed": False,
        "analytics_api_connected": False,
        "publishing_connected": False,
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Record human-entered results and print advisory learning.")
    parser.add_argument("--ledger", required=True, help="Path to results_ledger.jsonl")
    parser.add_argument("--record", action="store_true", help="Append a result row from the arguments below")
    parser.add_argument("--topic", help="Topic slug of the reviewed package")
    parser.add_argument("--status", default="not_published", choices=RESULT_STATUSES)
    parser.add_argument("--campaign-day", type=int)
    parser.add_argument("--pillar")
    parser.add_argument("--platforms", nargs="*")
    parser.add_argument("--published-on")
    parser.add_argument("--metrics-json", help="JSON object of operator-entered metrics")
    parser.add_argument("--content-id", help="Platform content ID when manually observed")
    parser.add_argument("--collection-time", help="UTC ISO-8601 observation time")
    parser.add_argument("--measurement-window", help="Observed measurement window, e.g. 24h after publish")
    parser.add_argument("--format", help="Canonical post format, e.g. short_video or carousel")
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    if args.record:
        metrics = json.loads(args.metrics_json) if args.metrics_json else None
        entry = build_result_entry(
            topic=args.topic or "", status=args.status,
            campaign_day=args.campaign_day, pillar=args.pillar,
            platforms=args.platforms, published_on=args.published_on,
            metrics=metrics, content_id=args.content_id,
            collection_time=args.collection_time,
            measurement_window=args.measurement_window,
            format=args.format, notes=args.notes,
        )
        append_result(args.ledger, entry)
    print(json.dumps(summarize_learning(args.ledger), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
