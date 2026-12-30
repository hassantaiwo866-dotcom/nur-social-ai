"""Persistent production-run status ledger for Nūr Media Production.

Diagnostic text is sanitised before it is written to artifacts because provider
exceptions and request URLs can contain credentials.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SECRET_PATTERNS = (
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[^\s,'\"]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(x-api-key\s*[:=]\s*)[^\s,'\"]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([A-Z0-9_]*(?:API[_-]?KEY|ACCESS[_-]?TOKEN|TOKEN|SECRET|PASSWORD)\s*[:=]\s*)(['\"]?)[^\s,'\"]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(/bot)\d{6,}:[A-Za-z0-9_-]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([?&](?:key|token|api_key|access_token|secret|ocp-apim-subscription-key)=)[^&\s]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(ocp-apim-subscription-key\s*[:=]\s*)[^\s,'\"&]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(subscription-key\s*[:=]\s*)[^\s,'\"&]+"), r"\1[REDACTED]"),
)


def sanitize_diagnostic_text(value: object, limit: int = 500) -> str:
    """Redact common credential forms and bound diagnostic text length."""
    text = str(value)
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:max(0, limit)]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_run_manifest(run_id: str) -> dict[str, Any]:
    return {
        "run_id": sanitize_diagnostic_text(run_id, 120),
        "status": "running",
        "current_stage": "initialising",
        "started_at": utc_now(),
        "updated_at": utc_now(),
        "stages": [],
        "outputs": {},
        "error": None,
        "manual_review_required": True,
    }


def update_stage(manifest: dict[str, Any], stage: str, status: str,
                 details: str = "") -> dict[str, Any]:
    manifest["current_stage"] = sanitize_diagnostic_text(stage, 120)
    manifest["updated_at"] = utc_now()
    manifest["stages"].append({
        "stage": manifest["current_stage"],
        "status": sanitize_diagnostic_text(status, 40),
        "timestamp": manifest["updated_at"],
        "details": sanitize_diagnostic_text(details),
    })
    # A completed stage does not mean the entire production run is complete.
    # Overall completion is set by the pipeline only after every stage succeeds.
    if status == "failed":
        manifest["status"] = "failed"
    return manifest


def record_failure(manifest: dict[str, Any], error: BaseException) -> dict[str, Any]:
    error_type = sanitize_diagnostic_text(type(error).__name__, 100)
    message = sanitize_diagnostic_text(error, 500)
    manifest["status"] = "failed"
    manifest["updated_at"] = utc_now()
    manifest["error"] = {"type": error_type, "message": message}
    manifest["stages"].append({
        "stage": sanitize_diagnostic_text(manifest.get("current_stage", "unknown"), 120),
        "status": "failed",
        "timestamp": manifest["updated_at"],
        "details": sanitize_diagnostic_text(f"{error_type}: {message}"),
    })
    return manifest


def save_run_manifest(path: str | Path, manifest: dict[str, Any]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(destination)
    return destination


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def load_checkpoint(path: str | Path) -> dict[str, Any]:
    """Read a resume checkpoint; corrupted state starts empty rather than reusing bad data."""
    source = Path(path)
    if not source.is_file():
        return {"version": 1, "artifacts": {}}
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("artifacts"), dict):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "artifacts": {}}


def save_checkpoint(path: str | Path, state: dict[str, Any]) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(destination)
    return destination


def checkpoint_valid(checkpoint_path: str | Path, key: str,
                     file_path: str | Path, *, inputs_digest: str = "") -> bool:
    """Return True only when the recorded artifact and inputs match exactly."""
    target = Path(file_path)
    if not target.is_file():
        return False
    record = load_checkpoint(checkpoint_path)["artifacts"].get(key)
    if not isinstance(record, dict) or record.get("inputs_digest") != inputs_digest:
        return False
    return record.get("sha256") == file_sha256(target)


def checkpoint_record(checkpoint_path: str | Path, key: str,
                      file_path: str | Path, *, inputs_digest: str = "") -> dict[str, Any]:
    state = load_checkpoint(checkpoint_path)
    state["artifacts"][key] = {
        "sha256": file_sha256(file_path),
        "inputs_digest": inputs_digest,
        "path": Path(file_path).name,
        "recorded_at": utc_now(),
    }
    save_checkpoint(checkpoint_path, state)
    return state
