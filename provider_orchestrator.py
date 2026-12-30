"""Free-only provider registry, fallback orchestration and observable telemetry.

This module enumerates only providers that actually exist in this repository,
declares explicit per-capability fallback order, and records provider/model,
live-vs-mocked status, free-tier confirmation, quota state, retry count,
latency and sanitised failures. It never logs secret values, never crosses
capabilities in a fallback, and never falls back to a paid provider.

Quota/balance introspection endpoints are not available on the configured free
accounts; quota state is inferred only from real responses and no claim of
remaining balance is made.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import requests

from production_reliability import sanitize_diagnostic_text

TRANSIENT_STATUSES = frozenset({429, 500, 502, 503, 504})
QUOTA_MARKERS = (
    "quota", "daily limit", "rate limit", "too many requests",
    "insufficient", "exhausted", "resource_exhausted", "payment required",
    "billing", "try again later",
)
TERMINAL_CATEGORIES = frozenset({"invalid_credential", "permission", "validation", "policy"})

# Every adapter below corresponds to code present in this repository.
ADAPTERS: dict[str, dict[str, Any]] = {
    "gemini_text": {
        "provider": "Google Gemini", "module": "nur_generator",
        "capabilities": ("text_author", "text_critique"),
        "model": "discovered via generativelanguage.googleapis.com/v1beta/models",
        "credential_env": ("GEMINI_API_KEY",),
        "enabled_env": None,
        "free_confirmation_env": None,
        "free_tier_terms": "Gemini API free tier; billing status is an operator account check, not API-introspectable.",
        "free_tier_eligibility": "free_tier_expected_unverified",
        "fallback_capable": True,
    },
    "groq_text": {
        "provider": "Groq", "module": "nur_generator",
        "capabilities": ("text_author", "text_critique"),
        "model": "discovered via api.groq.com/openai/v1/models (editorial models only)",
        "credential_env": ("GROQ_API_KEY",),
        "enabled_env": None,
        "free_confirmation_env": None,
        "free_tier_terms": "Groq free-tier rate limits; billing status is an operator account check, not API-introspectable.",
        "free_tier_eligibility": "free_tier_expected_unverified",
        "fallback_capable": True,
    },
    "cloudflare_klein": {
        "provider": "Cloudflare Workers AI", "module": "cloudflare_visuals.generate_klein_image",
        "capabilities": ("image",),
        "model": "@cf/black-forest-labs/flux-2-klein-4b",
        "credential_env": ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"),
        "enabled_env": "ENABLE_CLOUDFLARE_IMAGE_GENERATION",
        "free_confirmation_env": "CLOUDFLARE_FREE_PLAN_CONFIRMED",
        "free_tier_terms": "Workers Free account required; maximum five images per run; shared daily allowance enforced by Cloudflare.",
        "free_tier_eligibility": "operator_confirmed_free",
        "fallback_capable": True,
    },
    "cloudflare_schnell": {
        "provider": "Cloudflare Workers AI", "module": "cloudflare_visuals.generate_image",
        "capabilities": ("image",),
        "model": "@cf/black-forest-labs/flux-1-schnell",
        "credential_env": ("CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"),
        "enabled_env": "ENABLE_CLOUDFLARE_IMAGE_GENERATION",
        "free_confirmation_env": "CLOUDFLARE_FREE_PLAN_CONFIRMED",
        "free_tier_terms": "Workers Free account required; legacy adapter sharing the five-image per-run cap and steps<=4.",
        "free_tier_eligibility": "operator_confirmed_free",
        "fallback_capable": True,
    },
    "gemini_image": {
        "provider": "Google Gemini", "module": "visual_providers.generate_gemini_image",
        "capabilities": ("image",),
        "model": "gemini-3.1-flash-lite-image",
        "credential_env": ("GEMINI_API_KEY",),
        "enabled_env": "ENABLE_GEMINI_IMAGE_GENERATION",
        "free_confirmation_env": None,
        "free_tier_terms": "Not part of the free-only or strict-AI chains: paid-mode opt-in only; free-tier eligibility unverified.",
        "free_tier_eligibility": "unverified_not_free_chain",
        "fallback_capable": False,
    },
    "pixabay_photo": {
        "provider": "Pixabay", "module": "visual_providers.search_pixabay_photo",
        "capabilities": ("image",),
        "model": "Pixabay Content License photographs",
        "credential_env": ("PIXABAY_API_KEY",),
        "enabled_env": None,
        "free_confirmation_env": None,
        "free_tier_terms": "Free Pixabay API key; stock is off by default and forbidden in original-character strict mode.",
        "free_tier_eligibility": "free_api_key",
        "fallback_capable": False,
    },
    "commons_photo": {
        "provider": "Wikimedia Commons", "module": "nur_generator._search_commons",
        "capabilities": ("image",),
        "model": "CC0 / CC BY-SA / public-domain media",
        "credential_env": (), "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Free licensed media; stock is off by default and forbidden in original-character strict mode.",
        "free_tier_eligibility": "free_open_license",
        "fallback_capable": False,
    },
    "local_illustration": {
        "provider": "Nūr Social AI local illustrator", "module": "nur_generator._generate_local_illustration",
        "capabilities": ("image",),
        "model": "deterministic local artwork (illustration_not_photograph)",
        "credential_env": (), "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Local deterministic rendering; never represented as AI photography or allowed in strict AI mode.",
        "free_tier_eligibility": "local_free",
        "fallback_capable": False,
    },
    "agnes_video": {
        "provider": "Agnes Video", "module": "agnes_video.generate_video",
        "capabilities": ("motion",),
        "model": "agnes-video-2.5-flash",
        "credential_env": ("AGNES_API_KEY",),
        "enabled_env": "ENABLE_AGNES_VIDEO_GENERATION",
        "free_confirmation_env": "AGNES_VIDEO_FREE_PRICE_CONFIRMED",
        "free_tier_terms": "Explicitly excluded from the free-only delivery: a live $0/sec promotion was not independently verified. Never selects the paid Agnes model.",
        "free_tier_eligibility": "excluded_unverified_free_promotion",
        "excluded_from_free_chain": True,
        "fallback_capable": False,
    },
    "ffmpeg_motion": {
        "provider": "FFmpeg local", "module": "nur_generator.make_video_segment",
        "capabilities": ("motion", "audio_assembly"),
        "model": "deterministic pan/zoom and timeline assembly of still images",
        "credential_env": (), "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Local free tool; explicitly still-image motion, not full AI-generated video.",
        "free_tier_eligibility": "local_free",
        "fallback_capable": True,
    },
    "pixabay_video": {
        "provider": "Pixabay", "module": "visual_providers.search_pixabay_video",
        "capabilities": ("motion",),
        "model": "Pixabay Content License stock video",
        "credential_env": ("PIXABAY_API_KEY",),
        "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Free Pixabay API key; stock is off by default and forbidden in original-character strict mode.",
        "free_tier_eligibility": "free_api_key",
        "fallback_capable": False,
    },
    "edge_tts": {
        "provider": "Microsoft Edge TTS", "module": "nur_generator.make_voiceover",
        "capabilities": ("voice",),
        "model": "en-GB-RyanNeural",
        "credential_env": (), "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Free Edge TTS endpoint; may return HTTP 429 under shared demand, handled by bounded retries.",
        "free_tier_eligibility": "free_unauthenticated",
        "fallback_capable": True,
    },
    "ffmpeg_audio": {
        "provider": "FFmpeg local", "module": "nur_generator.make_ambient_sound / duration_policy.apply_voice_tempo",
        "capabilities": ("audio_assembly",),
        "model": "deterministic local audio generation and bounded atempo<=1.25x",
        "credential_env": (), "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Local free tool; speech is never clipped.",
        "free_tier_eligibility": "local_free",
        "fallback_capable": True,
    },
    "telegram_review": {
        "provider": "Telegram Bot API", "module": "telegram_review",
        "capabilities": ("review_transport",),
        "model": "Bot API private review messages",
        "credential_env": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_REVIEW_CHAT_ID"),
        "enabled_env": None, "free_confirmation_env": None,
        "free_tier_terms": "Free Bot API for private review delivery; not a generation or publishing provider.",
        "free_tier_eligibility": "free_api",
        "fallback_capable": False,
    },
    "telegram_publish": {
        "provider": "Telegram Bot API", "module": "telegram_publisher",
        "capabilities": ("publish_transport",),
        "model": "Bot API publishing (disabled by default)",
        "credential_env": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"),
        "enabled_env": "NUR_APPROVED", "free_confirmation_env": None,
        "free_tier_terms": "Disabled unless founder explicitly authorises a destination and item; not part of generation fallback.",
        "free_tier_eligibility": "disabled_by_default",
        "fallback_capable": False,
    },
}

# Explicit fallback order per capability; never substitute across capabilities.
CAPABILITY_ORDER: dict[str, tuple[str, ...]] = {
    "text_author": ("gemini_text", "groq_text"),
    "image": ("cloudflare_klein", "cloudflare_schnell"),
    "motion": ("ffmpeg_motion",),
    "voice": ("edge_tts",),
    "audio_assembly": ("ffmpeg_audio",),
}


class ProviderCallError(RuntimeError):
    """Classified provider failure carrying a sanitised diagnostic message."""

    def __init__(self, category: str, message: str, status_code: int | None = None,
                 model: str | None = None):
        super().__init__(sanitize_diagnostic_text(message, 500))
        self.category = category
        self.status_code = status_code
        self.model = model
        self.trace: dict[str, Any] | None = None


class ProviderExhaustedError(RuntimeError):
    """No eligible free provider succeeded within the declared fallback chain."""


def classify_provider_error(status_code: int | None, detail: object = "",
                            exception: BaseException | None = None) -> str:
    """Return one of: invalid_credential, permission, quota_exhausted,
    rate_limited, outage, validation, policy, unknown."""
    text = sanitize_diagnostic_text(detail, 500).lower()
    if status_code is None:
        import re
        match = re.search(r"\b(?:http\s+)?([45]\d\d)\b", text)
        if match:
            status_code = int(match.group(1))
    if status_code == 401 or "invalid api key" in text or "unauthorized" in text:
        return "invalid_credential"
    if status_code == 402 or "billing not enabled" in text or "payment required" in text:
        return "quota_exhausted"
    if status_code == 403:
        return "quota_exhausted" if any(marker in text for marker in QUOTA_MARKERS) else "permission"
    if status_code == 429:
        return "quota_exhausted" if any(
            marker in text for marker in ("daily", "quota", "exhausted", "insufficient")
        ) else "rate_limited"
    if status_code in (400, 404, 422):
        return "validation"
    if status_code in TRANSIENT_STATUSES or isinstance(
        exception, (requests.Timeout, requests.ConnectionError)
    ):
        return "outage"
    if any(marker in text for marker in ("policy", "permission denied", "not permitted")):
        return "policy"
    return "unknown"


def raise_for_provider_response(response: Any) -> Any:
    """Convert an HTTP response into a classified ProviderCallError when failed."""
    status = int(getattr(response, "status_code", 0) or 0)
    if 200 <= status < 300:
        return response
    try:
        detail = sanitize_diagnostic_text(response.text, 400)
    except Exception:
        detail = "provider response body unavailable"
    category = classify_provider_error(status, detail)
    raise ProviderCallError(category, f"HTTP {status}: {detail}", status_code=status)


def _flag(environ: dict[str, Any], name: str | None) -> bool:
    return bool(name) and str(environ.get(name, "") or "").strip().lower() in ("1", "true", "yes")


def adapter_available(key: str, environ: dict[str, Any] | None = None) -> tuple[bool, str]:
    """Report eligibility from configuration without exposing any credential value."""
    env = os.environ if environ is None else environ
    spec = ADAPTERS[key]
    if key == "telegram_publish":
        if not _flag(env, "NUR_APPROVED"):
            return False, "publishing_not_authorised"
        if not str(env.get("TELEGRAM_BOT_TOKEN", "") or "").strip():
            return False, "missing_credential:TELEGRAM_BOT_TOKEN"
    for name in spec["credential_env"]:
        if not str(env.get(name, "") or "").strip():
            return False, f"missing_credential:{name}"
    if spec["enabled_env"] and not _flag(env, spec["enabled_env"]):
        return False, f"disabled_by:{spec['enabled_env']}"
    if spec["free_confirmation_env"] and not _flag(env, spec["free_confirmation_env"]):
        return False, f"confirmation_required:{spec['free_confirmation_env']}"
    if key == "cloudflare_klein" or key == "cloudflare_schnell":
        cap_raw = str(env.get("CLOUDFLARE_MAX_IMAGES_PER_RUN", "5") or "5").strip()
        try:
            cap = int(cap_raw)
        except ValueError:
            return False, "invalid_cap:CLOUDFLARE_MAX_IMAGES_PER_RUN"
        if cap < 1 or cap > 5:
            return False, "invalid_cap:CLOUDFLARE_MAX_IMAGES_PER_RUN"
    return True, "available"


def configuration_audit(environ: dict[str, Any] | None = None) -> dict[str, Any]:
    """Redacted inventory of every adapter actually present and its gates."""
    env = os.environ if environ is None else environ
    adapters = {}
    for key, spec in ADAPTERS.items():
        available, reason = adapter_available(key, env)
        adapters[key] = {
            "provider": spec["provider"],
            "module": spec["module"],
            "model": spec["model"],
            "capabilities": list(spec["capabilities"]),
            "credential_names_present": {
                name: bool(str(env.get(name, "") or "").strip())
                for name in spec["credential_env"]
            },
            "free_tier_terms": spec["free_tier_terms"],
            "free_tier_eligibility": spec["free_tier_eligibility"],
            "free_tier_confirmed": _flag(env, spec["free_confirmation_env"]),
            "available": available,
            "availability_reason": reason,
            "excluded_from_free_chain": spec.get("excluded_from_free_chain", False),
            "fallback_capable": spec["fallback_capable"],
        }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "adapters": adapters,
        "capability_fallback_order": {
            capability: list(chain) for capability, chain in CAPABILITY_ORDER.items()
        },
        "strict_ai_media": _flag(env, "NUR_STRICT_AI_MEDIA"),
        "free_only": str(env.get("NUR_FREE_ONLY", "true") or "true").strip().lower() in ("1", "true", "yes"),
        "no_paid_fallback": True,
        "stock_by_default": False,
        "publishing_connected": False,
        "secrets_exposed": False,
    }


def new_trace(key: str, *, live: bool = False, skipped_reason: str | None = None) -> dict[str, Any]:
    spec = ADAPTERS[key]
    return {
        "adapter": key,
        "provider": spec["provider"],
        "model": spec["model"],
        "capabilities": list(spec["capabilities"]),
        "call_type": "live" if live else "skipped" if skipped_reason else "mocked",
        "free_tier_eligibility": spec["free_tier_eligibility"],
        "free_tier_confirmation": _flag(os.environ, spec["free_confirmation_env"]),
        "quota_state": "unknown",
        "retry_count": 0,
        "latency_ms": None,
        "status": "skipped" if skipped_reason else "pending",
        "error_category": None,
        "fallback_used": False,
        "sanitised_error": None,
        "skipped_reason": sanitize_diagnostic_text(skipped_reason, 200) if skipped_reason else None,
    }


def bounded_call(
    key: str,
    operation: Callable[[], Any],
    *,
    live: bool = False,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[Any, dict[str, Any]]:
    """Run one adapter with bounded exponential retries on transient errors only."""
    if max_attempts < 1 or max_attempts > 5:
        raise ValueError("max_attempts must be between 1 and 5.")
    trace = new_trace(key, live=live)
    started = clock()
    retries = 0
    attempted_model: str | None = None
    for attempt in range(max_attempts):
        try:
            result = operation()
        except ProviderCallError as error:
            category = error.category
            message = sanitize_diagnostic_text(error, 500)
            attempted_model = getattr(error, "model", None)
        except (requests.Timeout, requests.ConnectionError) as error:
            category = "outage"
            message = sanitize_diagnostic_text(f"{type(error).__name__}: {error}", 500)
        except Exception as error:
            category = classify_provider_error(None, str(error))
            message = sanitize_diagnostic_text(f"{type(error).__name__}: {error}", 500)
        else:
            trace.update({
                "status": "success", "retry_count": retries,
                "latency_ms": round((clock() - started) * 1000, 1),
                "quota_state": "ok",
            })
            return result, trace
        retries = min(attempt + 1, max_attempts - 1)
        if category in ("rate_limited", "quota_exhausted"):
            trace["quota_state"] = category
        if category in TERMINAL_CATEGORIES or category == "quota_exhausted":
            break
        if attempt + 1 >= max_attempts:
            break
        sleep(base_delay * (2 ** attempt))
    trace.update({
        "status": "failure", "retry_count": retries,
        "latency_ms": round((clock() - started) * 1000, 1),
        "error_category": category,
        "quota_state": "quota_exhausted" if category == "quota_exhausted"
        else "rate_limited" if category == "rate_limited" else "unknown",
        "sanitised_error": message,
    })
    failure = ProviderCallError(category, message, model=attempted_model)
    failure.trace = trace
    raise failure


def _trace_from_failure(key: str, error: ProviderCallError, *, live: bool) -> dict[str, Any]:
    if getattr(error, "trace", None) is not None:
        trace = dict(error.trace)
        trace["call_type"] = "live" if live else "mocked"
    else:
        trace = new_trace(key, live=live)
        trace.update({
            "status": "failure", "error_category": error.category,
            "quota_state": "quota_exhausted" if error.category == "quota_exhausted"
            else "rate_limited" if error.category == "rate_limited" else "unknown",
            "sanitised_error": sanitize_diagnostic_text(error, 500),
        })
    if getattr(error, "model", None):
        trace["model"] = error.model
    return trace


def run_with_fallback(
    capability: str,
    operations: dict[str, Callable[[], Any]],
    *,
    chain: tuple[str, ...] | None = None,
    live: bool = False,
    environ: dict[str, Any] | None = None,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    model_from_result: Callable[[Any], str | None] | None = None,
) -> tuple[Any, list[dict[str, Any]]]:
    """Execute an explicit free-only fallback chain for one capability.

    Only outage, rate-limit and quota exhaustion allow trying the next adapter.
    Credential, permission, validation and policy failures stop immediately.
    """
    selected = CAPABILITY_ORDER.get(capability) if chain is None else chain
    if not selected:
        raise ValueError(f"No declared fallback order for capability: {capability}.")
    env = os.environ if environ is None else environ
    traces: list[dict[str, Any]] = []
    for index, key in enumerate(selected):
        if key not in ADAPTERS or capability not in ADAPTERS[key]["capabilities"]:
            raise ValueError(f"Adapter {key} is not registered for capability {capability}.")
        available, reason = adapter_available(key, env)
        if not available:
            skipped = new_trace(key, skipped_reason=reason)
            skipped["fallback_used"] = index > 0
            traces.append(skipped)
            continue
        operation = operations.get(key)
        if operation is None:
            skipped = new_trace(key, skipped_reason="operation_not_supplied")
            skipped["fallback_used"] = index > 0
            traces.append(skipped)
            continue
        try:
            result, trace = bounded_call(
                key, operation, live=live, max_attempts=max_attempts,
                base_delay=base_delay, sleep=sleep, clock=clock,
            )
        except ProviderCallError as error:
            traces.append(_trace_from_failure(key, error, live=live))
            if error.category in TERMINAL_CATEGORIES:
                exhausted = ProviderExhaustedError(
                    f"Stopped {capability} fallback on {error.category}: "
                    f"{sanitize_diagnostic_text(error, 300)}"
                )
                exhausted.traces = traces
                raise exhausted from None
            continue
        trace["fallback_used"] = index > 0
        if model_from_result is not None:
            observed_model = model_from_result(result)
            if observed_model:
                trace["model"] = observed_model
        traces.append(trace)
        return result, traces
    exhausted = ProviderExhaustedError(
        f"No eligible free {capability} provider succeeded; "
        f"attempted={[trace['adapter'] for trace in traces]}"
    )
    exhausted.traces = traces
    raise exhausted


SMOKE_INFERENCE_PROMPT = "Reply with exactly one word: ready."


def _probe_gemini_text(session=requests, environ=None) -> tuple[str, dict[str, Any]]:
    """One minimal real authenticated Gemini generation call; output is discarded."""
    from nur_generator import discover_gemini_model
    env = os.environ if environ is None else environ
    key = str(env.get("GEMINI_API_KEY", "") or "").strip()
    if not key:
        raise ProviderCallError("invalid_credential", "GEMINI_API_KEY is not configured.")
    raise_for_provider_response(session.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": key}, params={"pageSize": 1000}, timeout=30,
    ))
    model = discover_gemini_model(key, str(env.get("GEMINI_MODEL", "") or "").strip() or None, session=session)
    try:
        response = raise_for_provider_response(session.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={
                "contents": [{"role": "user", "parts": [{"text": SMOKE_INFERENCE_PROMPT}]}],
                "generationConfig": {"maxOutputTokens": 128, "temperature": 0},
            },
            timeout=(15, 45),
        ))
        payload = response.json() if callable(getattr(response, "json", None)) else {}
        candidates = payload.get("candidates", []) if isinstance(payload, dict) else []
        first = candidates[0] if candidates and isinstance(candidates[0], dict) else {}
        parts = first.get("content", {}).get("parts", [])
        text = parts[0].get("text", "") if parts and isinstance(parts[0], dict) else ""
        if not str(text).strip():
            shape = {"finish_reason": first.get("finishReason"),
                     "part_keys": sorted(parts[0].keys()) if parts and isinstance(parts[0], dict) else []}
            raise ProviderCallError("validation", f"Gemini inference returned no text content; shape={shape}", model=model)
    except ProviderCallError as error:
        error.model = model
        raise
    return model, {"inference": "real_generation", "prompt": "minimal_readiness_probe",
                   "output_discarded": True, "max_output_tokens": 128}


def _probe_groq_text(session=requests, environ=None) -> tuple[str, dict[str, Any]]:
    """One minimal real authenticated Groq generation call; output is discarded."""
    from nur_generator import discover_groq_model
    env = os.environ if environ is None else environ
    key = str(env.get("GROQ_API_KEY", "") or "").strip()
    if not key:
        raise ProviderCallError("invalid_credential", "GROQ_API_KEY is not configured.")
    raise_for_provider_response(session.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {key}"}, timeout=30,
    ))
    model = discover_groq_model(key, str(env.get("GROQ_MODEL", "") or "").strip() or None, session=session)
    try:
        response = raise_for_provider_response(session.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": SMOKE_INFERENCE_PROMPT}],
                "max_tokens": 256,
                "temperature": 0,
            },
            timeout=(15, 45),
        ))
        payload = response.json() if callable(getattr(response, "json", None)) else {}
        choices = payload.get("choices", []) if isinstance(payload, dict) else []
        first = choices[0] if choices and isinstance(choices[0], dict) else {}
        message = first.get("message", {}) if isinstance(first.get("message", {}), dict) else {}
        text = message.get("content", "")
        if not str(text).strip():
            shape = {
                "finish_reason": first.get("finish_reason"),
                "message_keys": sorted(message.keys()),
                "usage": payload.get("usage"),
            }
            raise ProviderCallError("validation", f"Groq inference returned no text content; shape={shape}", model=model)
    except ProviderCallError as error:
        error.model = model
        raise
    return model, {"inference": "real_generation", "prompt": "minimal_readiness_probe",
                   "output_discarded": True, "max_tokens": 256}


def _probe_cloudflare_image(destination: str | Path, session=requests, environ=None) -> tuple[str, dict[str, Any]]:
    from cloudflare_visuals import generate_klein_image
    env = os.environ if environ is None else environ
    available, reason = adapter_available("cloudflare_klein", env)
    if not available:
        raise ProviderCallError("policy", f"Cloudflare Klein not enabled: {reason}")
    path = generate_klein_image(
        "A quiet sunlit window with a ceramic cup on a wooden table, editorial photography, no text.",
        destination, width=512, height=512, session=session, max_images=1,
    )
    return "@cf/black-forest-labs/flux-2-klein-4b", {"image_path": str(path), "bytes": path.stat().st_size}


def _probe_edge_tts(destination: str | Path) -> tuple[str, dict[str, Any]]:
    from nur_generator import make_voiceover, probe_duration
    asyncio.run(make_voiceover("Nūr.", destination))
    return "en-GB-RyanNeural", {"audio_path": str(destination), "duration_seconds": probe_duration(destination)}


def _probe_ffmpeg_local(destination: str | Path) -> tuple[str, dict[str, Any]]:
    from nur_generator import make_ambient_sound
    make_ambient_sound(1.0, destination)
    return "local_ambient_sound", {"audio_path": str(destination), "bytes": destination.stat().st_size}


def _probe_telegram_review(session=requests, environ=None) -> tuple[str, dict[str, Any]]:
    """One authenticated private-review send check; never publishes or logs secrets."""
    env = os.environ if environ is None else environ
    available, reason = adapter_available("telegram_review", env)
    if not available:
        raise ProviderCallError("policy", f"Telegram review not enabled: {reason}")
    token = str(env.get("TELEGRAM_BOT_TOKEN", "") or "").strip()
    chat_id = str(env.get("TELEGRAM_REVIEW_CHAT_ID", "") or "").strip()
    api = "https://api.telegram.org"

    def checked(response: Any) -> Any:
        try:
            response.text = str(response.text).replace(token, "[redacted]")
        except Exception:
            pass
        return raise_for_provider_response(response)

    try:
        identity = checked(session.get(f"{api}/bot{token}/getMe", timeout=(10, 20))).json()
        sent = checked(session.post(
            f"{api}/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": "Nūr private review transport check — no content, no publishing.",
            },
            timeout=(10, 20),
        )).json()
    except requests.RequestException as error:
        raise ProviderCallError(
            "outage", f"Telegram review transport request failed: {type(error).__name__}",
        ) from None
    if not isinstance(sent, dict) or not sent.get("ok") or not (sent.get("result") or {}).get("message_id"):
        raise ProviderCallError("validation", "Telegram review send did not return a message ID.")
    bot_username = ((identity.get("result") or {}).get("username")
                    if isinstance(identity, dict) else None)
    return "Telegram Bot API private review message", {
        "send_verified": True,
        "receive_verified_by_operator": False,
        "bot_username": bot_username,
        "chat_scope": "private_review_only",
        "publishing_connected": False,
    }


def live_smoke_probes(
    workdir: str | Path,
    *,
    environ: dict[str, Any] | None = None,
    session=requests,
    include_image_generation: bool = True,
    include_fallback_chain: bool = False,
    max_attempts: int = 3,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Run real authenticated smoke probes for configured free adapters.

    No secrets are read into the report; credentials are read from the supplied
    environment only inside guarded adapter calls.
    """
    import cloudflare_visuals
    env = os.environ if environ is None else environ
    folder = Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    cloudflare_visuals.reset_usage_for_tests()
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "audit": configuration_audit(env),
        "traces": [],
        "live_calls": 0,
        "status": "passed",
        "publishing_connected": False,
        "secrets_exposed": False,
        "quota_introspection_available": False,
        "excluded_optional_adapters": {
            "agnes_video": "excluded_unverified_free_promotion",
        },
    }

    def add(key: str, *, live: bool, reason: str | None = None,
            call: Callable[[], tuple[str, dict[str, Any]]] | None = None) -> None:
        if reason is not None:
            report["traces"].append(new_trace(key, skipped_reason=reason))
            return
        if call is None:
            raise ValueError(f"Live probe requires an operation for {key}; refuse phantom success.")
        try:
            (model, details), bounded_trace = bounded_call(
                key, call, live=live, max_attempts=max_attempts,
                base_delay=base_delay, sleep=sleep,
            )
        except ProviderCallError as error:
            trace = _trace_from_failure(key, error, live=live)
            report["traces"].append(trace)
            if live:
                report["status"] = "partial"
            return
        trace = new_trace(key, live=live)
        trace.update({
            "status": "success",
            "model": model,
            "quota_state": bounded_trace["quota_state"],
            "retry_count": bounded_trace["retry_count"],
            "latency_ms": bounded_trace["latency_ms"],
            "details": details,
        })
        report["traces"].append(trace)
        if live:
            report["live_calls"] += 1

    for key, probe in (("gemini_text", lambda: _probe_gemini_text(session=session, environ=env)),
                       ("groq_text", lambda: _probe_groq_text(session=session, environ=env))):
        available, reason = adapter_available(key, env)
        add(key, live=available, reason=None if available else reason, call=probe)

    cf_available, cf_reason = adapter_available("cloudflare_klein", env)
    if not include_image_generation:
        add("cloudflare_klein", live=False, reason="image_generation_probe_disabled")
    else:
        add("cloudflare_klein", live=cf_available, reason=None if cf_available else cf_reason,
            call=lambda: _probe_cloudflare_image(folder / "smoke_klein.png", session=session, environ=env))

    add("edge_tts", live=True, call=lambda: _probe_edge_tts(folder / "smoke_voice.mp3"))
    add("ffmpeg_audio", live=True, call=lambda: _probe_ffmpeg_local(folder / "smoke_ambient.wav"))

    add("agnes_video", live=False,
        reason="excluded_unverified_free_promotion")
    add("pixabay_photo", live=False, reason="stock_off_by_default")
    add("pixabay_video", live=False, reason="stock_off_by_default")
    add("commons_photo", live=False, reason="stock_off_by_default")
    add("local_illustration", live=False, reason="not_used_in_strict_ai_mode")
    add("gemini_image", live=False, reason="paid_mode_excluded_from_free_only")
    review_available, review_reason = adapter_available("telegram_review", env)
    add("telegram_review", live=review_available,
        reason=None if review_available else review_reason,
        call=lambda: _probe_telegram_review(session=session, environ=env))
    add("telegram_publish", live=False, reason="publishing_disabled_without_founder_authorisation")
    if include_fallback_chain:
        try:
            _, chain_traces = run_with_fallback(
                "text_author",
                {
                    "gemini_text": lambda: _probe_gemini_text(session=session, environ=env),
                    "groq_text": lambda: _probe_groq_text(session=session, environ=env),
                },
                live=True, environ=env, max_attempts=max_attempts,
                base_delay=base_delay, sleep=sleep,
                model_from_result=lambda value: value[0]
                if isinstance(value, tuple) and len(value) == 2 else None,
            )
            chain_status = "success"
        except ProviderExhaustedError as error:
            chain_traces = getattr(error, "traces", [])
            chain_status = "exhausted"
        report["live_fallback_chain"] = {
            "capability": "text_author",
            "chain": list(CAPABILITY_ORDER["text_author"]),
            "status": chain_status,
            "fallback_used": any(item.get("fallback_used") for item in chain_traces),
            "simulation_label": None,
            "traces": chain_traces,
        }
    report["simulated_fallback_paths"] = simulate_fallback_paths()
    return report


