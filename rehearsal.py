"""Deterministic Day 1/4/6 rehearsal harness and scheduling/retry documentation.

Rehearsals exercise offline handoff, gate and ledger flows using supplied
private artifacts. They do not call paid services, publish, create scheduled
jobs, or certify visual quality or pronunciation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from campaign_plan import REHEARSAL_DAYS, export_day_brief, validate_campaign_plan
from human_review import validate_review_submission
from platform_packaging import prepare_platform_package
from production_reliability import sanitize_diagnostic_text
from results_ledger import append_result, build_result_entry, summarize_learning
from review_workflow import build_regeneration_request

STRICT_ENV_NAMES = (
    "GEMINI_API_KEY", "GROQ_API_KEY",
    "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_FREE_PLAN_CONFIRMED", "ENABLE_CLOUDFLARE_IMAGE_GENERATION",
    "CLOUDFLARE_MAX_IMAGES_PER_RUN", "NUR_STRICT_AI_MEDIA", "NUR_FREE_ONLY",
)


def _read_json(path: str | Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Rehearsal input must be a JSON object.")
    return data


def strict_environment_checklist(environ: dict[str, Any]) -> dict[str, Any]:
    """Report presence and expected non-secret settings without exposing values."""
    present = {name: bool(str(environ.get(name) or "").strip()) for name in STRICT_ENV_NAMES}
    expected = {
        "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
        "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
        "NUR_STRICT_AI_MEDIA": "true",
        "NUR_FREE_ONLY": "true",
        "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
    }
    settings = {
        name: str(environ.get(name) or "").strip().lower() == value
        for name, value in expected.items()
    }
    credentials = {
        name: present[name]
        for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")
    }
    ready = all(credentials.values()) and all(settings.values())
    return {
        "credentials_present": credentials,
        "expected_settings": settings,
        "ready_for_strict_ai_run": ready,
        "secrets_exposed": False,
        "publishing_connected": False,
    }


def planned_schedule(plan: dict[str, Any]) -> dict[str, Any]:
    """Return a proposed calendar with no jobs created and no publishing connected."""
    validated = validate_campaign_plan(plan)
    days = []
    for entry in validated["days"]:
        days.append({
            "day": entry["day"],
            "scheduled_date": entry.get("scheduled_date"),
            "pillar": entry["pillar"],
            "platforms": entry["platforms"],
            "rehearsal": entry["rehearsal"],
            "requires_human_review": True,
            "publishing_connected": False,
        })
    return {
        "name": validated["name"],
        "start_date": validated.get("start_date"),
        "days": days,
        "cron_reference": "0 9 * * 1,3,5 (existing nur_schedule.yml; unchanged)",
        "retry_policy": (
            "Provider HTTP 429/5xx and transient timeouts use bounded retries with "
            "exponential backoff in nur_generator.py; quota or critique failures stop "
            "the private production run and upload a sanitised manifest. There is no "
            "automatic replay, publishing or silent fallback to paid providers."
        ),
        "scheduling_connected": False,
        "publishing_connected": False,
    }


def continuity_metadata_check(production_run: dict[str, Any]) -> dict[str, Any]:
    """Check recorded story-mode metadata only; never certify visual quality."""
    story = production_run.get("story_mode") if isinstance(production_run.get("story_mode"), dict) else {}
    checks = {
        "original_character_story": story.get("mode") == "original_character_story",
        "original_only_sourcing": story.get("visual_source_policy") == "original_only",
        "cloudflare_reference_ready": story.get("reference_status") == "cloudflare_klein_reference_ready",
        "reference_conditioned_scenes": story.get("scene_visual_source") == "reference_conditioned",
        "no_stock_assets": not any(
            item.get("media_type") in ("stock_video", "stock_photograph")
            for item in production_run.get("asset_attributions", [])
        ),
    }
    return {
        "checks": checks,
        "passed": all(checks.values()),
        "metadata_only": True,
        "visual_quality_certified": False,
        "human_review_required": True,
    }


def run_rehearsal(day: int, *, plan: dict[str, Any],
                  production_run: dict[str, Any] | None = None,
                  package: dict[str, Any] | None = None,
                  submission: dict[str, Any] | None = None,
                  environ: dict[str, Any] | None = None,
                  ledger_path: str | Path | None = None) -> dict[str, Any]:
    """Run one offline Day 1, 4 or 6 rehearsal and return a structured report."""
    if day not in REHEARSAL_DAYS:
        raise ValueError("Rehearsal day must be 1, 4 or 6.")
    validated = validate_campaign_plan(plan)
    brief = export_day_brief(validated, day)
    report: dict[str, Any] = {
        "day": day,
        "brief": brief,
        "status": "passed",
        "publishing_connected": False,
        "scheduling_connected": False,
        "visual_quality_certified": False,
        "human_review_required": True,
        "checks": {},
    }
    if day == 1:
        report["checks"]["environment"] = strict_environment_checklist(environ or {})
        if not report["checks"]["environment"]["ready_for_strict_ai_run"]:
            report["status"] = "attention_required"
        report["checks"]["schedule"] = planned_schedule(validated)
        report["checks"]["manual_packaging"] = {
            platform: prepare_platform_package(package or {
                "qa": {"status": "passed"}, "human_review": {"decision": "pending"},
                "video_caption": "Choose one small next step. #Nūr",
            }, platform, allow_draft=True)["publish_action"]
            for platform in ("tiktok", "instagram", "youtube_shorts", "facebook", "linkedin", "reddit")
        }
    elif day == 4:
        if production_run is None:
            raise ValueError("Day 4 rehearsal needs a private production_run.json.")
        report["checks"]["continuity_metadata"] = continuity_metadata_check(production_run)
        if not report["checks"]["continuity_metadata"]["passed"]:
            report["status"] = "attention_required"
    else:
        if package is None or submission is None:
            raise ValueError("Day 6 rehearsal needs a private package and a review submission.")
        result = validate_review_submission(submission)
        regeneration = build_regeneration_request(package, submission, result)
        report["checks"]["review_decision"] = result["decision"]
        report["checks"]["regeneration_required"] = regeneration is not None
        if regeneration is not None:
            report["checks"]["regeneration_areas"] = regeneration["revision_areas"]
        if result["decision"] == "approved":
            effective_package = dict(package)
            effective_package["human_review"] = {**result, "decision": "approved"}
            report["checks"]["platform_packaging"] = {
                platform: prepare_platform_package(effective_package, platform)["publish_action"]
                for platform in ("tiktok", "instagram", "youtube_shorts", "facebook", "linkedin", "reddit")
            }
        if ledger_path is not None:
            entry = build_result_entry(
                topic=sanitize_diagnostic_text(package.get("topic") or "rehearsal", 120),
                status="not_published", campaign_day=day,
                notes="Day 6 rehearsal entry; no publication occurred.",
            )
            append_result(ledger_path, entry)
            report["checks"]["results_summary"] = summarize_learning(ledger_path)
    return report


def write_rehearsal_report(report: dict[str, Any], path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination
