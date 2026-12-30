"""Prepare manual platform packaging from a private Nūr review package.

This module prepares captions, hashtags, technical specifications and handoff
checklists. It never publishes, schedules, uploads or applies platform AI labels.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from media_rulebook import validate_content

PLATFORM_SPECS: dict[str, dict[str, Any]] = {
    "tiktok": {
        "label": "TikTok",
        "primary_asset": "nur_reel.mp4",
        "aspect": "9:16",
        "caption_limit": 2200,
        "hashtag_limit": 8,
        "safe_zone_top_percent": 10,
        "safe_zone_bottom_percent": 20,
        "max_duration_seconds": 180,
        "ai_disclosure_setting": "Apply TikTok's AI-generated content label manually when prompted.",
        "manual_only": True,
        "notes": "Keep caption text and key overlays clear of the bottom interface area.",
    },
    "instagram": {
        "label": "Instagram",
        "primary_asset": "nur_reel.mp4",
        "secondary_asset": "nur_post.png",
        "aspect": "9:16",
        "caption_limit": 2200,
        "hashtag_limit": 10,
        "safe_zone_top_percent": 10,
        "safe_zone_bottom_percent": 15,
        "max_duration_seconds": 90,
        "ai_disclosure_setting": "Use Instagram's AI label control manually if available for the account.",
        "manual_only": True,
        "notes": "Reels and the 4:5 editorial poster are packaged separately for manual selection.",
    },
    "youtube_shorts": {
        "label": "YouTube Shorts",
        "primary_asset": "nur_reel.mp4",
        "aspect": "9:16",
        "caption_limit": 5000,
        "hashtag_limit": 8,
        "safe_zone_top_percent": 10,
        "safe_zone_bottom_percent": 15,
        "max_duration_seconds": 180,
        "ai_disclosure_setting": "Add a disclosure in the description; YouTube's synthetic-media label is set manually at upload.",
        "manual_only": True,
        "notes": "Title and description are drafts; upload, thumbnail and labelling remain manual.",
    },
    "facebook": {
        "label": "Facebook",
        "primary_asset": "nur_reel.mp4",
        "aspect": "9:16",
        "caption_limit": 5000,
        "hashtag_limit": 6,
        "safe_zone_top_percent": 10,
        "safe_zone_bottom_percent": 20,
        "max_duration_seconds": 180,
        "ai_disclosure_setting": "Include the AI-generated disclosure in the post text manually.",
        "manual_only": True,
        "notes": "Reel caption is intentionally restrained; no auto-cross-posting.",
    },
    "linkedin": {
        "label": "LinkedIn",
        "primary_asset": "nur_reel.mp4",
        "secondary_asset": "nur_post.png",
        "aspect": "9:16 or 1:1",
        "caption_limit": 3000,
        "hashtag_limit": 5,
        "safe_zone_top_percent": 10,
        "safe_zone_bottom_percent": 15,
        "max_duration_seconds": 600,
        "ai_disclosure_setting": "Include the AI-generated disclosure in the post text manually.",
        "manual_only": True,
        "notes": "Draft is text-led and professional; platform upload and AI label remain manual.",
    },
    "reddit": {
        "label": "Reddit",
        "primary_asset": "nur_post.png",
        "aspect": "4:5",
        "caption_limit": 10000,
        "hashtag_limit": 0,
        "safe_zone_top_percent": 0,
        "safe_zone_bottom_percent": 0,
        "max_duration_seconds": None,
        "ai_disclosure_setting": "Disclose AI-generated media in the post body and check the target subreddit's AI-media rules.",
        "manual_only": True,
        "notes": "Reddit is always manual: no API posting, no scheduling, no engagement automation. Check subreddit rules, flair and self-promotion limits before posting.",
    },
}

_HASHTAG_PATTERN = re.compile(r"#[\w\u00c0-\u024f]+", re.UNICODE)
_BRAND_LINE = "Build the person you want to become."
_DISCLOSURE = "Disclosure: visuals and voiceover are AI-generated and reviewed by a human before sharing."


def _split_caption(text: str, hashtag_limit: int) -> tuple[str, list[str]]:
    body = " ".join(str(text or "").split())
    tags = _HASHTAG_PATTERN.findall(body)
    unique: list[str] = []
    for tag in tags:
        if tag not in unique:
            unique.append(tag)
    unique = unique[:hashtag_limit] if hashtag_limit else []
    without_tags = _HASHTAG_PATTERN.sub("", body)
    without_tags = " ".join(without_tags.split())
    return without_tags, unique


def _fit_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text[: max(0, limit - 1)].rsplit(" ", 1)[0].rstrip(" ,;:")
    return (cut or text[: max(0, limit - 1)]) + "…"


def _gate_state(package: dict[str, Any], *, allow_draft: bool) -> dict[str, Any]:
    qa = package.get("qa") if isinstance(package.get("qa"), dict) else {}
    review = package.get("human_review") if isinstance(package.get("human_review"), dict) else {}
    qa_ok = qa.get("status") == "passed"
    review_ok = review.get("decision") == "approved"
    if not qa_ok:
        raise ValueError("Packaging requires a passed technical QA report.")
    if not review_ok and not allow_draft:
        raise ValueError("Packaging requires founder approval; pass allow_draft=True for rehearsal drafts only.")
    return {
        "qa_status": qa.get("status"),
        "human_review_decision": review.get("decision", "pending"),
        "package_state": "approved_for_manual_handoff" if review_ok else "draft_for_review_only",
        "publishing_eligible": False,
        "publishing_connected": False,
    }


def prepare_platform_package(package: dict[str, Any], platform: str, *,
                             allow_draft: bool = False) -> dict[str, Any]:
    """Build one platform's manual handoff package from a private review package."""
    if platform not in PLATFORM_SPECS:
        raise ValueError(f"Unsupported packaging platform: {platform}")
    if not isinstance(package, dict):
        raise ValueError("Review package must be an object.")
    spec = PLATFORM_SPECS[platform]
    gates = _gate_state(package, allow_draft=allow_draft)
    source_caption = package.get("video_caption") or package.get("image_caption") or ""
    body, hashtags = _split_caption(source_caption, spec["hashtag_limit"])
    if not body:
        body = _BRAND_LINE
    if _BRAND_LINE not in body and len(body) + len(_BRAND_LINE) + 2 <= spec["caption_limit"]:
        body = f"{body}\n\n{_BRAND_LINE}"
    if platform == "reddit":
        # Reddit's configured hashtag limit is zero; keep hashtags out of the body.
        caption = _fit_text(f"{body}\n\n{_DISCLOSURE}", spec["caption_limit"])
    else:
        # Keep the branded close and selected tags within the platform caption budget.
        suffix = "\n\n" + " ".join(hashtags) if hashtags else ""
        available = spec["caption_limit"] - len(suffix)
        if available <= 0:
            raise ValueError("Platform caption limit is too small for the selected hashtags.")
        caption = _fit_text(body, available) + suffix
    validate_content({"platform_caption": caption})

    handoff = [
        "Download the private review assets from the workflow artifact or Studio download route.",
        "Inspect the final image and video on a phone for legibility, anatomy, continuity and audio clarity.",
        "Confirm rulebook, rights/attribution and founder approval before any manual share.",
        spec["ai_disclosure_setting"],
        spec["notes"],
        "Publishing is not connected; any sharing is a separate human-controlled action.",
    ]
    if platform == "reddit":
        handoff.insert(3, "Reddit: choose a subreddit manually, read its rules and flair requirements, and never automate posting or voting.")

    return {
        "platform": platform,
        "label": spec["label"],
        "spec": dict(spec),
        "assets": [spec["primary_asset"]] + ([spec["secondary_asset"]] if spec.get("secondary_asset") else []),
        "caption": caption,
        "hashtags": hashtags,
        "ai_disclosure_text": _DISCLOSURE,
        "manual_handoff": handoff,
        "publish_action": "manual_only",
        **gates,
    }


