"""Nūr Media Rulebook v1: deterministic editorial policy gates.

This module is intentionally conservative. It blocks unsafe or unsupported
copy before media generation; human review remains the publication authority.
"""
from __future__ import annotations

import re
from typing import Any

RULEBOOK_VERSION = "1.0"
TARGET_PLATFORMS = ("instagram", "tiktok")
TARGET_AUDIENCE = "adults_18_35"
DEFAULT_LANGUAGE = "en"

PILLARS = (
    {"id": "recognition", "label": "Recognition", "share": 30,
     "description": "Everyday moments people recognise."},
    {"id": "practical_tools", "label": "Practical tools", "share": 30,
     "description": "One useful method and one achievable action."},
    {"id": "starting_again", "label": "Starting again", "share": 20,
     "description": "Setbacks and fresh starts without shame."},
    {"id": "purpose_growth", "label": "Purpose and growth", "share": 10,
     "description": "Goals, commitments and meaningful work."},
    {"id": "building_nur", "label": "Building Nūr", "share": 10,
     "description": "Verified product progress and honest founder notes."},
)

POST_TYPES = {
    "short_video": {"label": "Short video", "width": 1080, "height": 1920,
                    "duration_min": 20, "duration_max": 30},
    "carousel": {"label": "Carousel", "width": 1080, "height": 1350,
                 "slides_min": 5, "slides_max": 7},
    "single_poster": {"label": "Single poster", "width": 1080, "height": 1350,
                      "headline_max_words": 8},
    "story": {"label": "Story", "width": 1080, "height": 1920},
    "product_demo": {"label": "Product demo", "width": 1080, "height": 1920,
                     "duration_max": 30, "requires_real_screen_recording": True},
    "founder_note": {"label": "Founder note"},
}

# Empty by default. A feature must be added only after device-level verification.
VERIFIED_FEATURES: tuple[str, ...] = ()

BANNED_PATTERNS = (
    (r"\bunlock (?:your|the) potential\b", "banned_phrase"),
    (r"\btransform your life\b", "banned_phrase"),
    (r"\bhustle\b", "banned_phrase"),
    (r"\b(?:an? )?addict(?:ed)?\b", "stigmatising_label"),
    (r"\byou are broken\b", "shaming_language"),
    (r"\b(?:you are|you're|youre)\s+(?:a\s+)?failure\b", "shaming_language"),
    # Block language that attacks a person's worth, not neutral discussion of
    # setbacks, failure, difficulty or vulnerability.
    (r"\b(?:you are|you're|youre)\s+(?:so\s+)?weak\b", "shaming_language"),
    (r"\bweak people\b", "shaming_language"),
    (r"\bweakness\s+(?:makes|means)\s+you\s+(?:less|unworthy|worthless)\b", "shaming_language"),
    (r"\bno excuses\b", "shaming_language"),
    (r"\b(?:disgusting|pathetic|worthless|loser)\b", "shaming_language"),
    (r"\b(?:last chance|act now or|only \d+ left)\b", "fake_urgency_risk"),
    (r"\bguaranteed? (?:results|change|recovery|cure)\b", "unsupported_guarantee"),
    (r"\b(?:cure|treat|therapy|clinically proven)\b", "medical_claim"),
)

RELIGIOUS_MARKERS = (
    "qur'an", "quran", "hadith", "sunnah", "fatwa", "mufti",
    "halal", "haram", "salah", "ayah", "surah", "allah said",
    "the prophet said",
)

PRODUCT_ACTIONS = (
    "blocks", "protects", "monitors", "detects", "tracks", "prevents",
    "filters", "locks", "alerts", "records", "guarantees",
)


def choose_pillar(rng: Any) -> dict[str, Any]:
    """Choose a pillar using the rulebook's starting shares."""
    selected = rng.choices(PILLARS, weights=[p["share"] for p in PILLARS], k=1)[0]
    return dict(selected)


def choose_post_type(rng: Any, supported: tuple[str, ...] = ("short_video",)) -> str:
    """Choose only a renderer-supported post type; other formats stay planned."""
    available = [name for name in supported if name in POST_TYPES]
    if not available:
        raise ValueError("No supported post type is available for this renderer.")
    return rng.choice(available)


