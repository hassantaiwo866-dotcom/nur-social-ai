"""Import and validate a 30-day Nūr campaign plan.

This module is deterministic and offline. It validates structure, pillar share
allocation and rulebook copy gates before any day is sent to production. It
never publishes, schedules or invents analytics.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from media_rulebook import PILLARS, POST_TYPES, TARGET_PLATFORMS, validate_content
from production_reliability import sanitize_diagnostic_text

PLAN_VERSION = 1
PLAN_DAYS = 30
REHEARSAL_DAYS = (1, 4, 6)

# Rulebook assumptions cover Instagram and TikTok first. The extended set is
# supported for manual packaging and review handoff, with an explicit warning.
PACKAGING_PLATFORMS = (
    "tiktok", "instagram", "youtube_shorts", "facebook", "linkedin", "reddit",
)
SUPPORTED_POST_TYPES = (
    "short_video", "carousel", "single_poster", "story", "founder_note",
)
_PILLAR_BY_ID = {pillar["id"]: pillar for pillar in PILLARS}
_TARGET_SHARES = {pillar["id"]: pillar["share"] for pillar in PILLARS}
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Exact, documented mappings for the founder's 30-day plan (JSON list of 30
# records). No source field is rewritten; the original labels remain in the
# generated briefs and readiness reports.
ACTUAL_PLAN_FORMATS = {
    "video": "short_video",
    "carousel": "carousel",
    "text": "founder_note",
}
ACTUAL_PLAN_PLATFORMS = {
    "TikTok": "tiktok",
    "Instagram": "instagram",
    "Instagram Reels": "instagram",
    "YouTube Shorts": "youtube_shorts",
    "Facebook": "facebook",
    "LinkedIn": "linkedin",
    "Reddit": "reddit",
}
ACTUAL_PLAN_CAPABILITIES = {
    "short_video": "strict_ai_production_supported",
    "carousel": "deterministic_local_render_supported",
    "founder_note": "manual_text_first_handoff_only",
}
ACTUAL_COPY_FIELDS = (
    "working_title", "audience_problem", "core_insight", "hook",
    "key_message", "practical_takeaway", "cta", "visual_direction",
    "production_notes", "product_claims",
)


def pillar_allocation_target() -> dict[str, int]:
    """Return the exact number of days per pillar for a 30-day plan."""
    return {pillar_id: share * PLAN_DAYS // 100 for pillar_id, share in _TARGET_SHARES.items()}


def _clean_text(value: Any, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    cleaned = " ".join(value.split())
    if not minimum <= len(cleaned) <= maximum:
        raise ValueError(f"{field} must contain {minimum}–{maximum} characters.")
    return cleaned


def _validate_date(value: Any, field: str) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _DATE_PATTERN.fullmatch(value):
        raise ValueError(f"{field} must use YYYY-MM-DD.")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} is not a valid calendar date.") from None
    return value


def make_template(start_date: str = "2027-01-01") -> dict[str, Any]:
    """Return a rulebook-compliant 30-day plan skeleton for founder editing."""
    _validate_date(start_date, "start_date")
    # Interleave pillars so the calendar does not cluster one theme.
    interleaved = []
    pools = {pillar_id: count for pillar_id, count in pillar_allocation_target().items()}
    while any(pools.values()):
        for pillar_id in pillar_allocation_target():
            if pools[pillar_id]:
                interleaved.append(pillar_id)
                pools[pillar_id] -= 1
    days = []
    for index, pillar_id in enumerate(interleaved, start=1):
        day: dict[str, Any] = {
            "day": index,
            "pillar": pillar_id,
            "post_type": "short_video",
            "platforms": ["instagram", "tiktok"],
            "brief": (
                f"Day {index} ({_PILLAR_BY_ID[pillar_id]['label']}): "
                "recognise one ordinary moment, offer one useful reflection and "
                "one small, user-controlled next step. No shame, no invented "
                "product claims, no statistics."
            ),
        }
        if index in REHEARSAL_DAYS:
            day["rehearsal"] = True
            day["rehearsal_focus"] = {
                1: "End-to-end private production, editorial critique and phone legibility review.",
                4: "Visual continuity, motion quality and character identity across four scenes.",
                6: "Platform packaging, approval gate, revision loop and results-recording rehearsal.",
            }[index]
        days.append(day)
    return validate_campaign_plan({
        "version": PLAN_VERSION,
        "name": "Nūr 30-day campaign",
        "start_date": start_date,
        "days": days,
    })


def validate_campaign_plan(data: Any) -> dict[str, Any]:
    """Validate a 30-day plan and return a normalised copy with warnings."""
    if not isinstance(data, dict):
        raise ValueError("Campaign plan must be a JSON object.")
    if data.get("version") != PLAN_VERSION:
        raise ValueError(f"Campaign plan version must be {PLAN_VERSION}.")
    name = _clean_text(data.get("name", "Nūr 30-day campaign"), "name", 3, 120)
    start_date = _validate_date(data.get("start_date"), "start_date")
    if start_date is None:
        raise ValueError("Campaign plan start_date is required.")
    first_day = date.fromisoformat(start_date)
    days = data.get("days")
    if not isinstance(days, list) or len(days) != PLAN_DAYS:
        raise ValueError(f"Campaign plan must contain exactly {PLAN_DAYS} days.")

    warnings: list[str] = []
    seen_days: set[int] = set()
    counts = {pillar_id: 0 for pillar_id in _TARGET_SHARES}
    normalized_days: list[dict[str, Any]] = []
    for entry in days:
        if not isinstance(entry, dict):
            raise ValueError("Each campaign day must be an object.")
        day_number = entry.get("day")
        if not isinstance(day_number, int) or isinstance(day_number, bool) or not 1 <= day_number <= PLAN_DAYS:
            raise ValueError("Each campaign day must be an integer from 1 to 30.")
        if day_number in seen_days:
            raise ValueError(f"Duplicate campaign day: {day_number}.")
        seen_days.add(day_number)

        pillar_id = entry.get("pillar")
        if not isinstance(pillar_id, str) or pillar_id not in _PILLAR_BY_ID:
            raise ValueError(f"Day {day_number} uses an unknown pillar.")
        counts[pillar_id] += 1

        post_type = entry.get("post_type")
        if post_type not in SUPPORTED_POST_TYPES or post_type not in POST_TYPES:
            raise ValueError(f"Day {day_number} uses an unsupported post type.")

        platforms = entry.get("platforms")
        if (not isinstance(platforms, list) or not platforms
                or any(not isinstance(platform, str) for platform in platforms)
                or len(set(platforms)) != len(platforms)):
            raise ValueError(f"Day {day_number} needs a non-empty list of unique platform names.")
        if any(platform not in PACKAGING_PLATFORMS for platform in platforms):
            raise ValueError(f"Day {day_number} lists an unsupported platform.")
        for platform in platforms:
            if platform not in TARGET_PLATFORMS:
                warnings.append(f"Day {day_number}: {platform} is outside the initial rulebook platform assumptions.")

        brief = _clean_text(entry.get("brief"), f"day {day_number} brief", 20, 1200)
        copy = entry.get("copy")
        if copy is not None:
            if isinstance(copy, str):
                copy_fields = [copy]
            elif isinstance(copy, list) and all(isinstance(item, str) for item in copy):
                copy_fields = copy
            elif isinstance(copy, dict) and all(isinstance(value, str) for value in copy.values()):
                copy_fields = list(copy.values())
            else:
                raise ValueError(f"Day {day_number} copy must be text, a list of text or an object of text.")
            for text in copy_fields:
                validate_content({"campaign_copy": text})
        validate_content({"campaign_brief": brief})

        rehearsal = entry.get("rehearsal", day_number in REHEARSAL_DAYS) is True
        rehearsal_focus = entry.get("rehearsal_focus")
        if rehearsal_focus is not None:
            rehearsal_focus = _clean_text(rehearsal_focus, f"day {day_number} rehearsal_focus", 8, 400)
        if day_number in REHEARSAL_DAYS and not rehearsal_focus:
            warnings.append(f"Day {day_number} is a rehearsal milestone without a rehearsal_focus.")
        if rehearsal and not rehearsal_focus:
            warnings.append(f"Day {day_number} is marked as a rehearsal without a rehearsal_focus.")

        normalized: dict[str, Any] = {
            "day": day_number,
            "pillar": pillar_id,
            "post_type": post_type,
            "platforms": list(platforms),
            "brief": brief,
            "rehearsal": rehearsal,
        }
        if rehearsal_focus:
            normalized["rehearsal_focus"] = rehearsal_focus
        expected_date = (first_day + timedelta(days=day_number - 1)).isoformat()
        scheduled_date = _validate_date(entry.get("scheduled_date"), f"day {day_number} scheduled_date")
        if scheduled_date is not None and scheduled_date != expected_date:
            raise ValueError(f"Day {day_number} scheduled_date must match the campaign start date ({expected_date}).")
        normalized["scheduled_date"] = expected_date
        if copy is not None:
            normalized["copy"] = copy
        normalized_days.append(normalized)

    expected = pillar_allocation_target()
    if counts != expected:
        details = ", ".join(f"{pillar}={counts[pillar]}/{expected[pillar]}" for pillar in expected)
        raise ValueError("Campaign pillar shares do not match rulebook targets: " + details)

    normalized_days.sort(key=lambda item: item["day"])
    return {
        "version": PLAN_VERSION,
        "name": name,
        "start_date": start_date,
        "days": normalized_days,
        "validation": {
            "status": "valid",
            "days": PLAN_DAYS,
            "pillar_counts": counts,
            "rehearsal_days": list(REHEARSAL_DAYS),
            "warnings": warnings,
            "publishing_connected": False,
        },
    }


def is_actual_campaign_plan(data: Any) -> bool:
    """True for the founder's list-of-30-records campaign plan schema."""
    return isinstance(data, list) and len(data) == PLAN_DAYS and all(isinstance(item, dict) for item in data)


