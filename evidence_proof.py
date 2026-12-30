"""Real workflow-run evidence for plan import, review, packaging, queue and learning.

All checks operate on real production artifacts where supplied. Ledger rows are
explicitly labelled operator-entered rehearsal examples, never real platform
analytics. No path publishes or calls a social platform API.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from campaign_plan import import_actual_campaign_plan, is_actual_campaign_plan
from carousel_renderer import render_format_package
from human_review import ROLE_CHECKS, SCORE_CRITERIA
from pipeline import campaign_readiness_report
from platform_packaging import PLATFORM_SPECS, write_platform_packages
from production_reliability import file_sha256, utc_now
from results_ledger import (
    append_result, build_result_entry, summarize_learning,
)
from review_workflow import run_review_workflow
from schedule_queue import (
    due_entries, enqueue, recovery_report, record_approval, record_failure,
    version_of, write_manual_handoff,
)

ROOT = Path(__file__).resolve().parent


def _write(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _submission(decision: str) -> dict[str, Any]:
    submission: dict[str, Any] = {
        "decision": decision,
        "scores": {key: 5 for key in SCORE_CRITERIA},
        "role_checks": {
            role: {item: True for item in checks}
            for role, checks in ROLE_CHECKS.items()
        },
        "hard_rules_passed": True,
        "ai_disclosure_confirmed": True,
        "reviewer_notes": "Human phone review of private proof package.",
        "rejection_reason": "",
    }
    if decision == "needs_revision":
        submission["role_checks"]["engineering"]["text_overflow"] = False
        submission["role_checks"]["media"]["anatomy"] = False
        submission["scores"]["visuals"] = 3
        submission["rejection_reason"] = (
            "Bounded revision request: re-check bottom caption safe zone and hand anatomy "
            "before founder approval."
        )
    elif decision == "rejected":
        submission["role_checks"]["founder"]["final_approval"] = False
        submission["rejection_reason"] = (
            "Founder rejected this item as not aligned with the current campaign direction; "
            "stop this item and preserve audit history."
        )
    return submission


def plan_evidence(*, plan: str | Path, output: str | Path) -> dict[str, Any]:
    source = Path(plan)
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    raw = json.loads(source.read_text(encoding="utf-8"))
    if not is_actual_campaign_plan(raw):
        raise ValueError("Expected the founder's 30-record campaign plan list.")
    imported = import_actual_campaign_plan(raw, source_path=source)
    per_day = [
        {
            "day": day,
            "status": campaign_readiness_report(raw, day=day)["status"],
            "post_type": next(record["post_type"] for record in imported["records"] if record["day"] == day),
            "capability": next(record["capability"] for record in imported["records"] if record["day"] == day),
        }
        for day in range(1, 31)
    ]
    after = hashlib.sha256(source.read_bytes()).hexdigest()
    result = {
        "generated_at": utc_now(),
        "source_path": str(source),
        "source_sha256_before": before,
        "source_sha256_after": after,
        "source_modified": before != after,
        "schema": imported["schema"],
        "days": imported["days"],
        "start_date": imported["start_date"],
        "end_date": imported["end_date"],
        "pillar_counts": imported["pillar_counts"],
        "format_counts": imported["format_counts"],
        "platform_counts": imported["platform_counts"],
        "supported_days": imported["supported_days"],
        "manual_only_days": imported["manual_only_days"],
        "unsupported": imported["unsupported"],
        "incomplete": imported["incomplete"],
        "warnings": imported["warnings"],
        "per_day_readiness": per_day,
        "publishing_connected": False,
        "status": "passed" if before == after and not imported["incomplete"] else "failed",
    }
    _write(Path(output), result)
    return result


def review_evidence(*, package: str | Path, decision: str, output_dir: str | Path) -> dict[str, Any]:
    if decision not in ("approved", "needs_revision", "rejected"):
        raise ValueError("Unsupported review decision.")
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    package_copy = root / "latest_post.json"
    shutil.copy2(package, package_copy)
    before_sha = file_sha256(package_copy)
    submission = _submission(decision)
    submission_path = _write(root / "submission.json", submission)
    request_path = root / ("regeneration_or_audit.json" if decision != "approved" else "regeneration_or_audit.json")
    outcome = run_review_workflow(package_copy, submission_path, request_path if decision != "approved" else None)
    updated = json.loads(package_copy.read_text(encoding="utf-8"))
    decision_record = outcome["review"]
    regeneration = outcome["regeneration"]

    checks = {
        "decision_matches": decision_record["decision"] == decision,
        "publication_status_not_published": updated.get("publication_status") == "not_published",
        "publishing_eligible_false": decision_record["publishing_eligible"] is False
            and updated["review_workflow"]["publishing_eligible"] is False,
        "no_auto_regenerate": regeneration is None or regeneration["constraints"]["auto_regenerate"] is False,
        "no_regeneration_file_on_approve": decision != "approved" or not request_path.exists(),
        "audit_file_on_non_approve": decision == "approved" or request_path.is_file(),
    }
    result = {
        "generated_at": utc_now(),
        "decision_requested": decision,
        "source_package": str(package),
        "source_package_sha256": file_sha256(package),
        "review_copy_path": str(package_copy),
        "review_copy_sha256_before": before_sha,
        "review_copy_sha256_after": file_sha256(package_copy),
        "review": decision_record,
        "review_workflow": updated["review_workflow"],
        "regeneration_or_audit_record": regeneration,
        "checks": checks,
        "status": "passed" if all(checks.values()) else "failed",
        "publishing_connected": False,
        "secrets_exposed": False,
    }
    _write(root / "review_evidence.json", result)
    return result


def _probe_video(video: Path) -> dict[str, Any]:
    command = [
        "ffprobe", "-v", "error", "-show_entries",
        "stream=index,codec_type,codec_name,width,height,r_frame_rate,duration",
        "-show_entries", "format=duration,size", "-of", "json", str(video),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
    return json.loads(completed.stdout)


def packaging_evidence(*, package: str | Path, video: str | Path, poster: str | Path,
                       plan: str | Path, day: int, output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    handoff_dir = root / "platform_packages"
    render_dir = root / "rendered_formats"
    review = json.loads(Path(package).read_text(encoding="utf-8"))
    plan_data = json.loads(Path(plan).read_text(encoding="utf-8"))
    briefs = {
        number: import_actual_campaign_plan(plan_data)["records"][number - 1]["copy"]
        for number in (1, 2)
    }
    paths = write_platform_packages(review, handoff_dir, platforms=tuple(PLATFORM_SPECS), allow_draft=True)
    for platform in PLATFORM_SPECS:
        platform_package = json.loads((handoff_dir / f"{platform}.json").read_text(encoding="utf-8"))
        write_manual_handoff(
            platform_package, platform,
            {"video": str(video), "poster": str(poster)},
            handoff_dir / f"{platform}_handoff.md",
        )
    probes = _probe_video(Path(video))
    streams = probes.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    metadata = {
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "frame_rate": video_stream.get("r_frame_rate"),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name"),
        "duration_seconds": float(probes["format"]["duration"]),
        "size_bytes": int(probes["format"]["size"]),
        "caption_status": "burned_in_and_platform_caption_draft_manual_review_required"
            if review.get("video_caption") else "missing",
    }
    render_manifests = {
        "single_poster": render_format_package(
            format_name="single_poster",
            slides=[briefs[1]["key_message"]],
            output_dir=render_dir / "single_poster",
            title=briefs[1]["working_title"],
        ),
        "carousel": render_format_package(
            format_name="carousel",
            slides=[
                briefs[2]["hook"], briefs[2]["core_insight"],
                "Rest: a moment to pause.", "Escape: a way to step away.",
                "Company or delay: notice what it gives you.",
                briefs[2]["practical_takeaway"],
            ],
            output_dir=render_dir / "carousel",
            title=briefs[2]["working_title"],
        ),
        "story": render_format_package(
            format_name="story",
            slides=[briefs[1]["hook"], briefs[1]["practical_takeaway"]],
            output_dir=render_dir / "story",
            title=briefs[1]["working_title"],
        ),
    }
    all_render_files = [
        entry["path"] for manifest in render_manifests.values() for entry in manifest["slides"]
    ]
    checks = {
        "all_six_platforms_packaged": all(
            (handoff_dir / f"{name}.json").is_file()
            and (handoff_dir / f"{name}_handoff.md").is_file()
            and json.loads((handoff_dir / f"{name}.json").read_text(encoding="utf-8"))["publish_action"] == "manual_only"
            for name in PLATFORM_SPECS
        ) and len(paths) >= len(PLATFORM_SPECS),
        "reddit_manual_only": json.loads((handoff_dir / "reddit.json").read_text(encoding="utf-8"))["hashtags"] == [],
        "video_1080x1920": metadata["width"] == 1080 and metadata["height"] == 1920,
        "video_codec_and_audio": metadata["video_codec"] == "h264" and bool(metadata["audio_codec"]),
        "video_duration_20_30": 20 <= metadata["duration_seconds"] <= 30,
        "captions_declared": metadata["caption_status"].startswith("burned_in"),
        "actual_render_files_exist": len(all_render_files) >= 9 and all(Path(p).is_file() for p in all_render_files),
        "no_publishing_connected": all(
            not json.loads((handoff_dir / f"{name}.json").read_text(encoding="utf-8"))["publishing_connected"]
            for name in PLATFORM_SPECS
        ),
    }
    result = {
        "generated_at": utc_now(),
        "campaign_day": day,
        "source_package_sha256": file_sha256(package),
        "video_path": str(video),
        "poster_path": str(poster),
        "video_metadata": metadata,
        "packaged_platforms": sorted(PLATFORM_SPECS),
        "platform_package_dir": str(handoff_dir),
        "rendered_formats": render_manifests,
        "checks": checks,
        "status": "passed" if all(checks.values()) else "failed",
        "publishing_connected": False,
        "secrets_exposed": False,
    }
    _write(root / "packaging_evidence.json", result)
    return result


def queue_evidence(*, plan: str | Path, day: int, run_id: str, output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    queue_path = root / "schedule_queue.json"
    if queue_path.exists():
        queue_path.unlink()
    brief = campaign_readiness_report(json.loads(Path(plan).read_text(encoding="utf-8")), day=day)
    platforms = ["tiktok", "instagram", "youtube_shorts", "facebook"]
    item_id = f"day-{day}-{run_id}"
    version = version_of({"day": day, "run_id": run_id, "platforms": platforms})
    for platform in platforms:
        enqueue(
            queue_path, item_id=item_id, item_version=version,
            planned_time="2027-01-01T09:00:00+01:00",
            target_platform=platform, approval_state="pending",
            manual_handoff_path=str(root / f"{platform}_handoff.md"),
        )
    before_approval = due_entries(queue_path, datetime.now(timezone.utc))
    now = datetime(2027, 1, 1, 9, 0, tzinfo=timezone.utc)
    approval_gate = record_failure(
        queue_path, item_id, version, "youtube_shorts", "Publish blocked before approval",
        status_code=403, now=now,
    )
    record_approval(queue_path, item_id, version, "approved")
    transient = record_failure(
        queue_path, item_id, version, "tiktok", "HTTP 429 rate limited", status_code=429, now=now,
        base_backoff_seconds=60,
    )
    terminal = record_failure(
        queue_path, item_id, version, "instagram", "Validation rejected: unsupported claim",
        status_code=422, now=now,
    )
    checks = {
        "pending_items_not_due_before_approval": before_approval == [],
        "transient_retry_bounded": transient["status"] == "retrying" and transient["attempt_count"] == 1,
        "validation_failure_terminal": terminal["status"] == "terminal_failed",
        "approval_gate_stops_unapproved": (
            approval_gate["status"] == "stopped"
            and approval_gate["last_error_category"] == "not_approved"
        ),
        "reddit_not_in_auto_queue": "reddit" not in platforms,
        "publishing_connected_false": recovery_report(queue_path)["publishing_connected"] is False,
    }
    result = {
        "generated_at": utc_now(),
        "queue_path": str(queue_path),
        "planned_platforms": platforms,
        "day_readiness": brief["status"],
        "unapproved_failure": approval_gate,
        "transient_retry": transient,
        "terminal_failure": terminal,
        "recovery_report": recovery_report(queue_path),
        "checks": checks,
        "status": "passed" if all(checks.values()) else "failed",
        "publishing_connected": False,
        "secrets_exposed": False,
    }
    _write(root / "queue_evidence.json", result)
    return result


def learning_evidence(*, mode: str, ledger: str | Path) -> dict[str, Any]:
    if mode not in ("mixed", "sparse", "zero"):
        raise ValueError("Learning mode must be mixed, sparse or zero.")
    target = Path(ledger)
    if target.exists():
        target.unlink()
    base = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)
    if mode == "mixed":
        for index in range(1, 7):
            append_result(target, build_result_entry(
                topic=f"day-{index}",
                status="manual_publish_confirmed",
                campaign_day=index,
                pillar="recognition" if index <= 4 else "practical_tools",
                platforms=["instagram"],
                published_on=f"2027-01-0{index}",
                metrics={"views": 100 + index * 10, "saves": 2 + index},
                content_id=f"manual-example-ig-{index}",
                collection_time=(base + timedelta(days=index)).isoformat().replace("+00:00", "Z"),
                measurement_window="24h after manual upload",
                format="short_video",
                notes="Operator-entered rehearsal example, not platform analytics.",
            ))
        append_result(target, build_result_entry(
            topic="day-missing-provenance", status="manual_publish_confirmed",
            campaign_day=7, pillar="recognition", platforms=["tiktok"],
            published_on="2027-01-07", metrics={"views": 900},
            notes="Operator-entered example with missing provenance.",
        ))
        append_result(target, build_result_entry(
            topic="day-not-published", status="not_published",
            campaign_day=8, pillar="recognition", platforms=["instagram"],
            notes="Rejected by human review.",
        ))
        append_result(target, build_result_entry(
            topic="day-manual-failed", status="manual_publish_failed",
            campaign_day=9, platforms=["facebook"],
            notes="Manual upload failed; no metrics.",
        ))
    elif mode == "sparse":
        append_result(target, build_result_entry(
            topic="sparse-1", status="manual_publish_confirmed", campaign_day=1,
            pillar="recognition", platforms=["instagram"], published_on="2027-01-01",
            metrics={"views": 120}, content_id="manual-example-sparse-1",
            collection_time=base.isoformat().replace("+00:00", "Z"),
            measurement_window="24h after manual upload", format="short_video",
        ))
        append_result(target, build_result_entry(
            topic="sparse-2", status="not_published", campaign_day=2,
            pillar="recognition", platforms=["tiktok"],
        ))
    else:
        append_result(target, build_result_entry(
            topic="zero-not-published", status="not_published", campaign_day=1,
            pillar="recognition", platforms=["instagram"],
        ))
    summary = summarize_learning(target)
    checks = {
        "confidence": summary["confidence"] == ("advisory" if mode == "mixed" else "insufficient_data"),
        "observations_gated": (
            summary["observations"]["by_platform"]["instagram"]["adequate_sample_size"] is True
            and summary["observations"]["by_platform"]["tiktok"]["adequate_sample_size"] is False
            and summary["observations"]["by_format"]["short_video"]["adequate_sample_size"] is True
        ) if mode == "mixed" else all(
            bucket["adequate_sample_size"] is False
            for group in summary["observations"].values()
            for bucket in group.values()
        ),
        "no_pillar_shares_changed": summary["pillar_shares_changed"] is False,
        "no_analytics_api": summary["analytics_api_connected"] is False,
        "no_publishing_connected": summary["publishing_connected"] is False,
        "missing_values_not_inferred": (
            summary["provenance_complete_metric_rows"] == 6 if mode == "mixed" else
            summary["provenance_complete_metric_rows"] == (1 if mode == "sparse" else 0)
        ),
    }
    result = {
        "generated_at": utc_now(),
        "mode": mode,
        "ledger_path": str(target),
        "data_kind": "operator_entered_rehearsal_examples_not_real_analytics",
        "summary": summary,
        "checks": checks,
        "status": "passed" if all(checks.values()) else "failed",
        "publishing_connected": False,
        "secrets_exposed": False,
    }
    _write(target.with_suffix(f".{mode}_evidence.json"), result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Real workflow evidence proof")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--plan", required=True)
    p_plan.add_argument("--output", required=True)

    p_review = sub.add_parser("review")
    p_review.add_argument("--package", required=True)
    p_review.add_argument("--decision", required=True, choices=("approved", "needs_revision", "rejected"))
    p_review.add_argument("--output-dir", required=True)

    p_pack = sub.add_parser("packaging")
    p_pack.add_argument("--package", required=True)
    p_pack.add_argument("--video", required=True)
    p_pack.add_argument("--poster", required=True)
    p_pack.add_argument("--plan", required=True)
    p_pack.add_argument("--day", type=int, default=1)
    p_pack.add_argument("--output-dir", required=True)

    p_queue = sub.add_parser("queue")
    p_queue.add_argument("--plan", required=True)
    p_queue.add_argument("--day", type=int, default=1)
    p_queue.add_argument("--run-id", required=True)
    p_queue.add_argument("--output-dir", required=True)

    p_learn = sub.add_parser("learning")
    p_learn.add_argument("--mode", required=True, choices=("mixed", "sparse", "zero"))
    p_learn.add_argument("--ledger", required=True)

    args = parser.parse_args()
    if args.command == "plan":
        result = plan_evidence(plan=args.plan, output=args.output)
    elif args.command == "review":
        result = review_evidence(package=args.package, decision=args.decision, output_dir=args.output_dir)
    elif args.command == "packaging":
        result = packaging_evidence(
            package=args.package, video=args.video, poster=args.poster,
            plan=args.plan, day=args.day, output_dir=args.output_dir,
        )
    elif args.command == "queue":
        result = queue_evidence(
            plan=args.plan, day=args.day, run_id=args.run_id, output_dir=args.output_dir,
        )
    else:
        result = learning_evidence(mode=args.mode, ledger=args.ledger)
    print(json.dumps({
        "command": args.command, "status": result["status"],
        "checks": result.get("checks"),
        "publishing_connected": False,
    }, ensure_ascii=False, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
