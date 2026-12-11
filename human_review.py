"""Human review checklist and scored approval gate for Nūr media."""
from __future__ import annotations

REVIEW_ITEMS = (
    {"id":"visual_relevance","label":"Visual relevance and story continuity","question":"Do scenes depict the narration, feel coherent, and avoid distracting repetition?","required":True},
    {"id":"mobile_legibility","label":"Mobile text legibility","question":"Are captions and overlays readable on a phone without clipping?","required":True},
    {"id":"audio_clarity","label":"Audio and narration","question":"Is narration clear, natural, correctly pronounced, and free from clipping or distracting sound?","required":True},
    {"id":"audience_sensitivity","label":"Audience dignity and sensitivity","question":"Does the content respect the audience and avoid shame, guilt, fear, humiliation, and manipulation?","required":True},
    {"id":"factual_accuracy","label":"Factual and product-claim accuracy","question":"Are statements factual, and are all Nūr feature claims verified against the current app?","required":True},
    {"id":"practical_value","label":"Practical value and payoff","question":"Does the ending offer a clear, realistic, user-controlled next step?","required":True},
    {"id":"rights_attribution","label":"Source rights and attribution","question":"Have source pages, licence terms, attribution, and any required restrictions been reviewed?","required":True},
    {"id":"brand_consistency","label":"Brand consistency","question":"Does the content follow Nūr's identity and spell the brand correctly?","required":True},
)

REVIEW_DECISIONS = ("pending", "approved", "needs_revision", "rejected")
SCORE_CRITERIA = ("hook", "message", "script", "visuals", "sound_and_captions", "payoff")
ROLE_CHECKS = {
    "engineering": ("dimensions", "duration", "audio", "text_overflow", "internal_labels"),
    "media": ("anatomy", "continuity", "lighting", "pacing", "voice_pronunciation"),
    "marketing": ("hook", "audience_fit", "single_message", "call_to_action"),
    "founder": ("truth", "faith_content", "product_claims", "final_approval"),
}
APPROVAL_MINIMUM = 24
CRITERION_MINIMUM = 3


def build_human_review_checklist() -> dict:
    return {
        "status":"pending", "decision":"pending", "reviewer_notes":"",
        "items":[{**item,"status":"pending","notes":""} for item in REVIEW_ITEMS],
        "score":{"criteria":{key:None for key in SCORE_CRITERIA},"total":None,"minimum_total":APPROVAL_MINIMUM,"minimum_each":CRITERION_MINIMUM},
        "role_checks":{role:{key:{"status":"pending","notes":""} for key in checks} for role,checks in ROLE_CHECKS.items()},
        "rejection_reason":"",
        "ai_media_disclosure":{"required_if_realistic":True,"status":"pending"},
        "approval_required_before_publishing":True,
    }


def evaluate_review_score(criteria: dict) -> dict:
    if not isinstance(criteria, dict):
        raise ValueError("Review scores must be an object.")
    missing=[key for key in SCORE_CRITERIA if key not in criteria]
    if missing:
        raise ValueError("Missing review scores: "+", ".join(missing))
    normalized={}
    for key in SCORE_CRITERIA:
        value=criteria[key]
        if not isinstance(value,int) or isinstance(value,bool) or not 1 <= value <= 5:
            raise ValueError(f"{key} score must be an integer from 1 to 5.")
        normalized[key]=value
    total=sum(normalized.values())
    minimum=min(normalized.values())
    return {
        "criteria":normalized,"total":total,"minimum":minimum,
        "threshold":APPROVAL_MINIMUM,"criterion_minimum":CRITERION_MINIMUM,
        "score_passed":total>=APPROVAL_MINIMUM and minimum>=CRITERION_MINIMUM,
    }


def validate_review_submission(submission: dict) -> dict:
    if not isinstance(submission,dict):
        raise ValueError("Review submission must be an object.")
    score=evaluate_review_score(submission.get("scores",{}))
    role_checks=submission.get("role_checks")
    if not isinstance(role_checks,dict):
        raise ValueError("All role checks must be submitted.")
    missing_roles=set(ROLE_CHECKS)-set(role_checks)
    if missing_roles:
        raise ValueError("Missing role checks: "+", ".join(sorted(missing_roles)))
    failed=[]
    for role, required in ROLE_CHECKS.items():
        checks=role_checks[role]
        if not isinstance(checks,dict):
            raise ValueError(f"{role} checks must be an object.")
        for item in required:
            if checks.get(item) is not True:
                failed.append(f"{role}.{item}")
    hard_rules_passed=submission.get("hard_rules_passed") is True
    disclosure=submission.get("ai_disclosure_confirmed") is True
    requested_decision=submission.get("decision", "pending")
    if requested_decision not in REVIEW_DECISIONS:
        raise ValueError("Review decision must be pending, approved, needs_revision or rejected.")
    decision="approved" if score["score_passed"] and not failed and hard_rules_passed and disclosure else "needs_revision"
    reason=str(submission.get("rejection_reason") or "").strip()
    if requested_decision == "rejected":
        decision="rejected"
        if not reason:
            raise ValueError("A rejection reason is required.")
    elif requested_decision == "needs_revision":
        decision="needs_revision"
        if not reason:
            raise ValueError("A revision reason is required.")
    if decision!="approved" and not reason:
        reason="Approval gate not met: "+("; ".join(failed) if failed else "score, hard-rule or AI-disclosure requirement failed")
    if decision=="approved" and reason:
        decision="needs_revision"
        reason="An approval cannot include an unresolved rejection reason."
    return {"decision":decision,"score":score,"failed_role_checks":failed,
            "hard_rules_passed":hard_rules_passed,"ai_disclosure_confirmed":disclosure,
            "rejection_reason":reason,"publishing_eligible":False,
            "note":"Approval records founder review only; publishing remains a separate human-controlled action."}
