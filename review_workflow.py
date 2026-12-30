"""Turn a human review verdict into an explicit approval or regeneration request.

Approval never grants publishing permission. A needs_revision or rejected
verdict produces a bounded, human-authored regeneration request; this module
never rewrites creative copy, re-runs providers, or bypasses safety/editorial
gates.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from human_review import REVIEW_DECISIONS, validate_review_submission
from production_reliability import sanitize_diagnostic_text
from review_submission import apply_review

_ROLE_TO_AREA = {
    "engineering": "technical_revision",
    "media": "visual_revision",
    "marketing": "copy_and_hook_revision",
    "founder": "accuracy_and_approval_revision",
}
_CHECK_TO_AREA = {
    "dimensions": "technical_revision",
    "duration": "technical_revision",
    "audio": "audio_revision",
    "text_overflow": "caption_and_overlay_revision",
    "internal_labels": "brand_consistency_revision",
    "anatomy": "visual_revision",
    "continuity": "visual_continuity_revision",
    "lighting": "visual_revision",
    "pacing": "pacing_revision",
    "voice_pronunciation": "audio_revision",
    "hook": "copy_and_hook_revision",
    "audience_fit": "audience_fit_revision",
    "single_message": "copy_and_hook_revision",
    "call_to_action": "payoff_revision",
    "truth": "accuracy_and_approval_revision",
    "faith_content": "accuracy_and_approval_revision",
    "product_claims": "accuracy_and_approval_revision",
    "final_approval": "accuracy_and_approval_revision",
}


def build_regeneration_request(package: dict[str, Any], submission: dict[str, Any],
                               result: dict[str, Any]) -> dict[str, Any] | None:
    """Return a regeneration request for a non-approved human decision."""
    if not isinstance(package, dict):
        raise ValueError("Review package must be an object.")
    if result["decision"] == "approved":
        return None
    if result["decision"] not in ("needs_revision", "rejected"):
        raise ValueError("Regeneration requests require needs_revision or rejected.")

    reason = sanitize_diagnostic_text(result.get("rejection_reason") or "", 1000).strip()
    if not reason:
        raise ValueError("A human-authored reason is required for regeneration.")
    notes = sanitize_diagnostic_text(submission.get("reviewer_notes") or "", 2000).strip()
    areas: list[str] = []
    failed_checks = list(result.get("failed_role_checks") or [])
    for check in failed_checks:
        _, _, item = check.partition(".")
        area = _CHECK_TO_AREA.get(item)
        if area and area not in areas:
            areas.append(area)
    for role in (submission.get("revision_areas") or []):
        area = _ROLE_TO_AREA.get(str(role))
        if area and area not in areas:
            areas.append(area)
    if not areas:
        areas = ["human_flagged_revision"]

    return {
        "version": 1,
        "request_type": (
            "rejection_audit_stopped" if result["decision"] == "rejected"
            else "regeneration_required"
        ),
        "decision": result["decision"],
        "package_topic": sanitize_diagnostic_text(package.get("topic") or "", 120),
        "reason": reason,
        "reviewer_notes": notes,
        "revision_areas": areas,
        "failed_role_checks": failed_checks,
        "score": result.get("score"),
        "constraints": {
            "human_authored_reason_required": True,
            "reuse_approved_media": False,
            "auto_regenerate": False,
            "stop_item": result["decision"] == "rejected",
            "regenerate_as_new_private_review_package": result["decision"] != "rejected",
            "strict_ai_and_rulebook_gates_remain_active": True,
            "second_model_critique_required_on_new_package": True,
            "publishing_eligible": False,
            "publishing_connected": False,
            "reddit_manual_only": True,
        },
    }


def run_review_workflow(package_path: str | Path, submission_path: str | Path,
                        request_path: str | Path | None = None) -> dict[str, Any]:
    """Apply a human verdict and optionally write a regeneration request."""
    package_file = Path(package_path)
    submission = json.loads(Path(submission_path).read_text(encoding="utf-8"))
    if not isinstance(submission, dict):
        raise ValueError("Review submission must be an object.")
    requested = submission.get("decision", "pending")
    if requested not in REVIEW_DECISIONS:
        raise ValueError("Review decision must be pending, approved, needs_revision or rejected.")
    result = apply_review(package_file, submission_path)
    package = json.loads(package_file.read_text(encoding="utf-8"))
    package["review_workflow"] = {
        "decision": result["decision"],
        "regeneration_required": result["decision"] == "needs_revision",
        "handoff": (
            "Approved for separate human-controlled manual sharing; no publishing is connected."
            if result["decision"] == "approved"
            else (
                "Rejected item stopped with audit history preserved; no automatic regeneration or publishing."
                if result["decision"] == "rejected"
                else "Bounded revision request recorded for a new private production run; "
                     "no automatic regeneration or publishing."
            )
        ),
        "publishing_eligible": False,
    }
    package_file.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")

    regeneration = build_regeneration_request(package, submission, result)
    if regeneration is not None and request_path is not None:
        destination = Path(request_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(regeneration, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"review": result, "regeneration": regeneration}


def main() -> None:
    parser = argparse.ArgumentParser(description="Record a human review verdict and regeneration request.")
    parser.add_argument("--package", required=True, help="Path to latest_post.json")
    parser.add_argument("--submission", required=True, help="Path to a review submission JSON")
    parser.add_argument("--request", help="Path to write a regeneration request when not approved")
    args = parser.parse_args()
    outcome = run_review_workflow(args.package, args.submission, args.request)
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    if outcome["review"]["decision"] != "approved":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