def import_actual_campaign_plan(data: Any, *, source_path: str | Path | None = None) -> dict[str, Any]:
    """Validate all 30 founder plan records without rewriting the source file.

    Returns a report of supported/incomplete/unsupported records, exact source
    digest and read-only normalised day briefs. Unrendererable formats are
    reported as blocked rather than silently converted or dropped.
    """
    if not is_actual_campaign_plan(data):
        raise ValueError("Actual campaign plan must be a list of 30 record objects.")
    raw_bytes = Path(source_path).read_bytes() if source_path is not None else json.dumps(
        data, ensure_ascii=False, sort_keys=True
    ).encode("utf-8")
    unsupported: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    warnings: list[str] = []
    records: list[dict[str, Any]] = []
    seen_days: set[int] = set()
    pillar_counts: dict[str, int] = {}
    format_counts: dict[str, int] = {}
    platform_counts: dict[str, int] = {}
    first_day: date | None = None
    last_day: date | None = None

    for entry in data:
        day_number = entry.get("day")
        if not isinstance(day_number, int) or isinstance(day_number, bool) or not 1 <= day_number <= PLAN_DAYS:
            raise ValueError("Each campaign day must be an integer from 1 to 30.")
        if day_number in seen_days:
            raise ValueError(f"Duplicate campaign day: {day_number}.")
        seen_days.add(day_number)

        scheduled = _validate_date(entry.get("date"), f"day {day_number} date")
        if scheduled is None:
            incomplete.append({"day": day_number, "field": "date", "reason": "Date is required."})
        else:
            parsed = date.fromisoformat(scheduled)
            first_day = parsed if first_day is None else min(first_day, parsed)
            last_day = parsed if last_day is None else max(last_day, parsed)
            expected = date(2027, 1, 1) + timedelta(days=day_number - 1)
            if parsed != expected:
                incomplete.append({
                    "day": day_number, "field": "date",
                    "reason": f"Date must be {expected.isoformat()} for day {day_number}.",
                })

        pillar = entry.get("pillar")
        if not isinstance(pillar, str) or not pillar.strip():
            incomplete.append({"day": day_number, "field": "pillar", "reason": "Pillar label is required."})
        else:
            pillar = " ".join(pillar.split())
            pillar_counts[pillar] = pillar_counts.get(pillar, 0) + 1
            if pillar not in {item["label"] for item in PILLARS}:
                message = (
                    f"Founder pillar '{pillar}' is outside rulebook pillar labels; "
                    "preserved as authored and not remapped."
                )
                if message not in warnings:
                    warnings.append(message)

        source_format = entry.get("format")
        post_type = ACTUAL_PLAN_FORMATS.get(str(source_format))
        if post_type is None:
            unsupported.append({
                "day": day_number, "field": "format", "value": str(source_format),
                "reason": "Unknown campaign format; no production capability.",
            })
        else:
            format_counts[str(source_format)] = format_counts.get(str(source_format), 0) + 1
            if post_type == "founder_note":
                unsupported.append({
                    "day": day_number, "field": "format", "value": str(source_format),
                    "reason": "Text-first manual handoff only; no automated media renderer.",
                })

        source_platforms = entry.get("platforms")
        platforms: list[str] = []
        if not isinstance(source_platforms, list) or not source_platforms:
            incomplete.append({"day": day_number, "field": "platforms", "reason": "Platforms are required."})
        else:
            for label in source_platforms:
                mapped = ACTUAL_PLAN_PLATFORMS.get(str(label)) if isinstance(label, str) else None
                if mapped is None:
                    unsupported.append({
                        "day": day_number, "field": "platform", "value": str(label),
                        "reason": "No manual packaging profile for this platform name.",
                    })
                elif mapped not in platforms:
                    platforms.append(mapped)
                    platform_counts[mapped] = platform_counts.get(mapped, 0) + 1
                if isinstance(label, str) and label in ("Instagram Reels", "YouTube Shorts"):
                    message = f"{label} uses the documented manual Reels/Shorts handoff profile."
                    if message not in warnings:
                        warnings.append(message)
                if label == "Reddit":
                    message = "Reddit is text-first and manual only; never auto-publish."
                    if message not in warnings:
                        warnings.append(message)

        copy_fields = {
            key: " ".join(str(entry[key]).split())
            for key in ACTUAL_COPY_FIELDS
            if isinstance(entry.get(key), str) and entry[key].strip()
        }
        for key in ("hook", "key_message", "practical_takeaway", "cta"):
            if not copy_fields.get(key):
                incomplete.append({"day": day_number, "field": key, "reason": "Required campaign copy is missing."})
        if copy_fields:
            try:
                validate_content({"campaign_day": copy_fields})
            except ValueError as error:
                incomplete.append({
                    "day": day_number, "field": "copy",
                    "reason": sanitize_diagnostic_text(error, 300),
                })
        claims = copy_fields.get("product_claims", "")
        if claims and claims.lower() not in ("none", "in development, not launched"):
            incomplete.append({
                "day": day_number, "field": "product_claims",
                "reason": "Unverified product claim; human founder verification required.",
            })

        duration = entry.get("estimated_duration_seconds")
        if post_type == "short_video":
            if not isinstance(duration, int) or isinstance(duration, bool) or not 20 <= duration <= 30:
                incomplete.append({
                    "day": day_number, "field": "estimated_duration_seconds",
                    "reason": "Short video duration must be 20–30 seconds.",
                })
            if entry.get("voiceover_required") is not True:
                incomplete.append({
                    "day": day_number, "field": "voiceover_required",
                    "reason": "Video record requires voiceover_required=true for strict-AI production.",
                })
            if not copy_fields.get("visual_direction"):
                incomplete.append({
                    "day": day_number, "field": "visual_direction",
                    "reason": "Visual direction is required for scene generation.",
                })
        if entry.get("references"):
            warnings.append(f"Day {day_number}: plan lists external references; verify provenance before use.")

        records.append({
            "day": day_number,
            "date": scheduled,
            "pillar": pillar,
            "format": source_format,
            "post_type": post_type,
            "capability": ACTUAL_PLAN_CAPABILITIES.get(post_type, "unsupported"),
            "source_platforms": list(source_platforms) if isinstance(source_platforms, list) else [],
            "platforms": platforms,
            "copy": copy_fields,
            "voiceover_required": entry.get("voiceover_required"),
            "estimated_duration_seconds": duration,
            "production_notes": copy_fields.get("production_notes", ""),
        })

    records.sort(key=lambda item: item["day"])
    status = "ready_with_manual_days" if not unsupported and not incomplete else (
        "blocked" if any(
            item["field"] in ("date", "pillar", "platforms", "copy", "product_claims",
                              "estimated_duration_seconds", "voiceover_required", "visual_direction")
            for item in incomplete
        ) else "partial"
    )
    return {
        "schema": "actual_founder_30_day_records",
        "source_path": str(source_path) if source_path is not None else None,
        "source_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "source_modified": False,
        "days": PLAN_DAYS,
        "start_date": first_day.isoformat() if first_day else None,
        "end_date": last_day.isoformat() if last_day else None,
        "pillar_counts": pillar_counts,
        "format_counts": format_counts,
        "platform_counts": platform_counts,
        "supported_days": [r["day"] for r in records if r["post_type"] in ("short_video", "carousel")],
        "manual_only_days": [r["day"] for r in records if r["post_type"] == "founder_note"],
        "unsupported": unsupported,
        "incomplete": incomplete,
        "warnings": warnings,
        "records": records,
        "validation": {
            "status": status,
            "days": PLAN_DAYS,
            "start_date": first_day.isoformat() if first_day else None,
            "end_date": last_day.isoformat() if last_day else None,
            "pillar_counts": pillar_counts,
            "format_counts": format_counts,
            "warnings": warnings,
            "publishing_connected": False,
        },
        "publishing_connected": False,
    }