def _editorial_fields(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """Return editorial copy with stable field paths for safe diagnostics."""
    values: list[tuple[str, str]] = []

    def walk(value: Any, path: str = "plan") -> None:
        if isinstance(value, str):
            values.append((path, value))
        elif isinstance(value, dict):
            for key, child in value.items():
                if key not in {"image_prompt", "visual_description", "camera_direction",
                               "movement", "lighting", "lighting_direction",
                               "continuity_notes", "character_bible"}:
                    walk(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(plan)
    return values


def _editorial_texts(plan: dict[str, Any]) -> list[str]:
    """Compatibility helper retained for callers and tests."""
    return [value for _, value in _editorial_fields(plan)]


def validate_content(plan: dict[str, Any], verified_features: tuple[str, ...] = VERIFIED_FEATURES) -> list[str]:
    """Raise on hard-rule violations with field-only diagnostics.

    Diagnostics deliberately omit the matched copy so campaign text is not
    unnecessarily echoed into CI logs.
    """
    if not isinstance(plan, dict):
        raise ValueError("Media rulebook: content plan must be an object.")
    fields = _editorial_fields(plan)
    violations: list[str] = []

    for field_path, value in fields:
        lowered = value.casefold()
        for pattern, code in BANNED_PATTERNS:
            if re.search(pattern, lowered, flags=re.IGNORECASE):
                violations.append(f"{code} at {field_path}")

        if any(marker in lowered for marker in RELIGIOUS_MARKERS):
            violations.append(
                f"religious_content_requires_checked_source_and_human_approval at {field_path}"
            )

        # Check each sentence independently so an allowlisted feature cannot
        # accidentally authorise a different, unsupported capability claim.
        sentences = re.split(r"(?<=[.!?])\s+", lowered)
        for sentence in sentences:
            product_context = re.search(r"\bn[uū]r\b|\b(?:our|the) app\b", sentence) is not None
            if not product_context:
                continue
            if any(re.search(rf"\b{action}\b", sentence) for action in PRODUCT_ACTIONS):
                feature_mentions = [
                    feature for feature in verified_features
                    if feature.casefold() in sentence
                ]
                if not feature_mentions:
                    violations.append(f"unverified_product_claim at {field_path}")
                    break

    # Visual prompts are evaluated separately from copy. These high-risk
    # depictions are blocked before image generation; semantic review remains.
    visual_texts = []
    def collect_visuals(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"image_prompt", "photo_prompt", "visual_description"} and isinstance(child, str):
                    visual_texts.append(child.casefold())
                else:
                    collect_visuals(child)
        elif isinstance(value, list):
            for child in value:
                collect_visuals(child)
    collect_visuals(plan)
    visual_patterns = (
        r"\b(?:nude|naked) (?:person|man|woman|body)\b",
        r"\b(?:pornography|pornographic|sexual act|explicit sexual)\b",
        r"\b(?:genitals|graphic gore|self-harm scene|suicide attempt)\b",
        r"\b(?:bloodied body|graphic injury|disembowel)\b",
    )
    if any(re.search(pattern, text) for text in visual_texts for pattern in visual_patterns):
        violations.append("explicit_or_triggering_visual_prompt at visual_prompt")

    if violations:
        raise ValueError(
            "Media rulebook rejected content: " + "; ".join(sorted(set(violations)))
        )

    flags = ["human_review_required", "ai_media_disclosure_required_if_realistic"]
    return flags


def build_rulebook_metadata(pillar: dict[str, Any], post_type: str) -> dict[str, Any]:
    if post_type not in POST_TYPES:
        raise ValueError(f"Unsupported post type: {post_type}")
    return {
        "version": RULEBOOK_VERSION,
        "pillar": pillar["id"],
        "pillar_label": pillar["label"],
        "pillar_target_share_percent": pillar["share"],
        "post_type": post_type,
        "format_spec": dict(POST_TYPES[post_type]),
        "audience_assumption": TARGET_AUDIENCE,
        "language_assumption": DEFAULT_LANGUAGE,
        "platform_assumptions": list(TARGET_PLATFORMS),
        "verified_features": list(VERIFIED_FEATURES),
    }