def write_platform_packages(package: dict[str, Any], output_dir: str | Path, *,
                            platforms: tuple[str, ...] = tuple(PLATFORM_SPECS),
                            allow_draft: bool = False) -> list[Path]:
    """Write per-platform JSON packages and one Markdown handoff checklist."""
    prepared = [prepare_platform_package(package, platform, allow_draft=allow_draft)
                for platform in platforms]
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for item in prepared:
        path = root / f"{item['platform']}.json"
        path.write_text(json.dumps(item, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(path)

    lines = ["# Nūr manual platform packaging", "",
             "Publishing is not connected. These are manual handoff drafts only.", ""]
    for item in prepared:
        lines.extend([
            f"## {item['label']} ({item['package_state']})",
            f"- Primary asset: `{item['spec']['primary_asset']}`",
            f"- Aspect / safe zones: {item['spec']['aspect']}; top {item['spec']['safe_zone_top_percent']}%, bottom {item['spec']['safe_zone_bottom_percent']}%",
            f"- AI disclosure: {item['ai_disclosure_text']}",
            "- Caption draft:",
            "```text",
            item["caption"],
            "```",
            "- Manual steps:",
        ])
        lines.extend(f"  {step}" for step in item["manual_handoff"])
        lines.append("")
    handoff_path = root / "handoff.md"
    handoff_path.write_text("\n".join(lines), encoding="utf-8")
    written.append(handoff_path)
    return written


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Prepare manual platform packages from latest_post.json.")
    parser.add_argument("package", help="Path to latest_post.json")
    parser.add_argument("output_dir", help="Directory for packaging output")
    parser.add_argument("--draft", action="store_true", help="Allow unapproved rehearsal drafts")
    args = parser.parse_args()
    data = json.loads(Path(args.package).read_text(encoding="utf-8"))
    files = write_platform_packages(data, args.output_dir, allow_draft=args.draft)
    for path in files:
        print(path)
