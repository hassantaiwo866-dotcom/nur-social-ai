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
        "sound direction and payoff. Return JSON only with exactly these keys: "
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


def critique_with_gemini(plan: dict[str, Any], api_key: str, preferred: str | None = None) -> dict[str, Any]:
    from editorial_critique import build_critique_prompt, parse_critique
    model=discover_gemini_model(api_key,preferred)
    response=post_gemini_with_retries(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key":api_key,"Content-Type":"application/json"},
        json={
            "systemInstruction":{"parts":[{"text":"You are an independent reviewer. Return only the requested JSON."}]},
            "contents":[{"role":"user","parts":[{"text":build_critique_prompt(plan)}]}],
            "generationConfig":{"temperature":0.1,"responseMimeType":"application/json"},
        },
        timeout=(45,60),
    )
    if not response.ok:
        raise RuntimeError("Gemini critique "+provider_error(response))
    raw=response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return {"provider":"gemini","model":model,**parse_critique(raw)}


def critique_with_groq(plan: dict[str, Any], api_key: str, preferred: str | None = None) -> dict[str, Any]:
    from editorial_critique import build_critique_prompt, parse_critique
    model=discover_groq_model(api_key,preferred)
    response=requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json"},
        json={"model":model,"messages":[
            {"role":"system","content":"You are an independent reviewer. Return only the requested JSON."},
            {"role":"user","content":build_critique_prompt(plan)},
        ],"temperature":0.1,"response_format":{"type":"json_object"}},
        timeout=90,
    )
    if not response.ok:
        raise RuntimeError("Groq critique "+provider_error(response))
    raw=response.json()["choices"][0]["message"]["content"]
    return {"provider":"groq","model":model,**parse_critique(raw)}


def run_second_model_critique(plan: dict[str, Any], author_provider: str | None = None) -> dict[str, Any]:
    """Require an alternate configured provider for strict production runs."""
    gemini_key=os.environ.get("GEMINI_API_KEY","").strip()
    groq_key=os.environ.get("GROQ_API_KEY","").strip()
    candidates=[]
    if author_provider != "gemini" and gemini_key:
        candidates.append(("gemini",lambda:critique_with_gemini(plan,gemini_key,os.environ.get("GEMINI_MODEL")))
    if author_provider != "groq" and groq_key:
        candidates.append(("groq",lambda:critique_with_groq(plan,groq_key,os.environ.get("GROQ_MODEL")))
    if not candidates:
        if os.getenv("NUR_STRICT_AI_MEDIA","").strip().lower() in ("1","true","yes"):
            raise RuntimeError("Strict AI media mode requires a second configured editorial provider for independent critique.")
        return {"status":"unavailable","reason":"No alternate configured provider","human_review_required":True}
    failures=[]
    for name,call in candidates:
        try:
            result=call()
            result["status"]="completed"
            result["author_provider"]=author_provider
            if not result["approved"] or result["blocking_issues"]:
                raise RuntimeError("Independent editorial critique rejected content: "+ "; ".join(result["blocking_issues"][:5]))
            return result
        except Exception as exc:
            failures.append(f"{name}: {type(exc).__name__}: {sanitize_diagnostic_text(exc,220)}")
    raise RuntimeError("Independent editorial critique failed: "+" | ".join(failures))