def export_actual_day_brief(plan: Any, day_number: int) -> dict[str, Any]:
    """Return a bounded production brief for one record of the founder's plan."""
    imported = plan if isinstance(plan, dict) and plan.get("schema") == "actual_founder_30_day_records" \
        else import_actual_campaign_plan(plan)
    matches = [item for item in imported["records"] if item["day"] == day_number]
    if not matches:
        raise ValueError(f"Campaign plan has no day {day_number}.")
    record = matches[0]
    copy = record["copy"]
    brief = " ".join(
        part for part in (
            f"Day {day_number} ({record['pillar']}) — {copy.get('working_title', '')}".strip(),
            f"Hook: {copy['hook']}" if copy.get("hook") else "",
            f"Key message: {copy['key_message']}" if copy.get("key_message") else "",
            f"Practical takeaway: {copy['practical_takeaway']}" if copy.get("practical_takeaway") else "",
            f"Call to action: {copy['cta']}" if copy.get("cta") else "",
            f"Visual direction: {copy['visual_direction']}" if copy.get("visual_direction") else "",
            "No shame, no invented product claims, no statistics.",
        ) if part
    )
    return {
        "day": day_number,
        "date": record["date"],
        "pillar": record["pillar"],
        "post_type": record["post_type"],
        "source_format": record["format"],
        "capability": record["capability"],
        "platforms": record["platforms"],
        "source_platforms": record["source_platforms"],
        "brief": brief,
        "copy": copy,
        "voiceover_required": record["voiceover_required"],
        "estimated_duration_seconds": record["estimated_duration_seconds"],
        "references": [],
        "rehearsal": day_number in REHEARSAL_DAYS,
        "source_sha256": imported["source_sha256"],
        "publishing_connected": False,
        "human_review_required": True,
    }


