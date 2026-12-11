"""Apply a human approval submission to a private Nūr media review package."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from human_review import validate_review_submission


def apply_review(package_path: str | Path, submission_path: str | Path) -> dict:
    package_path=Path(package_path)
    submission_path=Path(submission_path)
    package=json.loads(package_path.read_text(encoding="utf-8"))
    submission=json.loads(submission_path.read_text(encoding="utf-8"))
    result=validate_review_submission(submission)
    package["human_review"]={
        "status":"completed" if result["decision"] in ("approved","rejected","needs_revision") else "pending",
        **result,
        "reviewer_notes":str(submission.get("reviewer_notes") or "")[:2000],
    }
    package["publication_status"]="not_published"
    package_path.write_text(json.dumps(package,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def main() -> None:
    parser=argparse.ArgumentParser(description="Record a Nūr Media Rulebook human review verdict.")
    parser.add_argument("--package",required=True,help="Path to latest_post.json")
    parser.add_argument("--submission",required=True,help="Path to a founder-approved review submission JSON")
    args=parser.parse_args()
    result=apply_review(args.package,args.submission)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result["decision"]!="approved":
        raise SystemExit(2)


if __name__=="__main__":
    main()
