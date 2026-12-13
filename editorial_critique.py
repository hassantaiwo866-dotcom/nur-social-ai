"""Second-model editorial critique for Nūr before media generation.

The critic is a different configured provider from the author where possible.
It returns structured observations only; it never rewrites the founder's brief.
"""
from __future__ import annotations

import json
from typing import Any


def build_critique_prompt(plan: dict[str, Any]) -> str:
    compact = {
        "pillar": plan.get("pillar_label"),
        "headline": (plan.get("graphic") or {}).get("headline"),
        "subtext": (plan.get("graphic") or {}).get("subtext"),
        "caption_video": plan.get("caption_video"),
        "scenes": [
            {
                "beat": scene.get("beat"),
                "voiceover": scene.get("voiceover"),
                "on_screen_text": scene.get("on_screen_text"),
                "image_prompt": scene.get("image_prompt"),
                "character_id": scene.get("character_id"),
                "character_direction": scene.get("character_direction"),
                "camera_direction": scene.get("camera_direction"),
                "movement": scene.get("movement"),
                "sound_effect": scene.get("sound_effect"),
                "ambient_sound": scene.get("ambient_sound"),
            }
            for scene in (plan.get("video") or {}).get("scenes", [])
            if isinstance(scene, dict)
        ],
    }
    return (
        "You are an independent editorial safety and quality reviewer for Nūr. "
        "Review the content against these rules: no shame, guilt, fear, mockery, "
        "fake scarcity, invented statistics, medical claims, guaranteed outcomes, "
        "unverified Nūr product claims, explicit or triggering imagery, or unsourced "
        "religious material. The audience assumptions are adults 18–35 in Nigeria. "
        "The content should recognise a real experience, teach one useful thing, "
        "give one practical action, or show verified Nūr progress. Check the hook, "
        "message clarity, script coherence, visual prompt suitability, captions, "
        "sound direction and payoff. For visuals, verify every scene follows the same recurring lead and contains no contradictory named or gendered protagonist. For sound, inspect both sound_effect and ambient_sound in every scene; missing or none directions are incomplete. Return JSON only with exactly these keys: "
        "approved (boolean), blocking_issues (array of concise strings), "
        "suggestions (array of concise strings), criteria (object with hook, message, "
        "script, visuals, sound_and_captions, payoff; each value 1–5 integer). "
        "A blocking issue is reserved for a hard-rule violation or a materially "
        "misleading/unsafe message. Suggestions are non-blocking. Do not invent "
        "religious sources or claim you verified product functionality.\n\n"
        + json.dumps(compact, ensure_ascii=False)
    )


def parse_critique(raw: str) -> dict[str, Any]:
    text = str(raw or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Second-model critique did not return a JSON object.")
    result = json.loads(text[start:end + 1])
    if not isinstance(result, dict) or not isinstance(result.get("approved"), bool):
        raise ValueError("Second-model critique is missing its approval decision.")
    for key in ("blocking_issues", "suggestions"):
        if not isinstance(result.get(key), list) or not all(isinstance(x, str) for x in result[key]):
            raise ValueError(f"Second-model critique has invalid {key}.")
    criteria = result.get("criteria")
    required = ("hook", "message", "script", "visuals", "sound_and_captions", "payoff")
    if not isinstance(criteria, dict):
        raise ValueError("Second-model critique is missing its six quality criteria.")
    for key in required:
        value = criteria.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 5:
            raise ValueError(f"Second-model critique has an invalid {key} score.")
    return {
        "approved": result["approved"],
        "blocking_issues": result["blocking_issues"][:12],
        "suggestions": result["suggestions"][:12],
        "criteria": {key: criteria[key] for key in required},
    }
