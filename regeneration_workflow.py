"""Explicit, targeted regeneration of a private Nūr review package.

Request-changes records a bounded revision request; this module executes only
the stages mapped to those revision areas when the human explicitly asks for
regeneration. Previous versions are preserved in versioned directories, no
publishing is connected, and live provider stages fail closed with a recoverable
blocked status rather than reusing stale assets or claiming phantom success.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

from carousel_renderer import render_format_package
from production_reliability import file_sha256, sanitize_diagnostic_text, utc_now
from provider_orchestrator import adapter_available
from review_submission import apply_review  # noqa: F401 - keeps review gate contract explicit

ROOT = Path(__file__).resolve().parent

AREA_TO_STAGE: dict[str, str] = {
    "visual_revision": "image_generation",
    "visual_continuity_revision": "image_generation",
    "audio_revision": "voice_and_audio",
    "caption_and_overlay_revision": "captions_and_packaging",
    "technical_revision": "captions_and_packaging",
    "brand_consistency_revision": "captions_and_packaging",
    "copy_and_hook_revision": "captions_and_packaging",
    "audience_fit_revision": "captions_and_packaging",
    "payoff_revision": "captions_and_packaging",
    "pacing_revision": "captions_and_packaging",
    "accuracy_and_approval_revision": "captions_and_packaging",
    "human_flagged_revision": "captions_and_packaging",
}

ALL_STAGES = ("storyboard", "image_generation", "motion_and_assembly",
              "voice_and_audio", "captions_and_packaging", "qa_and_review")


def plan_regeneration(request: dict[str, Any]) -> dict[str, Any]:
    """Map a human-authored revision request to the smallest affected stage set."""
    if not isinstance(request, dict):
        raise ValueError("Regeneration request must be an object.")
    constraints = request.get("constraints") or {}
    if constraints.get("auto_regenerate") is not False:
        raise ValueError("Refusing regeneration without auto_regenerate=false.")
    if request.get("request_type") not in ("regeneration_required", "rejection_audit_stopped"):
        raise ValueError("Unsupported regeneration request type.")
    areas = [str(area) for area in (request.get("revision_areas") or [])]
    stages: list[str] = []
    for area in areas:
        stage = AREA_TO_STAGE.get(area, "captions_and_packaging")
        if stage not in stages:
            stages.append(stage)
    if not stages:
        stages = ["captions_and_packaging"]
    return {
        "request_type": request["request_type"],
        "decision": request.get("decision"),
        "revision_areas": areas,
        "reason": sanitize_diagnostic_text(request.get("reason") or "", 1000),
        "regenerate_stages": stages,
        "reuse_stages": [stage for stage in ALL_STAGES if stage not in stages],
        "stop_item": constraints.get("stop_item") is True,
        "publishing_eligible": False,
        "publishing_connected": False,
    }


def _validate_confirmation(confirmation: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(confirmation, dict):
        raise ValueError("An explicit user confirmation object is required.")
    if confirmation.get("explicit_user_request") is not True:
        raise ValueError("Regeneration requires an explicit user request.")
    reason = sanitize_diagnostic_text(confirmation.get("reason") or "", 1000).strip()
    if not reason:
        raise ValueError("Regeneration requires a human-authored reason.")
    requested_by = sanitize_diagnostic_text(confirmation.get("requested_by") or "", 120).strip()
    if not requested_by:
        raise ValueError("Regeneration requires a named requester.")
    if plan["stop_item"] and confirmation.get("explicit_override_of_rejection") is not True:
        raise ValueError("Rejected items are stopped; explicit founder override is required to regenerate.")
    return {
        "explicit_user_request": True,
        "reason": reason,
        "requested_by": requested_by,
        "override_of_rejection": plan["stop_item"],
    }


def _version_dirs(root: Path) -> list[Path]:
    return sorted((path for path in root.glob("v*") if path.is_dir() and path.name[1:].isdigit()),
                  key=lambda path: int(path.name[1:]))


def _snapshot_previous(source_package: Path, root: Path) -> Path:
    existing = _version_dirs(root)
    if existing:
        return existing[-1]
    previous = root / "v1"
    previous.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_package, previous / "latest_post.json")
    for name in ("nur_reel.mp4", "nur_post.png", "production_run.json", "asset_manifest.json"):
        sibling = source_package.parent / name
        if sibling.is_file():
            shutil.copy2(sibling, previous / name)
    return previous


def _caption_slides(package: dict[str, Any], reason: str) -> tuple[str, list[str]]:
    """Derive short, validated caption-led slides from the reviewed package."""
    title = sanitize_diagnostic_text(str(package.get("topic") or "One small next step"), 80)
    title = title.replace("-", " ").strip().title() or "One small next step"
    source = " ".join(str(package.get(key) or "") for key in ("image_caption", "video_caption"))
    source = sanitize_diagnostic_text(" ".join(source.split()), 1200)
    sentences = [part.strip() for part in source.replace("!", ".").replace("?", ".").split(".") if part.strip()]
    slides: list[str] = []
    for sentence in sentences:
        while len(sentence) > 140:
            cut = sentence.rfind(" ", 0, 140)
            cut = cut if cut > 60 else 140
            slides.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            slides.append(sentence)
        if len(slides) >= 6:
            break
    if not slides:
        slides = ["Name what you were looking for.", "Choose one small next step."]
    if reason and len(slides) < 6:
        slides.append("Revision noted and reviewed by a human.")
    return title, slides[:6]


def _render_packaging_stage(package: dict[str, Any], version_dir: Path, reason: str) -> dict[str, Any]:
    title, slides = _caption_slides(package, reason)
    render_root = version_dir / "rendered_formats"
    manifests = {
        "single_poster": render_format_package(
            format_name="single_poster", slides=[slides[0]],
            output_dir=render_root / "single_poster", title=title,
        ),
        "carousel": render_format_package(
            format_name="carousel", slides=slides,
            output_dir=render_root / "carousel", title=title,
        ),
        "story": render_format_package(
            format_name="story", slides=slides[:2],
            output_dir=render_root / "story", title=title,
        ),
    }
    files = [entry["path"] for manifest in manifests.values() for entry in manifest["slides"]]
    return {
        "status": "regenerated",
        "execution": "deterministic_local_render",
        "live_provider_calls": 0,
        "renders": {key: manifests[key].get("manifest_path") or
                    str(render_root / key / f"{key}_manifest.json") for key in manifests},
        "files": files,
        "verified_files": all(Path(path).is_file() for path in files),
    }


def _checkpoint_status(workdir: str | Path | None, environ: dict[str, str]) -> dict[str, Any]:
    checkpoint = Path(workdir) / "checkpoint.json" if workdir else None
    has_checkpoint = bool(checkpoint and checkpoint.is_file())
    cloudflare_ok = adapter_available("cloudflare_klein", environ)[0]
    groq_ok = adapter_available("groq_text", environ)[0]
    return {
        "checkpoint_path": str(checkpoint) if checkpoint else None,
        "checkpoint_present": has_checkpoint,
        "cloudflare_eligible": cloudflare_ok,
        "edge_tts_eligible": True,
        "text_author_eligible": groq_ok or adapter_available("gemini_text", environ)[0],
    }


def _run_live_stage(stage: str, *, package: dict[str, Any], version_dir: Path,
                    workdir: str | Path | None, environ: dict[str, str]) -> dict[str, Any]:
    """Re-run a live provider stage using the existing checkpoint; never fake success."""
    status = _checkpoint_status(workdir, environ)
    required = {
        "image_generation": ("checkpoint_present", "cloudflare_eligible"),
        "voice_and_audio": ("checkpoint_present", "edge_tts_eligible"),
    }[stage]
    missing = [key for key in required if not status[key]]
    if missing:
        reason = adapter_available("cloudflare_klein", environ)[1] if (
            stage == "image_generation" and not status["cloudflare_eligible"]
        ) else "missing_checkpoint_or_workdir_for_selective_regeneration"
        return {
            "status": "blocked", "execution": "live_provider_stage_not_executed",
            "live_provider_calls": 0, "blocked_reason": reason,
            "required_conditions": list(required), "observed": status,
        }
    env = dict(environ)
    env.update({
        "NUR_WORKDIR": str(Path(workdir)),
        "NUR_FREE_ONLY": "true",
        "NUR_STRICT_AI_MEDIA": "true",
        "NUR_APPROVED": "",
        "ENABLE_AGNES_VIDEO_GENERATION": "false",
        "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
        "NUR_STUDIO_REQUEST_ID": f"regeneration-{package.get('topic', 'item')}",
    })
    try:
        completed = subprocess.run(
            [sys.executable, "-B", "nur_generator.py"], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=3600,
        )
    except Exception as error:
        return {
            "status": "blocked", "execution": "live_provider_stage_failed",
            "live_provider_calls": 0,
            "blocked_reason": sanitize_diagnostic_text(f"{type(error).__name__}: {error}", 400),
        }
    output = sanitize_diagnostic_text((completed.stdout or "") + (completed.stderr or ""), 800)
    if completed.returncode != 0:
        return {
            "status": "blocked", "execution": "live_provider_stage_failed",
            "live_provider_calls": 0, "blocked_reason": output or "live generator exited non-zero",
        }
    for name in ("nur_post.png", "nur_reel.mp4", "latest_post.json", "production_run.json"):
        source = ROOT / "output" / name
        if source.is_file():
            shutil.copy2(source, version_dir / name)
    return {"status": "regenerated", "execution": "live_checkpointed_regeneration",
            "live_provider_calls": 1, "output_tail": output[-400:]}


def run_regeneration(
    *,
    package_path: str | Path,
    request_path: str | Path,
    output_dir: str | Path,
    confirmation: dict[str, Any],
    workdir: str | Path | None = None,
    environment: dict[str, str] | None = None,
    stage_runner: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute explicit targeted regeneration while preserving previous versions."""
    source = Path(package_path)
    request = json.loads(Path(request_path).read_text(encoding="utf-8"))
    plan = plan_regeneration(request)
    consent = _validate_confirmation(confirmation, plan)
    package = json.loads(source.read_text(encoding="utf-8"))

    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    previous = _snapshot_previous(source, root)
    previous_package = previous / "latest_post.json"
    previous_sha = file_sha256(previous_package)
    version_number = max(int(path.name[1:]) for path in _version_dirs(root)) + 1
    version_dir = root / f"v{version_number}"
    version_dir.mkdir(parents=True, exist_ok=True)
    for item in previous.iterdir():
        if item.is_file():
            shutil.copy2(item, version_dir / item.name)

    env = dict(os.environ if environment is None else environment)
    runner = stage_runner or _run_live_stage
    stage_results: dict[str, Any] = {}
    for stage in plan["regenerate_stages"]:
        if stage == "captions_and_packaging":
            stage_results[stage] = _render_packaging_stage(package, version_dir, consent["reason"])
        else:
            stage_results[stage] = runner(
                stage, package=package, version_dir=version_dir, workdir=workdir, environ=env,
            )

    new_package = json.loads((version_dir / "latest_post.json").read_text(encoding="utf-8"))
    history = list(new_package.get("review_history") or [])
    previous_decision = (package.get("review_workflow") or {}).get("decision") or (package.get("human_review") or {}).get("decision")
    history.append({
        "previous_version": previous.name,
        "previous_package_sha256": previous_sha,
        "previous_decision": previous_decision,
        "reason": request.get("reason"),
        "revision_areas": plan["revision_areas"],
        "at": utc_now(),
    })
    new_package["review_history"] = history
    new_package["review_workflow"] = {
        "decision": "pending", "regeneration_required": False,
        "handoff": "New private review version pending human review; no publishing is connected.",
        "publishing_eligible": False,
    }
    if isinstance(new_package.get("human_review"), dict):
        new_package["human_review"]["status"] = "pending"
        new_package["human_review"]["decision"] = "pending"
    new_package["publication_status"] = "not_published"
    new_package["regeneration"] = {
        "version": version_number,
        "previous_version": previous.name,
        "previous_package_sha256": previous_sha,
        "request_type": plan["request_type"],
        "reason": consent["reason"],
        "requested_by": consent["requested_by"],
        "revision_areas": plan["revision_areas"],
        "regenerated_stages": plan["regenerate_stages"],
        "reused_stages": plan["reuse_stages"],
        "stage_results": stage_results,
        "publishing_eligible": False,
        "publishing_connected": False,
        "secrets_exposed": False,
    }
    (version_dir / "latest_post.json").write_text(
        json.dumps(new_package, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    statuses = {item["status"] for item in stage_results.values()}
    status = "regenerated" if statuses == {"regenerated"} else (
        "partial" if "regenerated" in statuses else "blocked"
    )
    record = {
        "generated_at": utc_now(), "status": status,
        "previous_version": previous.name, "new_version": version_dir.name,
        "previous_package_sha256": previous_sha,
        "new_package_sha256": file_sha256(version_dir / "latest_post.json"),
        "reason": consent["reason"], "requested_by": consent["requested_by"],
        "override_of_rejection": consent["override_of_rejection"],
        "revision_areas": plan["revision_areas"],
        "regenerated_stages": plan["regenerate_stages"],
        "reused_stages": plan["reuse_stages"],
        "stage_results": stage_results,
        "publishing_eligible": False, "publishing_connected": False,
        "secrets_exposed": False,
        "simulation_label": None if not stage_runner else "injected_stage_runner_not_live_proof",
    }
    (version_dir / "regeneration_record.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute explicit targeted regeneration of a private review package")
    parser.add_argument("--package", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--confirmation", required=True, help="JSON with explicit_user_request, reason, requested_by")
    parser.add_argument("--workdir", help="Existing NUR_WORKDIR checkpoint directory for live stage regeneration")
    args = parser.parse_args()
    confirmation = json.loads(Path(args.confirmation).read_text(encoding="utf-8"))
    record = run_regeneration(
        package_path=args.package, request_path=args.request,
        output_dir=args.output_dir, confirmation=confirmation, workdir=args.workdir,
    )
    print(json.dumps(record, ensure_ascii=False, indent=2))
    if record["status"] == "blocked":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
