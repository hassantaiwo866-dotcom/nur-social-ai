"""One private, resumable operator workflow for the 30-day Nūr campaign.

Flow: import campaign/day -> validate capability -> storyboard -> independent
critique -> AI imagery -> motion/assembly -> voice -> captions -> technical QA
-> versioned private review package -> manual platform handoffs -> local queue.
No publishing API is connected; every stage leaves a recoverable state.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from campaign_plan import (
    PLAN_DAYS, export_day_brief, import_actual_campaign_plan,
    is_actual_campaign_plan, validate_campaign_plan,
)
from media_rulebook import PILLARS
from platform_packaging import PLATFORM_SPECS, write_platform_packages
from production_reliability import (
    file_sha256, sanitize_diagnostic_text, save_checkpoint, utc_now,
)
from schedule_queue import enqueue, version_of, write_manual_handoff

ROOT = Path(__file__).resolve().parent
RENDERED_POST_TYPES = ("short_video", "single_poster", "carousel", "story")
REVIEWABLE_DECISIONS = ("pending", "approved", "needs_revision", "rejected")


def campaign_readiness_report(plan: Any, *, day: int | None = None) -> dict[str, Any]:
    """Identify unsupported or incomplete records before dispatch, without rewriting.

    When ``day`` is supplied, ``status`` reflects dispatchability of that day
    while ``overall_status`` keeps the full-plan verdict.
    """
    if is_actual_campaign_plan(plan):
        actual = import_actual_campaign_plan(plan)
        if day is not None:
            day_unsupported = [item for item in actual["unsupported"] if item.get("day") == day]
            day_incomplete = [item for item in actual["incomplete"] if item.get("day") == day]
            day_status = "ready" if not day_unsupported and not day_incomplete else "blocked"
            return {
                "status": day_status,
                "overall_status": actual["validation"]["status"],
                "day": day,
                "days": PLAN_DAYS,
                "start_date": actual["start_date"],
                "end_date": actual["end_date"],
                "source_sha256": actual["source_sha256"],
                "source_modified": False,
                "schema": actual["schema"],
                "supported_days": actual["supported_days"],
                "manual_only_days": actual["manual_only_days"],
                "pillar_counts": actual["pillar_counts"],
                "format_counts": actual["format_counts"],
                "platform_counts": actual["platform_counts"],
                "warnings": actual["warnings"],
                "unsupported": actual["unsupported"],
                "incomplete": actual["incomplete"],
                "day_unsupported": day_unsupported,
                "day_incomplete": day_incomplete,
                "publishing_connected": False,
            }
        return {
            "status": "ready" if not actual["unsupported"] and not actual["incomplete"] else "blocked",
            "overall_status": actual["validation"]["status"],
            "days": PLAN_DAYS,
            "start_date": actual["start_date"],
            "end_date": actual["end_date"],
            "source_sha256": actual["source_sha256"],
            "source_modified": False,
            "schema": actual["schema"],
            "supported_days": actual["supported_days"],
            "manual_only_days": actual["manual_only_days"],
            "pillar_counts": actual["pillar_counts"],
            "format_counts": actual["format_counts"],
            "platform_counts": actual["platform_counts"],
            "warnings": actual["warnings"],
            "unsupported": actual["unsupported"],
            "incomplete": actual["incomplete"],
            "publishing_connected": False,
        }
    try:
        validated = validate_campaign_plan(plan)
    except ValueError as error:
        return {
            "status": "blocked",
            "validation_error": sanitize_diagnostic_text(error, 300),
            "unsupported": [],
            "incomplete": [],
            "publishing_connected": False,
        }
    unsupported: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    capabilities = {
        "short_video": True,
        "single_poster": True,
        "carousel": True,
        "story": True,
        "founder_note": False,
    }
    by_day = {entry["day"]: entry for entry in validated["days"]}
    for day in range(1, PLAN_DAYS + 1):
        entry = by_day[day]
        if not capabilities.get(entry["post_type"], False):
            unsupported.append({
                "day": day, "field": "post_type", "value": entry["post_type"],
                "reason": "No complete renderer for this post type; do not dispatch.",
            })
        for platform in entry["platforms"]:
            if platform not in PLATFORM_SPECS:
                unsupported.append({
                    "day": day, "field": "platform", "value": platform,
                    "reason": "No manual packaging profile for this platform.",
                })
        if len(entry["brief"].strip()) < 40:
            incomplete.append({"day": day, "field": "brief", "reason": "Brief is too short for production."})
        if not entry.get("copy") and entry["post_type"] in ("carousel", "story", "founder_note"):
            incomplete.append({"day": day, "field": "copy", "reason": "Copy is required for caption-led formats."})
    return {
        "status": "ready" if not unsupported and not incomplete else "blocked",
        "days": PLAN_DAYS,
        "start_date": validated["start_date"],
        "pillar_counts": validated["validation"]["pillar_counts"],
        "warnings": validated["validation"]["warnings"],
        "unsupported": unsupported,
        "incomplete": incomplete,
        "publishing_connected": False,
    }


def _write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def _run_step(command: list[str], env: dict[str, str], *, sanitise: bool = True) -> tuple[int, str]:
    completed = subprocess.run(
        command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=3600,
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    if sanitise:
        output = sanitize_diagnostic_text(output, 4000)
    return completed.returncode, output


def _stage_done(state: dict[str, Any], name: str, digest: str,
                outputs: list[Path]) -> bool:
    recorded = state["stages"].get(name)
    return (
        recorded is not None
        and recorded.get("status") == "completed"
        and recorded.get("digest") == digest
        and all(path.is_file() for path in outputs)
    )


def run_operator_pipeline(
    *,
    plan_path: str | Path,
    day: int,
    run_id: str,
    workdir: str | Path,
    storyboard_path: str | Path | None = None,
    author_provider: str | None = None,
    environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Execute or resume one campaign day through the entire private flow."""
    root = Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / "pipeline_state.json"
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("run_id") != run_id:
            raise ValueError("Existing pipeline state belongs to a different run_id; use a fresh workdir.")
    else:
        state = {
            "run_id": sanitize_diagnostic_text(run_id, 120),
            "started_at": utc_now(),
            "updated_at": utc_now(),
            "status": "running",
            "stages": {},
            "publishing_connected": False,
            "secrets_exposed": False,
        }
        _write_state(state_path, state)

    env = dict(os.environ if environment is None else environment)
    env.update({
        "NUR_STUDIO_REQUEST_ID": run_id,
        "NUR_WORKDIR": str(root / "media"),
        "NUR_FREE_ONLY": "true",
        "NUR_STRICT_AI_MEDIA": "true",
        "NUR_APPROVED": "",
        "ENABLE_AGNES_VIDEO_GENERATION": "false",
        "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
    })
    if author_provider:
        env["NUR_STUDIO_AUTHOR_PROVIDER"] = author_provider

    def complete(name: str, digest: str, details: dict[str, Any] | None = None) -> None:
        state["stages"][name] = {
            "status": "completed", "digest": digest, "at": utc_now(),
            "details": details or {},
        }
        state["updated_at"] = utc_now()
        _write_state(state_path, state)

    def fail(name: str, error: object) -> dict[str, Any]:
        state["status"] = "failed"
        state["stages"][name] = {
            "status": "failed", "at": utc_now(),
            "error": sanitize_diagnostic_text(error, 500),
        }
        state["updated_at"] = utc_now()
        _write_state(state_path, state)
        return state

    plan_digest = file_sha256(plan_path)[:24]
    try:
        # Stage 1: import and capability validation (never rewrites the source plan).
        if not _stage_done(state, "campaign_import", plan_digest, [state_path]):
            raw = json.loads(Path(plan_path).read_text(encoding="utf-8"))
            report = campaign_readiness_report(raw, day=day)
            if report["status"] != "ready":
                raise ValueError("Campaign readiness blocked: " + json.dumps({
                    "day_unsupported": report.get("day_unsupported", report["unsupported"]),
                    "day_incomplete": report.get("day_incomplete", report["incomplete"]),
                }, ensure_ascii=False)[:500])
            brief = export_day_brief(raw, day)
            (root / "day_brief.json").write_text(
                json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            complete("campaign_import", plan_digest, {
                "day": day, "brief": brief,
                "readiness": {k: v for k, v in report.items() if k not in ("unsupported", "incomplete")},
            })
        brief = json.loads((root / "day_brief.json").read_text(encoding="utf-8"))

        # Stage 2: storyboard conversion (supplied blueprint) or private brief.
        storyboard_input = Path(storyboard_path) if storyboard_path else None
        storyboard_digest = file_sha256(storyboard_input)[:24] if storyboard_input else plan_digest + f":{day}"
        studio_plan = root / "studio_plan.json"
        if not _stage_done(state, "storyboard", storyboard_digest, [studio_plan]):
            if storyboard_input:
                blueprint_env = dict(env)
                blueprint_env["NUR_STUDIO_BLUEPRINT_JSON"] = storyboard_input.read_text(encoding="utf-8")
                blueprint_env["NUR_STUDIO_PLAN_OUTPUT"] = str(studio_plan)
                rc, output = _run_step([sys.executable, "-B", "studio_story_adapter.py"], blueprint_env)
                if rc != 0:
                    raise RuntimeError(f"Storyboard validation failed: {output[-400:]}")
                env["NUR_STUDIO_PLAN_PATH"] = str(studio_plan)
                env.pop("NUR_STUDIO_BRIEF", None)
            else:
                studio_plan.write_text(json.dumps({
                    "campaign_day": day, "pillar": brief["pillar"],
                    "brief": brief["brief"], "author_provider": author_provider,
                }, ensure_ascii=False, indent=2), encoding="utf-8")
                env["NUR_STUDIO_BRIEF"] = brief["brief"]
            complete("storyboard", storyboard_digest)
        if not storyboard_input and not env.get("NUR_STUDIO_BRIEF"):
            env["NUR_STUDIO_BRIEF"] = brief["brief"]

        # Stage 3: single strict-AI production run (checkpointed, resume-safe).
        media_digest = version_of({"day": day, "storyboard": storyboard_digest})
        expected_media = [
            ROOT / "output" / "nur_post.png",
            ROOT / "output" / "nur_reel.mp4",
            ROOT / "output" / "latest_post.json",
            ROOT / "output" / "production_run.json",
        ]
        if not _stage_done(state, "media_production", media_digest, expected_media):
            rc, output = _run_step([sys.executable, "-B", "nur_generator.py"], env)
            if rc != 0:
                return fail("media_production", output or "nur_generator exited non-zero")
            complete("media_production", media_digest,
                     {"checkpoint": str(root / "media" / "checkpoint.json")})

        # Stage 4: QA gate and versioned review snapshot.
        package = json.loads((ROOT / "output" / "latest_post.json").read_text(encoding="utf-8"))
        run_manifest = json.loads((ROOT / "output" / "production_run.json").read_text(encoding="utf-8"))
        if (package.get("qa") or {}).get("status") != "passed":
            return fail("qa_gate", "Technical QA did not pass; no review package created.")
        review_dir = root / "review" / "v1"
        review_dir.mkdir(parents=True, exist_ok=True)
        for name in ("nur_post.png", "nur_reel.mp4", "latest_post.json", "production_run.json", "studio_storyboard.json"):
            source = ROOT / "output" / name
            if source.is_file():
                shutil.copy2(source, review_dir / name)
        asset_manifest = {
            "files": {
                name: {"sha256": file_sha256(review_dir / name), "bytes": (review_dir / name).stat().st_size}
                for name in sorted(path.name for path in review_dir.iterdir() if path.is_file())
            },
            "assets": package.get("assets", []),
            "day": day,
            "run_id": run_id,
            "review_state": "pending_human_review",
            "publishing_connected": False,
        }
        (review_dir / "asset_manifest.json").write_text(
            json.dumps(asset_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        complete("qa_and_review_snapshot", media_digest,
                 {"review_dir": str(review_dir), "qa": package["qa"]["status"]})

        # Stage 5: manual platform handoffs + local queue entries.
        handoff_dir = root / "handoff"
        write_platform_packages(package, handoff_dir, platforms=tuple(brief["platforms"]), allow_draft=True)
        queue_path = root / "schedule_queue.json"
        package_version = version_of(asset_manifest["files"])
        for platform in brief["platforms"]:
            platform_package = json.loads((handoff_dir / f"{platform}.json").read_text(encoding="utf-8"))
            handoff_file = write_manual_handoff(
                platform_package, platform,
                {"video": str(review_dir / "nur_reel.mp4"), "poster": str(review_dir / "nur_post.png")},
                handoff_dir / f"{platform}_handoff.md",
            )
            enqueue(
                queue_path, item_id=f"day-{day}-{run_id}", item_version=package_version,
                planned_time=f"2027-01-{day:02d}T09:00:00+01:00",
                target_platform=platform, approval_state="pending",
                manual_handoff_path=str(handoff_file),
            )
        complete("manual_handoff_and_queue", package_version,
                 {"platforms": brief["platforms"], "queue": str(queue_path)})

        state["status"] = "awaiting_human_review"
        state["updated_at"] = utc_now()
        state["review_state"] = "pending_human_review"
        state["provider_trace"] = run_manifest.get("provider_trace", [])
        state["asset_manifest"] = str(review_dir / "asset_manifest.json")
        state["qa_report"] = package["qa"]
        state["outputs"] = {
            "poster": str(review_dir / "nur_post.png"),
            "video": str(review_dir / "nur_reel.mp4"),
            "package_metadata": str(review_dir / "latest_post.json"),
            "production_run": str(review_dir / "production_run.json"),
            "handoff": str(handoff_dir),
            "schedule_queue": str(queue_path),
        }
        _write_state(state_path, state)
        return state
    except Exception as error:
        return fail("pipeline", error)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one private Nūr campaign day end to end")
    parser.add_argument("--plan", required=True, help="Path to the validated 30-day campaign plan JSON")
    parser.add_argument("--day", type=int, required=True, help="Campaign day 1-30")
    parser.add_argument("--run-id", required=True, help="Stable production run ID for resume")
    parser.add_argument("--workdir", required=True, help="Persistent private work directory")
    parser.add_argument("--storyboard", help="Optional reviewed Studio storyboard JSON")
    parser.add_argument("--author-provider", choices=("gemini", "groq"))
    args = parser.parse_args()
    state = run_operator_pipeline(
        plan_path=args.plan, day=args.day, run_id=args.run_id,
        workdir=args.workdir, storyboard_path=args.storyboard,
        author_provider=args.author_provider,
    )
    print(json.dumps({
        "run_id": state["run_id"], "status": state["status"],
        "stages": {name: item["status"] for name, item in state["stages"].items()},
        "outputs": state.get("outputs"), "publishing_connected": False,
    }, ensure_ascii=False, indent=2))
    if state["status"] not in ("awaiting_human_review",):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