def simulate_fallback_paths() -> dict[str, Any]:
    """Controlled fallback evidence with injected failures; explicitly simulated.

    Never touches a real provider or real quota. Demonstrates the same
    run_with_fallback / bounded_call logic used by production.
    """
    env = {
        "GEMINI_API_KEY": "simulated", "GROQ_API_KEY": "simulated",
        "CLOUDFLARE_ACCOUNT_ID": "simulated", "CLOUDFLARE_API_TOKEN": "simulated",
        "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
        "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
        "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
    }
    scenarios: dict[str, Any] = {}

    def record(name: str, capability: str, operations: dict[str, Callable[[], Any]],
               *, chain: tuple[str, ...] | None = None,
               expected: str) -> None:
        try:
            result, traces = run_with_fallback(
                capability, operations, chain=chain, live=False, environ=env,
                max_attempts=2, base_delay=0.0, sleep=lambda _: None,
                clock=lambda: 0.0,
            )
            outcome = {"status": "success", "result": result, "traces": traces}
        except ProviderExhaustedError as error:
            outcome = {
                "status": "exhausted",
                "error": sanitize_diagnostic_text(error, 300),
                "traces": getattr(error, "traces", []),
            }
        outcome["expected"] = expected
        outcome["simulation_label"] = "simulated_fallback_paths_not_live_calls"
        scenarios[name] = outcome

    record(
        "text_quota_exhaustion_to_groq", "text_author",
        {
            "gemini_text": lambda: (_ for _ in ()).throw(
                ProviderCallError("quota_exhausted", "simulated daily quota exhausted")
            ),
            "groq_text": lambda: "simulated-groq-editorial-plan",
        },
        expected="gemini fails with quota_exhausted; groq succeeds; fallback_used=True",
    )
    record(
        "image_outage_then_recovery", "image",
        {
            "cloudflare_klein": lambda: "simulated-klein-image",
            "cloudflare_schnell": lambda: "simulated-schnell-image",
        },
        expected="primary succeeds on first attempt after no simulated failure",
    )
    record(
        "image_outage_to_schnell", "image",
        {
            "cloudflare_klein": lambda: (_ for _ in ()).throw(
                ProviderCallError("outage", "simulated 503 upstream outage")
            ),
            "cloudflare_schnell": lambda: "simulated-schnell-image",
        },
        expected="klein transient outage; schnell succeeds; fallback_used=True",
    )
    record(
        "invalid_credential_stops_immediately", "text_author",
        {
            "gemini_text": lambda: (_ for _ in ()).throw(
                ProviderCallError("invalid_credential", "simulated invalid api key")
            ),
            "groq_text": lambda: "should-never-run",
        },
        expected="terminal invalid_credential stops; no groq attempt",
    )
    record(
        "all_providers_exhausted", "text_author",
        {
            "gemini_text": lambda: (_ for _ in ()).throw(
                ProviderCallError("quota_exhausted", "simulated daily quota exhausted")
            ),
            "groq_text": lambda: (_ for _ in ()).throw(
                ProviderCallError("rate_limited", "simulated rate limit")
            ),
        },
        expected="ProviderExhaustedError; no paid fallback",
    )
    return {
        "simulation_label": "simulated_fallback_paths_not_live_calls",
        "live_calls": 0,
        "secrets_exposed": False,
        "scenarios": scenarios,
    }


def write_provider_report(report: dict[str, Any], path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return destination


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Free-only provider audit and live smoke probes")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--workdir", default="output/provider_smoke")
    parser.add_argument("--output", default="output/provider_smoke_report.json")
    parser.add_argument("--no-image-generation", action="store_true")
    parser.add_argument("--include-fallback-chain", action="store_true")
    args = parser.parse_args()
    result = (configuration_audit() if args.audit_only else live_smoke_probes(
        args.workdir, include_image_generation=not args.no_image_generation,
        include_fallback_chain=args.include_fallback_chain,
    ))
    target = write_provider_report(result, args.output)
    print(f"Provider report written to {target}; status={result.get('status', 'audit')}")
