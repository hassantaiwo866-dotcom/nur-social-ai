"""Conservative image integrity checks for generated scene assets.

These checks detect technical defects and framing risks, not anatomy correctness
or semantic suitability. Human review remains mandatory.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageStat


def inspect_generated_scenes(paths) -> dict:
    results=[]
    failures=[]
    for index, raw in enumerate(paths):
        path=Path(raw)
        item={"scene":index+1,"exists":path.is_file()}
        if not path.is_file():
            item["status"]="missing"; failures.append(f"scene_{index+1}_missing"); results.append(item); continue
        try:
            with Image.open(path) as opened:
                opened.verify()
            with Image.open(path) as opened:
                image=opened.convert("RGB")
                width,height=image.size
                stats=ImageStat.Stat(image)
                luminance=0.2126*stats.mean[0]+0.7152*stats.mean[1]+0.0722*stats.mean[2]
                item.update({"width":width,"height":height,"mean_luminance":round(luminance,2)})
                if width<720 or height<1280:
                    item["status"]="low_resolution"; failures.append(f"scene_{index+1}_low_resolution")
                elif height<=width:
                    item["status"]="not_portrait"; failures.append(f"scene_{index+1}_not_portrait")
                elif luminance<12 or luminance>246:
                    item["status"]="extreme_exposure"; failures.append(f"scene_{index+1}_extreme_exposure")
                else:
                    item["status"]="technical_checks_passed"
        except Exception as exc:
            item["status"]="invalid_image"; item["error_type"]=type(exc).__name__
            failures.append(f"scene_{index+1}_invalid_image")
        results.append(item)
    return {
        "status":"failed" if failures else "technical_checks_passed",
        "checks":results,"failures":failures,
        "manual_review_required":True,
        "limitations":["Cannot reliably detect fused fingers, extra limbs, identity drift, warped screens, text gibberish, triggering imagery or story mismatch."]
    }
