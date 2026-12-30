"""Import and validate a 30-day Nūr campaign plan.

This module is deterministic and offline. It validates structure, pillar share
allocation and rulebook copy gates before any day is sent to production. It
never publishes, schedules or invents analytics.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from media_rulebook import PILLARS, POST_TYPES, TARGET_PLATFORMS, validate_content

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


def import_campaign_plan(path: str | Path) -> dict[str, Any]:
    """Read and validate a 30-day campaign plan JSON file."""
    source = Path(path)
    return validate_campaign_plan(json.loads(source.read_text(encoding="utf-8")))


def export_day_brief(plan: dict[str, Any], day_number: int) -> dict[str, Any]:
    """Return a bounded production brief for one validated campaign day."""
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
    args = parser.parse_args()
    imported = import_campaign_plan(args.path)
    if args.day is not None:
        print(json.dumps(export_day_brief(imported, args.day), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(imported["validation"], ensure_ascii=False, indent=2))