def import_campaign_plan(path: str | Path) -> dict[str, Any]:
    """Read and validate either supported 30-day campaign plan schema."""
    source = Path(path)
    data = json.loads(source.read_text(encoding="utf-8"))
    if is_actual_campaign_plan(data):
        return import_actual_campaign_plan(data, source_path=source)
    return validate_campaign_plan(data)


def export_day_brief(plan: Any, day_number: int) -> dict[str, Any]:
    """Return a bounded production brief for one validated campaign day."""
    if isinstance(plan, dict) and plan.get("schema") == "actual_founder_30_day_records":
        return export_actual_day_brief(plan, day_number)
    if is_actual_campaign_plan(plan):
        return export_actual_day_brief(plan, day_number)
    validated = validate_campaign_plan(plan)
    matches = [entry for entry in validated["days"] if entry["day"] == day_number]
    if not matches:
        raise ValueError(f"Campaign plan has no day {day_number}.")
    entry = matches[0]
    return {
        "day": day_number,
        "pillar": _PILLAR_BY_ID[entry["pillar"]]["label"],
        "post_type": entry["post_type"],
        "platforms": entry["platforms"],
        "brief": entry["brief"],
        "rehearsal": entry["rehearsal"],
        "rehearsal_focus": entry.get("rehearsal_focus"),
        "publishing_connected": False,
        "human_review_required": True,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Validate a 30-day Nūr campaign plan.")
    parser.add_argument("path", help="Path to a campaign plan JSON file")
    parser.add_argument("--day", type=int, help="Print the production brief for one day")
    parser.add_argument("--report", help="Write the full read-only readiness report to this path")
    args = parser.parse_args()
    imported = import_campaign_plan(args.path)
    summary = {key: value for key, value in imported.items() if key != "records"} if isinstance(imported, dict) else imported
    if args.report:
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.day is not None:
        print(json.dumps(export_day_brief(imported, args.day), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(summary["validation"], ensure_ascii=False, indent=2))
