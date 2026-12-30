"""Real interrupted-run/resume proof using a persistent NUR_WORKDIR checkpoint.

Runs the unmodified strict-AI production generator twice against one persistent
workspace. The first process is terminated only after real Cloudflare checkpoint
artifacts are recorded; the second process must reuse those exact artifacts and
complete the run. No provider call is mocked and no quota is deliberately
exhausted.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from production_reliability import (
    file_sha256, load_checkpoint, utc_now,
)

ROOT = Path(__file__).resolve().parent
REQUIRED_CHECKPOINTS = ("character_reference_raw", "scene_0")


def _locate_checkpoint_artifact(media_dir: Path, name: str) -> Path | None:
    """Checkpoint records store basenames; scene images live in subdirectories."""
    if not name:
        return None
    direct = media_dir / name
    if direct.is_file():
        return direct
    matches = sorted(path for path in media_dir.rglob(name) if path.is_file())
    return matches[0] if matches else None


def _checkpoint_ready(checkpoint_path: Path, media_dir: Path) -> tuple[bool, list[str]]:
    state = load_checkpoint(checkpoint_path)
    artifacts = state.get("artifacts", {})
    present: list[str] = []
    for key in REQUIRED_CHECKPOINTS:
        record = artifacts.get(key)
        target = _locate_checkpoint_artifact(media_dir, str(record.get("path", ""))) if isinstance(record, dict) else None
        if (
            isinstance(record, dict) and record.get("sha256") and target is not None
            and file_sha256(target) == record["sha256"]
        ):
            present.append(key)
    return len(present) == len(REQUIRED_CHECKPOINTS), present


def _stop_process(process: subprocess.Popen[Any]) -> str:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=20)
            return "terminated"
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
            return "killed"
    return "exited_before_interrupt"


def run_resume_proof(
    *,
    workdir: str | Path,
    poll_timeout: int = 600,
    resume_timeout: int = 900,
    environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    root = Path(workdir)
    media_dir = root / "media"
    root.mkdir(parents=True, exist_ok=True)
    media_dir.mkdir(parents=True, exist_ok=True)
    checkpoint = media_dir / "checkpoint.json"
    command = [sys.executable, "-B", str(ROOT / "nur_generator.py")]
    env = dict(os.environ if environment is None else environment)
    env.update({
        "NUR_WORKDIR": str(media_dir),
        "NUR_STUDIO_REQUEST_ID": env.get("NUR_STUDIO_REQUEST_ID", "").strip()
        or f"nur-resume-proof-{int(time.time())}",
        "NUR_FREE_ONLY": "true",
        "NUR_STRICT_AI_MEDIA": "true",
        "NUR_APPROVED": "",
        "ENABLE_AGNES_VIDEO_GENERATION": "false",
        "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
    })
    if not env.get("NUR_STUDIO_PLAN_PATH", "").strip():
        raise ValueError("NUR_STUDIO_PLAN_PATH is required for the resume proof.")

    report: dict[str, Any] = {
        "generated_at": utc_now(),
        "run_id": env["NUR_STUDIO_REQUEST_ID"],
        "workdir": str(media_dir),
        "checkpoint_path": str(checkpoint),
        "command": command,
        "live_providers": True,
        "publishing_connected": False,
        "secrets_exposed": False,
        "status": "failed",
    }
    first_log = root / "interrupted_run.log"
    started = time.monotonic()
    with first_log.open("w", encoding="utf-8") as log:
        first = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        ready = False
        present: list[str] = []
        while time.monotonic() - started < poll_timeout:
            ready, present = _checkpoint_ready(checkpoint, media_dir)
            if ready or first.poll() is not None:
                break
            time.sleep(0.25)
        # Re-check immediately after the loop: checkpoints can be written just
        # before the process exits, and a stale poll result must never hide them.
        ready, present = _checkpoint_ready(checkpoint, media_dir)
        stop_reason = _stop_process(first)
    interrupted = ready and stop_reason in ("terminated", "killed")
    report["first_run"] = {
        "interrupt_reason": "checkpoint_threshold_reached" if interrupted else "first_run_exited_or_timed_out",
        "process_final_state": stop_reason,
        "elapsed_seconds": round(time.monotonic() - started, 1),
        "checkpoint_keys_present": present,
        "log_path": str(first_log),
        "exit_code": first.returncode,
    }
    if not interrupted:
        report["error"] = (
            "First run did not reach a real interrupt after recording the required Cloudflare checkpoints."
        )
        return report

    shutil.copy2(checkpoint, root / "interrupted_checkpoint.json")
    interrupted_manifest = ROOT / "output" / "production_run.json"
    if interrupted_manifest.is_file():
        shutil.copy2(interrupted_manifest, root / "interrupted_production_run.json")

    resumed_log = root / "resumed_run.log"
    resumed_started = time.monotonic()
    with resumed_log.open("w", encoding="utf-8") as log:
        completed = subprocess.run(
            command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
            timeout=resume_timeout, check=False,
        )
    report["second_run"] = {
        "exit_code": completed.returncode,
        "elapsed_seconds": round(time.monotonic() - resumed_started, 1),
        "log_path": str(resumed_log),
    }
    if completed.returncode != 0:
        report["error"] = "Resumed production run exited non-zero; inspect resumed_run.log."
        return report

    production_run = json.loads((ROOT / "output" / "production_run.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "output" / "latest_post.json").read_text(encoding="utf-8"))
    reused = production_run.get("reused_artifacts", [])
    image_usage = production_run.get("image_usage", {})
    report.update({
        "status": "passed" if (
            production_run.get("status") == "completed"
            and all(key in reused for key in REQUIRED_CHECKPOINTS)
            and int(image_usage.get("images_reused", 0)) >= len(REQUIRED_CHECKPOINTS)
            and int(image_usage.get("images_generated", 99)) <= 5
            and (package.get("qa") or {}).get("status") == "passed"
            and bool(production_run.get("provider_trace"))
        ) else "failed",
        "reused_artifacts": reused,
        "image_usage": image_usage,
        "inputs_digest": (production_run.get("inputs") or {}).get("inputs_digest"),
        "qa_status": (package.get("qa") or {}).get("status"),
        "provider_trace": production_run.get("provider_trace", []),
        "production_run_path": str(ROOT / "output" / "production_run.json"),
        "checkpoint_after_resume": str(checkpoint),
    })
    if report["status"] != "passed":
        report["error"] = "Resume produced an invalid manifest, QA failure or unexpected artifact reuse."
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Real interrupted-run/resume proof")
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--poll-timeout", type=int, default=600)
    parser.add_argument("--resume-timeout", type=int, default=900)
    parser.add_argument("--output", default="output/resume_proof_report.json")
    args = parser.parse_args()
    result = run_resume_proof(
        workdir=args.workdir, poll_timeout=args.poll_timeout,
        resume_timeout=args.resume_timeout,
    )
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "status": result["status"],
        "interrupt": result.get("first_run"),
        "reused_artifacts": result.get("reused_artifacts"),
        "image_usage": result.get("image_usage"),
        "qa_status": result.get("qa_status"),
        "error": result.get("error"),
        "report": str(target),
    }, ensure_ascii=False, indent=2))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
