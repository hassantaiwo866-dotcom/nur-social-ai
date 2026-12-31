
import asyncio
import json
import math
import os
import random
from story_format import validate_story_plan, scene_defaults_for_beat, complete_missing_captions, repair_payoff_action, align_scene_captions
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.parse
import wave
from pathlib import Path
from typing import Any, Callable

import edge_tts
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps
from duration_policy import apply_voice_tempo, plan_voice_tempo
from media_quality import (
    enhance_photo, render_scene_frame, render_scene_overlay, render_editorial_poster,
    join_video_segments, voice_audio_filter, VIDEO_TRANSITION_DURATION,
)
from visual_providers import generate_gemini_image, search_pixabay_photo, search_pixabay_video
from cloudflare_visuals import generate_klein_image as generate_cloudflare_image
from visual_prompting import compose_generation_prompt, build_stock_search_query
from visual_continuity import scene_sequence_direction
from story_mode import apply_original_story_policy, CHARACTER_ID, CHARACTER_DESCRIPTION
from character_story_art import render_character_scene, make_reference_thumbnail, reference_fingerprint, generate_consistent_scene_set
from storytelling import build_audience_connection_direction
from editorial_quality import evaluate_editorial_plan
from production_reliability import (
    new_run_manifest, update_stage, record_failure, save_run_manifest,
    sanitize_diagnostic_text, checkpoint_valid, checkpoint_record,
)
from provider_orchestrator import (
    classify_provider_error, new_trace, run_with_fallback,
    ProviderCallError, ProviderExhaustedError,
)
PROVIDER_TRACE: list[dict[str, Any]] = []
from scene_video_provider import generate_agnes_scene_clip
from brand_tokens import PALETTE_HEX, WORDMARK, TAGLINE
from media_rulebook import (
    PILLARS, POST_TYPES, choose_pillar, choose_post_type,
    validate_content, build_rulebook_metadata,
)
from timed_captions import write_combined_srt, build_production_caption_tracks
from media_quality import burn_subtitle_track
from human_review import build_human_review_checklist
from visual_checks import inspect_generated_scenes


ROOT = Path(__file__).resolve().parent
BATCH_DAY = os.getenv("NUR_BATCH_DAY", "").strip()
OUTPUT = ROOT / "output" / (f"day_{int(BATCH_DAY):02d}" if BATCH_DAY.isdigit() and int(BATCH_DAY) > 0 else "")
OUTPUT.mkdir(parents=True, exist_ok=True)

WIDTH = 1080
HEIGHT = 1920
FPS = 24

DEEP_FOREST = PALETTE_HEX["deep_forest"]
PRIMARY_EMERALD = PALETTE_HEX["primary_emerald"]
LIVING_GREEN = PRIMARY_EMERALD
NEAR_BLACK = PALETTE_HEX["near_black"]
WARM_IVORY = PALETTE_HEX["warm_ivory"]
MUTED_GOLD = PALETTE_HEX["muted_gold"]
EARTH_BRONZE = PALETTE_HEX["earth_bronze"]
CHARCOAL = PALETTE_HEX["charcoal"]

VIDEO_CATEGORIES = [
    "Awareness and digital habits",
    "Practical education and focus",
    "Recovery without shame",
    "Intentional living",
    "Discipline and personal growth",
]


def run_command(command):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        # Subprocess output may contain provider URLs, request data or credentials.
        # Keep diagnostics useful without echoing raw commands or stderr into Actions logs.
        detail = sanitize_diagnostic_text(result.stderr, 500)
        raise RuntimeError(
            f"Command failed (exit {result.returncode}): {detail}"
        )

    return result.stdout.strip()


def require_tools():
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"{tool} is not installed.")


def load_json(path, default):
    path = Path(path)

    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def save_json(path, data):
    Path(path).write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def font(size, serif=False, bold=False):
    if serif:
        filename = (
            "DejaVuSerif-Bold.ttf"
            if bold else "DejaVuSerif.ttf"
        )
    else:
        filename = (
            "DejaVuSans-Bold.ttf"
            if bold else "DejaVuSans.ttf"
        )

    candidates = [
        f"/usr/share/fonts/truetype/dejavu/{filename}",
        f"/usr/share/fonts/dejavu/{filename}",
    ]

    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)

    return ImageFont.load_default()


def wrap_text(text, selected_font, draw, max_width):
    words = str(text).split()
    lines = []
    current = ""

    for word in words:
        candidate = f"{current} {word}".strip()
        bounds = draw.textbbox(
            (0, 0),
            candidate,
            font=selected_font,
        )

        if bounds[2] - bounds[0] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def enforce_wordmark(value):
    if not isinstance(value, str):
        return value

    return (
        value.replace("NŪR", "Nūr")
        .replace("NUR", "Nūr")
        .replace("N□R", "Nūr")
    )



def _model_name(item):
    return str(item.get("name") or item.get("id") or "").strip().rsplit("/", 1)[-1]


def discover_gemini_model(api_key, preferred=None, excluded=None, session=requests):
    r=session.get("https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key":api_key},params={"pageSize":1000},timeout=30)
    r.raise_for_status()
    models=r.json().get("models",[])
    names=[_model_name(m) for m in models if "generateContent" in m.get("supportedGenerationMethods",[])]
    excluded=set(excluded or [])
    names=[n for n in names if n not in excluded]
    if preferred and preferred in names and preferred != "gemini-2.5-flash": return preferred
    if not names: raise RuntimeError("Gemini account exposes no usable generateContent models.")
    # Prefer the model explicitly recommended by the API's 404 response, then
    # newer Flash families. Avoid selecting Gemini 2.5 Flash as a first choice.
    for candidate in ("gemini-3.8-flash","gemini-3.0-flash"):
        if candidate in names: return candidate
    flash=sorted(n for n in names if "flash" in n.lower() and n != "gemini-2.5-flash")
    if flash: return flash[0]
    legacy_flash=sorted(n for n in names if "flash" in n.lower())
    if legacy_flash: return legacy_flash[0]
    return sorted(names)[0]


def derive_editorial_topic_slug(plan):
    """Derive a stable machine slug when a provider omits this non-editorial field."""
    import re
    import unicodedata

    graphic = plan.get("graphic") if isinstance(plan.get("graphic"), dict) else {}
    video = plan.get("video") if isinstance(plan.get("video"), dict) else {}
    source = video.get("title") or graphic.get("headline") or "nur-editorial"
    ascii_text = unicodedata.normalize("NFKD", str(source)).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return (slug or "nur-editorial")[:72].strip("-") or "nur-editorial"


def _groq_model_id(item):
    """Keep the exact provider model ID, including its required organisation prefix."""
    return str(item.get("id") or item.get("name") or "").strip()


def discover_groq_model(api_key, preferred=None, session=requests):
    r=session.get("https://api.groq.com/openai/v1/models",
        headers={"Authorization":f"Bearer {api_key}"},timeout=30)
    r.raise_for_status()
    names=[_groq_model_id(m) for m in r.json().get("data",[]) if m.get("active",True)]
    if not names: raise RuntimeError("Groq account exposes no active models.")

    # Avoid tiny or specialised models for multi-field editorial JSON. They are
    # often technically available but unreliable at following the production schema.
    def suitable(name):
        lowered = name.lower()
        if any(token in lowered for token in ("allam", "whisper", "guard", "embedding", "7b", "8b", "11b")):
            return False
        return (
            "gpt-oss" in lowered
            or any(size in lowered for size in ("20b", "32b", "70b", "90b", "120b"))
        )

    if preferred and preferred in names and suitable(preferred):
        return preferred

    priorities = (
        "openai/gpt-oss-120b",
        "llama-3.3-70b-versatile",
        "qwen/qwen3-32b",
        "openai/gpt-oss-20b",
    )
    for candidate in priorities:
        if candidate in names and suitable(candidate):
            return candidate

    capable = sorted(name for name in names if suitable(name))
    if capable:
        return capable[0]
    raise RuntimeError(
        "Groq exposes no suitable editorial model (requires a capable general-purpose model; "
        "small 7B/8B and specialised models are excluded)."
    )


def provider_error(response):
    try: detail=response.json()
    except ValueError: detail=response.text
    return sanitize_diagnostic_text(f"HTTP {response.status_code}: {str(detail)[:500]}", 500)


def post_groq_with_retries(url, *, attempts=3, **request_kwargs):
    """Retry transient Groq critique transport/status failures within a fixed bound."""
    transient_statuses = (429, 500, 502, 503, 504)
    for attempt in range(attempts):
        try:
            response = requests.post(url, **request_kwargs)
        except (requests.Timeout, requests.ConnectionError) as error:
            if attempt == attempts - 1:
                raise RuntimeError(
                    f"Groq critique request failed after {attempts} attempts ({type(error).__name__})."
                ) from None
            delay = 2 ** attempt
            print(
                f"Groq critique transport {type(error).__name__}; "
                f"retrying in {delay}s (attempt {attempt + 2}/{attempts})."
            )
            time.sleep(delay)
            continue

        if response.status_code not in transient_statuses or attempt == attempts - 1:
            return response

        delay = 2 ** attempt
        print(
            f"Groq critique returned transient HTTP {response.status_code}; "
            f"retrying in {delay}s (attempt {attempt + 2}/{attempts})."
        )
        time.sleep(delay)

    raise RuntimeError("Groq critique request ended without a response.")


def post_gemini_with_retries(url, *, attempts=3, **request_kwargs):
    """Retry transient HTTP and transport failures without exceeding the attempt limit."""
    transient_statuses = (429, 500, 502, 503, 504)
    for attempt in range(attempts):
        try:
            response = requests.post(url, **request_kwargs)
        except (requests.Timeout, requests.ConnectionError) as error:
            if attempt == attempts - 1:
                raise RuntimeError(
                    f"Gemini request failed after {attempts} attempts ({type(error).__name__})."
                ) from None
            delay = 2 ** attempt
            print(
                f"Gemini transport {type(error).__name__}; "
                f"retrying in {delay}s (attempt {attempt + 2}/{attempts})."
            )
            time.sleep(delay)
            continue

        if response.status_code not in transient_statuses or attempt == attempts - 1:
            return response

        delay = 2 ** attempt
        print(
            f"Gemini returned transient HTTP {response.status_code}; "
            f"retrying in {delay}s (attempt {attempt + 2}/{attempts})."
        )
        time.sleep(delay)

    raise RuntimeError("Gemini request ended without a response.")


ASSET_ATTRIBUTIONS=[]
_USED_ASSET_IDS=set()


def _clean_metadata(value):
    import html, re
    raw=value.get("value","") if isinstance(value,dict) else value or ""
    return " ".join(html.unescape(re.sub(r"<[^>]+>"," ",str(raw))).split())


def _commons_license_allowed(short_name, license_url):
    label,url=str(short_name or "").lower(),str(license_url or "").lower()
    if not label or not url or any(x in label for x in ("noncommercial","no derivatives","-nc","-nd")):
        return False
    return ("creativecommons.org/publicdomain/zero" in url or
        "creativecommons.org/licenses/by/" in url or
        "creativecommons.org/licenses/by-sa/" in url or "public domain" in label or "public domain" in url)


def _normalise_download(content,width,height,destination):
    destination=Path(destination)
    if not content or len(content)<5000: raise RuntimeError("Image file is empty or unusually small.")
    destination.write_bytes(content)
    try:
        with Image.open(destination) as im: im.verify()
        with Image.open(destination) as im:
            if im.width<320 or im.height<240: raise RuntimeError("Image dimensions are too small.")
            ImageOps.fit(im.convert("RGB"),(width,height),method=Image.Resampling.LANCZOS).save(destination,format="JPEG",quality=94,optimize=True)
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise RuntimeError("Image could not be validated or processed.") from exc
    return destination


def _search_commons(query,width,height,destination):
    r=requests.get("https://commons.wikimedia.org/w/api.php",params={
        "action":"query","generator":"search","gsrsearch":query,"gsrnamespace":6,"gsrlimit":15,
        "prop":"imageinfo","iiprop":"url|extmetadata",
        "iiextmetadatafilter":"LicenseShortName|LicenseUrl|Artist|Attribution|Restrictions","format":"json"},
        headers={"User-Agent":"NurSocialAI/1.0 (editorial media sourcing)"},timeout=30)
    r.raise_for_status()
    pages=list(r.json().get("query",{}).get("pages",{}).values()); random.shuffle(pages)
    for page in pages:
        infos=page.get("imageinfo") or []
        if not infos: continue
        info=infos[0]; meta=info.get("extmetadata",{})
        lic=_clean_metadata(meta.get("LicenseShortName")); licurl=_clean_metadata(meta.get("LicenseUrl"))
        if _clean_metadata(meta.get("Restrictions")) or not _commons_license_allowed(lic,licurl): continue
        aid=str(page.get("pageid") or page.get("title") or "")
        if aid in _USED_ASSET_IDS: continue
        url=info.get("thumburl") or info.get("url")
        if not url: continue
        try:
            img=requests.get(url,timeout=60); img.raise_for_status()
            path=_normalise_download(img.content,width,height,destination)
            _USED_ASSET_IDS.add(aid)
            ASSET_ATTRIBUTIONS.append({"provider":"Wikimedia Commons","asset_id":aid,
                "title":page.get("title"),"creator":_clean_metadata(meta.get("Attribution") or meta.get("Artist")),
                "source_page":info.get("descriptionurl"),"license":lic,"license_url":licurl})
            return path
        except Exception as exc: print(f"Skipping Commons result: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
    raise RuntimeError("No unused Commons image with an accepted, identified licence was found.")


def _generate_local_illustration(prompt, width, height, destination):
    """Create original Nūr editorial artwork as a clearly labelled last resort."""
    import hashlib

    seed = int(hashlib.sha256(str(prompt).encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    image = Image.new("RGB", (width, height), "#F5F0E1")
    draw = ImageDraw.Draw(image)
    forest, green, ivory = "#064E3B", "#0B5D3B", "#F5F0E1"
    gold, bronze, charcoal = "#D4AF37", "#A68A64", "#1C1C1C"
    horizon = int(height * rng.uniform(0.55, 0.66))
    margin = int(width * 0.12)
    draw.rounded_rectangle((margin, int(height*.09), width-margin, horizon-int(height*.07)),
        radius=max(8,width//70), fill="#E8DCC1", outline=bronze, width=max(2,width//300))
    sun_r=max(12,min(width,height)//12)
    sun_x=width//2+rng.randint(-width//8,width//8)
    sun_y=int(height*.29)
    draw.ellipse((sun_x-sun_r,sun_y-sun_r,sun_x+sun_r,sun_y+sun_r),fill=gold)
    draw.ellipse((-width//3,horizon-int(height*.08),int(width*.72),horizon+int(height*.18)),fill=bronze)
    draw.ellipse((int(width*.3),horizon-int(height*.14),width+width//3,horizon+int(height*.16)),fill=green)
    draw.rectangle((0,horizon,width,height),fill=forest)
    desk_y=int(height*.78)
    draw.rectangle((0,desk_y,width,height),fill=charcoal)
    bw,bh=int(width*.43),int(height*.13)
    bx=(width-bw)//2; by=desk_y-int(height*.08)
    draw.rounded_rectangle((bx,by,bx+bw,by+bh),radius=max(5,width//100),fill=ivory,outline=gold,width=max(2,width//300))
    draw.line((width//2,by+8,width//2,by+bh-8),fill=bronze,width=max(1,width//500))
    for n in range(3):
        yy=by+int(bh*(.25+n*.22))
        draw.line((bx+int(bw*.1),yy,width//2-int(width*.03),yy),fill=bronze,width=max(1,width//450))
        draw.line((width//2+int(width*.03),yy,bx+int(bw*.9),yy),fill=bronze,width=max(1,width//450))
    plant_x=int(width*.82)
    draw.line((plant_x,desk_y,plant_x,desk_y-int(height*.15)),fill=ivory,width=max(2,width//220))
    for dx,dy in [(-1,-1),(1,-1),(-1,-2),(1,-2)]:
        ex=plant_x+dx*int(width*.05); ey=desk_y+dy*int(height*.045)
        draw.ellipse((min(plant_x,ex)-width//35,min(desk_y-int(height*.15),ey)-height//60,
                      max(plant_x,ex)+width//35,max(desk_y-int(height*.15),ey)+height//60),fill=green)
    image.save(destination,format="JPEG",quality=93,optimize=True)
    ASSET_ATTRIBUTIONS.append({
        "provider":"Nūr Social AI local illustration",
        "asset_id":hashlib.sha256(str(prompt).encode("utf-8")).hexdigest()[:16],
        "creator":"Generated locally by Nūr Social AI",
        "source_page":None,
        "license":"Original generated artwork",
        "license_url":None,
        "media_type":"illustration_not_photograph",
    })
    return Path(destination)


def generate_photo(prompt,width,height,destination,scene=None,allow_stock=True,allow_cloudflare=True,reference_images=None,character_story=False):
    """Generate imagery; strict Studio jobs never downgrade to local or stock art."""
    destination = Path(destination)
    scene = scene if isinstance(scene, dict) else {}
    strict_ai = os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes")
    generation_prompt = compose_generation_prompt(
        prompt,
        camera_direction=scene.get("camera_direction", ""),
        movement=scene.get("movement", ""),
        beat=scene.get("beat", ""),
        sequence_direction=scene.get("sequence_direction", ""),
        character_direction=scene.get("character_direction", CHARACTER_DESCRIPTION if character_story else ""),
        composition=scene.get("composition", "full_frame"),
        depth_treatment=scene.get("depth_treatment", "natural_cinematic"),
    )
    stock_query = build_stock_search_query(
        prompt, narration=scene.get("voiceover", "")
    )
    cloudflare_enabled = os.getenv("ENABLE_CLOUDFLARE_IMAGE_GENERATION", "").strip().lower() in ("1", "true", "yes")
    if strict_ai and (not allow_cloudflare or not cloudflare_enabled or (character_story and not reference_images)):
        raise RuntimeError("Strict AI media mode requires an enabled Cloudflare image provider and character reference.")
    if (allow_cloudflare and cloudflare_enabled
            and (not character_story or reference_images)):
        try:
            print("Generating an original character scene with reference conditioning (Cloudflare Workers AI)...")
            cloudflare_ops = {
                "cloudflare_klein": lambda: generate_cloudflare_image(
                    generation_prompt, destination, width=max(512, width), height=max(512, height),
                    reference_images=reference_images or [],
                ),
                "cloudflare_schnell": lambda: __import__("cloudflare_visuals").generate_image(
                    generation_prompt, destination, max(512, width), max(512, height), steps=4,
                ),
            }
            # Schnell cannot condition on character references; never break
            # original-character continuity via a cross-model image fallback.
            image_chain = ("cloudflare_klein",) if (character_story and reference_images) else None
            path, traces = run_with_fallback(
                "image", cloudflare_ops, chain=image_chain, live=True,
            )
            PROVIDER_TRACE.extend(traces)
            model = traces[-1]["model"]
            ASSET_ATTRIBUTIONS.append({
                "provider": "Cloudflare Workers AI",
                "model": model,
                "asset_id": path.name, "creator": "AI-generated", "source_page": None,
                "license": "FLUX.2 Klein 4B; review applicable model licence" if "klein" in str(model)
                else "FLUX.1 Schnell; review applicable model licence",
                "license_url": "https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/" if "klein" in str(model)
                else "https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/",
                "media_type": "ai_generated_image", "character_id": CHARACTER_ID if character_story else None,
                "reference_conditioned": bool(reference_images), "scene_index": scene.get("scene_index"),
                "review_required": True,
            })
            return enhance_photo(path)
        except (ProviderExhaustedError, ProviderCallError) as exc:
            print(f"Cloudflare image generation unavailable: {sanitize_diagnostic_text(exc, 180)}")
            if strict_ai:
                raise RuntimeError("Strict AI media mode stopped because Cloudflare image generation failed.") from None
            if character_story and reference_images:
                raise RuntimeError("Reference-conditioned scene generation failed; refusing mixed visual continuity.") from None
        except Exception as exc:
            print(f"Cloudflare image generation unavailable: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
            if strict_ai:
                raise RuntimeError("Strict AI media mode stopped because Cloudflare image generation failed.") from None
            if character_story and reference_images:
                raise RuntimeError("Reference-conditioned scene generation failed; refusing mixed visual continuity.") from None
    if strict_ai:
        raise RuntimeError("Strict AI media mode refuses local illustration, stock imagery and provider downgrade.")
    if (not character_story
            and os.getenv("NUR_FREE_ONLY", "true").strip().lower() in ("0", "false", "no")
            and os.getenv("ENABLE_GEMINI_IMAGE_GENERATION", "").strip().lower() in ("1", "true", "yes")):
        try:
            print("Generating an original scene image with Gemini (paid mode explicitly enabled)...")
            path = generate_gemini_image(generation_prompt, destination, width, height, registry=ASSET_ATTRIBUTIONS)
            return enhance_photo(path)
        except Exception as exc:
            print(f"Gemini image generation unavailable: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
    if allow_stock and os.getenv("PIXABAY_API_KEY", "").strip():
        try:
            print("Searching Pixabay for a licensed editorial photograph...")
            path = search_pixabay_photo(
                stock_query, destination, width, height,
                registry=ASSET_ATTRIBUTIONS,
                exclude_asset_ids={
                    str(item.get("asset_id")) for item in ASSET_ATTRIBUTIONS
                    if item.get("asset_id") is not None
                },
            )
            return enhance_photo(path)
        except Exception as exc:
            print(f"Pixabay photo search unavailable: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
    if allow_stock:
        try:
            path = _search_commons(stock_query,width,height,destination)
        except Exception as exc:
            print(f"Wikimedia Commons unavailable: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
            print("Using original Nūr editorial illustration fallback; this is not a photograph.")
            path = (_generate_local_illustration(prompt,width,height,destination) if not character_story else
                    render_character_scene(prompt,width,height,destination,scene_index=int(scene.get("scene_index",0))))
    else:
        print("Stock sources disabled for original character-story mode; using original recurring-character artwork.")
        path = render_character_scene(prompt,width,height,destination,scene_index=int(scene.get("scene_index",0)))
        ASSET_ATTRIBUTIONS.append({
            "provider":"Nūr Social AI local character illustrator",
            "asset_id":reference_fingerprint(path)[:16], "creator":"Generated locally by Nūr Social AI",
            "source_page":None, "license":"Original generated artwork", "license_url":None,
            "media_type":"original_character_illustration", "character_id":CHARACTER_ID,
            "scene_index":scene.get("scene_index"), "reference_conditioned":False,
        })
    return enhance_photo(path)


def generate_editorial_plan(brand, history):
    """Gemini primary, Groq backup, then a local editorial fallback."""
    selected_pillar = choose_pillar(random)
    pillar = selected_pillar["label"]
    category = random.choice(VIDEO_CATEGORIES)
    post_type = choose_post_type(random, supported=("short_video",))
    recent = ", ".join(history[-15:]) if history else "None"
    system_prompt = (
        "You are the editorial director for Nūr. Always spell the brand exactly as Nūr. "
        "Nūr supports self-control, protection, recovery and personal growth. "
        "Its philosophy is privacy-first, non-judgemental and user-controlled. "
        "Never shame people, induce guilt, use fear-based marketing, invent statistics, "
        "fabricate religious quotations, or claim unverified app features exist. "
        "Use British English. Be calm, intelligent, precise and human. "
        "Short video storytelling must use Hook → Open Loop → Development → Mid-video Re-hook → Payoff. The complete rendered film including its end card must be 20–30 seconds. Keep combined scene narration to approximately 18–27 seconds and divide the timing across four scenes; do not pad scenes with long pauses. "
        "The four scenes must respectively establish curiosity, develop the idea, renew interest, "
        "and resolve with a practical compassionate payoff. Every scene must follow the same "
        "recurring fictional adult male lead: do not invent a character name, introduce a woman "
        "or second protagonist, or switch pronouns/gender between scenes. Describe scene actions "
        "using 'the lead' or consistent he/him pronouns. Never use shame, guilt, fear, "
        "exaggerated claims or manipulative cliffhangers. Create audience recognition, a real tension, "
        "a compassionate reframe, and one achievable action. Return valid JSON only, without Markdown fences."
    )
    user_prompt = f"""
Create one original Nūr social-media content package.
Pillar: {pillar}
Category: {category}
Avoid these recent topics: {recent}
Return a JSON object with topic_slug, pillar_label, graphic, caption_image, video and caption_video.
graphic must contain theme, headline, subtext and photo_prompt.
video must contain a title and exactly four scenes.
Each scene must contain beat, voiceover, on_screen_text, image_prompt, camera_direction, movement, visual_asset_type, transition, sound_effect and ambient_sound. Give every scene a concrete, restrained foreground sound cue and a separate natural ambient bed; neither may be "none".
Use Hook/Open Loop in scene 1, Development in scene 2, Re-hook in scene 3, and Payoff in scene 4.
Add video.visual_style selected from cinematic_documentary, tactile_editorial_collage, or hybrid_documentary_collage.
Use original_character_story mode: all four scenes follow one recurring fictional lead. Do not use stock footage or stock-photo fallbacks. Build a coherent beginning, tension, turning point and practical resolution. Scene prompts must describe original scene action.
Make the four visual scenes noticeably different, realistic and cinematic. Avoid generic gradients, empty green backgrounds and abstract shapes.
{build_audience_connection_direction()}
"""

    campaign_brief = os.environ.get("NUR_STUDIO_BRIEF", "").strip()
    if campaign_brief:
        user_prompt += (
            "\nSTUDIO CAMPAIGN BRIEF (follow this direction while preserving Nūr's safety and brand rules):\n"
            + sanitize_diagnostic_text(campaign_brief, 1800)
            + "\nUse the brief to shape the story, audience insight, scene actions, cinematography, lighting, sound and practical payoff.\n"
        )

    def validate_plan(plan):
        if not isinstance(plan, dict):
            raise ValueError("Editorial response must be a JSON object.")
        # A reviewed Studio storyboard carries provenance that must not be
        # replaced by generated-plan defaults (notably the author provider,
        # which is required for an independent second-model critique).
        incoming_rulebook = (
            plan.get("rulebook") if isinstance(plan.get("rulebook"), dict) else {}
        )
        founder_directed = incoming_rulebook.get("pillar") == "founder_directed"
        # topic_slug is derived metadata, not creative content. Repair its omission
        # deterministically instead of rejecting an otherwise complete provider plan.
        if not isinstance(plan.get("topic_slug"), str) or not plan.get("topic_slug", "").strip():
            plan["topic_slug"] = derive_editorial_topic_slug(plan)
        plan = complete_missing_captions(plan)
        required = ("topic_slug", "pillar_label", "graphic", "caption_image", "video", "caption_video")
        for key in required:
            if key not in plan:
                raise ValueError(f"Missing editorial field: {key}")
        if not isinstance(plan["graphic"], dict) or not isinstance(plan["video"], dict):
            raise ValueError("Graphic and video must be JSON objects.")
        for key in ("theme", "headline", "subtext", "photo_prompt"):
            if not plan["graphic"].get(key):
                raise ValueError(f"Graphic is missing {key}.")
        plan["video"].setdefault("visual_style", "cinematic_documentary")
        if plan["video"]["visual_style"] not in ("cinematic_documentary", "tactile_editorial_collage", "hybrid_documentary_collage"):
            plan["video"]["visual_style"] = "cinematic_documentary"
        scenes = plan["video"].get("scenes", [])
        if not isinstance(scenes, list) or len(scenes) != 4:
            raise ValueError("Exactly four video scenes are required.")
        canonical_beats = ("HOOK / OPEN LOOP", "DEVELOPMENT", "RE-HOOK", "PAYOFF")
        for scene_index, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                raise ValueError("Each scene must be an object.")
            for key in ("voiceover", "on_screen_text", "image_prompt"):
                if not scene.get(key):
                    raise ValueError(f"Scene is missing {key}.")
            # Normalize beat labels by position so provider wording cannot break the arc.
            scene["beat"] = canonical_beats[scene_index]
            for field, value in scene_defaults_for_beat(scene).items():
                scene.setdefault(field, value)
        plan["video"] = apply_original_story_policy(plan["video"])
        plan = align_scene_captions(plan)
        visual_prompts = {
            " ".join(str(scene["image_prompt"]).lower().split())
            for scene in scenes
        }
        if len(visual_prompts) != 4:
            raise ValueError("Each video scene must have a distinct visual prompt.")
        for key in ("topic_slug", "pillar_label", "caption_image", "caption_video"):
            if not isinstance(plan[key], str) or not plan[key].strip():
                raise ValueError(f"{key} must be non-empty text.")
        if not founder_directed:
            plan["pillar_label"] = selected_pillar["label"]
        plan["caption_image"] = enforce_wordmark(plan["caption_image"])
        plan["caption_video"] = enforce_wordmark(plan["caption_video"])
        plan["graphic"]["headline"] = enforce_wordmark(plan["graphic"]["headline"])
        plan["graphic"]["subtext"] = enforce_wordmark(plan["graphic"]["subtext"])
        plan = repair_payoff_action(plan)
        validate_story_plan(plan)
        validate_content(plan)
        plan["rulebook"] = build_rulebook_metadata(selected_pillar, post_type)
        for key in ("author_provider", "pillar",
                    "human_review_required", "ai_media_disclosure_required_if_realistic"):
            if incoming_rulebook.get(key):
                plan["rulebook"][key] = incoming_rulebook[key]
        if founder_directed:
            plan["pillar_label"] = enforce_wordmark(plan["pillar_label"])
            plan["rulebook"]["pillar_label"] = plan["pillar_label"]
        return plan

    def fallback_plan():
        return {
            "topic_slug": f"small-steps-{random.randint(1000, 9999)}",
            "pillar_label": "SMALL, INTENTIONAL STEPS",
            "graphic": {
                "theme": "dark_forest",
                "headline": "You can begin again with one small choice",
                "subtext": "A difficult moment does not erase your progress. Pause, notice what you need, and choose one helpful next step.",
                "photo_prompt": "A quiet, warmly lit room at dawn, notebook and glass of water on a wooden desk, natural window light, realistic editorial photography.",
            },
            "caption_image": "Progress is not built by getting everything right.\n\nIt grows through small decisions, honest reflection, and the willingness to return to what matters after a difficult moment.\n\nChoose one helpful next step today.\n\n#SelfControl #PersonalGrowth #SmallSteps #Nūr",
            "video": {
                "title": "One Small Choice Can Help You Reset",
                "scenes": [
                    {"beat": "HOOK / OPEN LOOP", "voiceover": "A difficult moment does not mean you have to lose the whole day.", "on_screen_text": "The day isn't over.", "image_prompt": "A person pausing beside a window after a stressful moment, intimate natural light, realistic documentary footage.", "camera_direction": "Close medium shot, eye level.", "movement": "Slow push in.", "visual_asset_type": "stock_footage", "transition": "soft_cut", "sound_effect": "quiet room tone"},
                    {"beat": "DEVELOPMENT", "voiceover": "It is easy to turn one setback into a reason to stop trying.", "on_screen_text": "One moment can become a pattern.", "image_prompt": "A person closing a notebook, then calmly reopening it at a desk, grounded realistic setting.", "camera_direction": "Hands and desk detail.", "movement": "Gentle lateral drift.", "visual_asset_type": "stock_footage", "transition": "paper_reveal", "sound_effect": "soft paper movement"},
                    {"beat": "RE-HOOK", "voiceover": "But progress is not a perfect record. It is the practice of choosing again.", "on_screen_text": "What if you simply returned?", "image_prompt": "Close view of a hand writing one short line in a notebook, warm light, cinematic realism.", "camera_direction": "Macro detail shot.", "movement": "Subtle tilt down.", "visual_asset_type": "stock_footage", "transition": "soft_cut", "sound_effect": "pencil on paper"},
                    {"beat": "PAYOFF", "voiceover": "Pause, identify what you need, and choose one small action that supports the person you want to become.", "on_screen_text": "Choose one helpful next step.", "image_prompt": "A person walking calmly along a tree-lined path in soft morning light, hopeful but not staged.", "camera_direction": "Wide follow shot.", "movement": "Slow forward tracking.", "visual_asset_type": "stock_footage", "transition": "fade", "sound_effect": "soft outdoor ambience"},
                ],
            },
            "caption_video": "You do not need to solve everything at once. Pause, understand what you need, and take one constructive step.\n\n#SelfControl #Recovery #PersonalGrowth #Nūr",
        }

    studio_plan_path = os.environ.get("NUR_STUDIO_PLAN_PATH", "").strip()
    if studio_plan_path:
        try:
            studio_plan = json.loads(Path(studio_plan_path).read_text(encoding="utf-8"))
            # A Studio storyboard carries its own rulebook metadata. Never derive
            # pillar shares or post type from the random editorial planner, or an
            # identical resumed run would compute a different inputs digest.
            studio_rulebook = (
                studio_plan.get("rulebook") if isinstance(studio_plan.get("rulebook"), dict) else {}
            )
            studio_share = studio_rulebook.get("pillar_target_share_percent")
            selected_pillar = next(
                (dict(pillar) for pillar in PILLARS if pillar["share"] == studio_share),
                dict(PILLARS[0]),
            )
            studio_post_type = studio_rulebook.get("post_type")
            post_type = studio_post_type if studio_post_type in POST_TYPES else "short_video"
            validated = validate_plan(studio_plan)
            author_provider = (validated.get("rulebook") or {}).get("author_provider")
            if not author_provider and os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes"):
                raise RuntimeError("Studio storyboard must include its author provider so the second-model critique can be independent.")
            critique = run_second_model_critique(validated, author_provider=author_provider)
            validated["editorial_critique"] = critique
            print("Using the validated AI Creative Director storyboard supplied by Nūr Studio.")
            return validated
        except Exception as error:
            raise RuntimeError(
                f"Studio storyboard validation failed: {sanitize_diagnostic_text(error, 300)}"
            ) from None

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    providers = []
    if gemini_key:
        providers.append("gemini")
    if groq_key:
        providers.append("groq")

    critique_rejections: list[EditorialCritiqueRejected] = []

    def author_with(provider: str) -> dict:
        try:
            print(f"Generating editorial plan with {provider.title()}...")
            if provider == "gemini":
                preferred = os.environ.get("GEMINI_MODEL", "").strip() or None
                model = discover_gemini_model(gemini_key, preferred)
                print(f"Gemini selected available model: {model}")
                gemini_payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                    "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
                }
                response = post_gemini_with_retries(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": gemini_key, "Content-Type": "application/json"},
                    json=gemini_payload,
                    timeout=(45, 60),
                )
                if not response.ok: raise ProviderCallError(
                    classify_provider_error(response.status_code, provider_error(response)),
                    provider_error(response), status_code=response.status_code,
                )
                raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            else:
                preferred = os.environ.get("GROQ_MODEL", "").strip() or None
                model = discover_groq_model(groq_key, preferred)
                print(f"Groq selected available model: {model}")
                response = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.7,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=90,
                )
                if not response.ok: raise ProviderCallError(
                    classify_provider_error(response.status_code, provider_error(response)),
                    provider_error(response), status_code=response.status_code,
                )
                raw = response.json()["choices"][0]["message"]["content"]
            raw = str(raw or "").strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
            first, last = raw.find("{"), raw.rfind("}")
            if first < 0 or last <= first:
                raise ProviderCallError("validation", "Provider did not return a JSON object.")
            plan = validate_plan(json.loads(raw[first:last + 1]))
            plan["rulebook"]["author_provider"] = provider
            critique = run_second_model_critique(plan, author_provider=provider)
            plan["editorial_critique"] = critique
            print(f"Independent critique passed using {critique.get('provider', 'unavailable')}.")
            print(f"Editorial plan generated successfully with {provider.title()}.")
            return plan
        except EditorialCritiqueRejected as error:
            critique_rejections.append(error)
            raise ProviderCallError("policy", "editorial_critique_rejected") from None

    operations = {
        "gemini_text": lambda: author_with("gemini"),
        "groq_text": lambda: author_with("groq"),
    }
    chain = tuple(f"{provider}_text" for provider in providers)
    traces: list[dict[str, Any]] = []
    try:
        plan, traces = run_with_fallback(
            "text_author", operations, chain=chain, live=bool(providers),
        )
        PROVIDER_TRACE.extend(traces)
        return plan
    except ProviderExhaustedError as error:
        if critique_rejections:
            raise critique_rejections[0] from None
        PROVIDER_TRACE.extend(traces)
        print(f"Editorial AI providers exhausted: {sanitize_diagnostic_text(error, 300)}")

    if os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes"):
        raise RuntimeError("Strict AI media mode: all configured editorial AI providers failed; no local fallback is permitted.")
    if providers:
        print("All AI providers failed. Using the built-in editorial fallback.")
    else:
        print("No Gemini or Groq key supplied. Using the built-in editorial fallback.")
    return validate_plan(fallback_plan())


def build_editorial_graphic(plan, destination, photo_path):
    """Render a photo-led Nūr 4:5 editorial poster."""
    return render_editorial_poster(plan, destination, photo_path)


# Bump when generation prompts, image conditioning or assembly logic change so
# checkpoints from an older prompt version are never reused.
PROMPT_VERSION = 2
VOLATILE_PLAN_KEYS = frozenset({"editorial_critique", "editorial_quality", "provider_trace"})
VOICEOVER_ATTEMPTS = 4
VOICEOVER_BASE_DELAY = 2.0
VOICEOVER_TRACE: list[dict[str, Any]] = []


def compute_inputs_digest(plan: dict[str, Any], generation_config: dict[str, Any]) -> str:
    """Stable checkpoint digest over editorial inputs, config and prompt version.

    Live critique telemetry (latency, exact discovered model, retry counts) is
    not a media generation input and must not invalidate checkpoints on an
    identical resumed run.
    """
    stable_plan = {
        key: value for key, value in plan.items() if key not in VOLATILE_PLAN_KEYS
    }
    payload = {
        "plan": stable_plan,
        "generation_config": generation_config,
        "prompt_version": PROMPT_VERSION,
    }
    return __import__("hashlib").sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()[:32]


def image_usage_summary(reused_artifacts: list[str], asset_attributions: list[dict[str, Any]],
                        cap: int) -> dict[str, int]:
    """Count only actual generated Cloudflare images, excluding derived thumbnails."""
    cloudflare_reused = sum(
        1 for item in reused_artifacts
        if item == "character_reference_raw" or item.startswith("scene_")
    )
    cloudflare_generated = sum(
        1 for item in asset_attributions
        if item.get("provider") == "Cloudflare Workers AI"
        and item.get("media_type") == "ai_generated_image"
    )
    return {
        "images_generated": max(0, cloudflare_generated - cloudflare_reused),
        "images_reused": cloudflare_reused,
        "per_run_cap": cap,
    }


async def make_voiceover(text, destination, *, attempts=VOICEOVER_ATTEMPTS,
                         base_delay=VOICEOVER_BASE_DELAY, sleep=asyncio.sleep):
    """Synthesise narration on free Edge TTS with bounded retry on 429/outages."""
    last_category = "unknown"
    last_message = "no response"
    started = time.monotonic()
    for attempt in range(max(1, int(attempts))):
        try:
            speech = edge_tts.Communicate(
                text,
                voice="en-GB-RyanNeural",
                rate="-5%",
            )
            await speech.save(str(destination))
            VOICEOVER_TRACE.append({
                **new_trace("edge_tts", live=True),
                "capability": "voice", "status": "success", "retry_count": attempt,
                "quota_state": "ok", "latency_ms": round((time.monotonic() - started) * 1000, 1),
                "sanitised_error": None,
            })
            return
        except Exception as error:
            status_code = int(getattr(error, "status", 0) or 0)
            last_message = sanitize_diagnostic_text(f"{type(error).__name__}: {error}", 300)
            last_category = classify_provider_error(status_code, last_message)
            if last_category not in ("outage", "rate_limited") or attempt + 1 >= attempts:
                break
            await sleep(base_delay * (2 ** attempt))
    VOICEOVER_TRACE.append({
        **new_trace("edge_tts", live=True),
        "capability": "voice", "status": "failure", "retry_count": max(0, attempts - 1),
        "quota_state": last_category, "latency_ms": round((time.monotonic() - started) * 1000, 1),
        "sanitised_error": last_message,
    })
    raise RuntimeError(
        f"Edge TTS narration unavailable after {attempts} attempts "
        f"({last_category}): {last_message}"
    ) from None


def scene_caption_layout(scene_index):
    """Return a repeatable but varied caption-panel layout for each scene."""
    layouts = (
        {"left": 58, "right": WIDTH - 58, "align": "center"},
        {"left": 58, "right": 790, "align": "left"},
        {"left": 290, "right": WIDTH - 58, "align": "left"},
        {"left": 104, "right": WIDTH - 104, "align": "center"},
    )
    return layouts[int(scene_index) % len(layouts)]


def build_scene_frame(photo_path, scene, destination, scene_index=0, visual_style="cinematic_documentary"):
    """Render a consistent, high-contrast editorial lower-third over graded photography."""
    return render_scene_frame(photo_path, scene, destination, scene_index, visual_style)


def probe_duration(path):
    output = run_command([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ])

    return float(output)


def motion_accent_filter(scene_index=0, visual_style="cinematic_documentary", duration=4.0):
    """Create a restrained emerald accent that travels horizontally during the scene."""
    y = 1435 if visual_style in ("tactile_editorial_collage", "hybrid_documentary_collage") else 151
    try:
        seconds = float(duration)
    except (TypeError, ValueError):
        seconds = 4.0
    if not math.isfinite(seconds):
        seconds = 4.0
    seconds = min(12.0, max(0.25, seconds))
    travel_seconds = min(4.0, seconds)
    travel = 180.0
    start_x = 80 if int(scene_index) % 2 == 0 else 800
    direction = 1 if int(scene_index) % 2 == 0 else -1
    if direction > 0:
        x = f"{start_x}+{travel:g}*min(t/{travel_seconds:.3f},1)"
    else:
        x = f"{start_x}-{travel:g}*min(t/{travel_seconds:.3f},1)"
    return f"drawbox=x='{x}':y={y}:w=120:h=5:color=0B5D3B@1:t=fill"


def make_video_segment_from_clip(
    clip_path, overlay_path, audio_path, output_path, duration,
    scene_index=0, visual_style="cinematic_documentary",
):
    """Render a real portrait stock clip under a transparent Nūr scene overlay."""
    run_command([
        "ffmpeg", "-y", "-stream_loop", "-1",
        "-i", str(clip_path), "-i", str(overlay_path), "-i", str(audio_path),
        "-filter_complex",
        "[0:v]split=2[foreground_source][background_source];"
        "[background_source]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=24:10,eq=brightness=-0.18:saturation=0.78[background];"
        "[foreground_source]scale=1080:1920:force_original_aspect_ratio=decrease[foreground];"
        "[background][foreground]overlay=(W-w)/2:(H-h)/2[composed];"
        "[composed][1:v]overlay=0:0:format=auto,"
        + motion_accent_filter(scene_index, visual_style, duration)
        + ",format=yuv420p[motion]",
        "-map", "[motion]", "-map", "2:a",
        "-af", f"apad,{voice_audio_filter(duration)}", "-t", str(duration), "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "19",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(output_path),
    ])


def make_video_segment(
    frame_path,
    audio_path,
    output_path,
    duration,
    zoom=True,
    scene_index=0,
    movement="slow push in",
):
    if zoom:
        total_frames = max(1, int(float(duration) * FPS))
        movement_key = " ".join(str(movement or "").lower().split())
        motion_presets = {
            "slow push in": (0.50, 0.50, 0.50, 0.50),
            "gentle lateral drift": (0.18, 0.68, 0.50, 0.50),
            "subtle tilt down": (0.50, 0.50, 0.30, 0.62),
            "slow pull back": (0.50, 0.50, 0.62, 0.38),
            "slow forward tracking": (0.50, 0.50, 0.50, 0.50),
            "gentle pan left": (0.82, 0.32, 0.50, 0.50),
            "gentle pan right": (0.18, 0.68, 0.50, 0.50),
        }
        x_start, x_end, y_start, y_end = motion_presets.get(
            movement_key,
            motion_presets["gentle lateral drift"] if int(scene_index) % 2 == 0
            else motion_presets["gentle pan left"],
        )
        x_motion = (
            f"(iw-iw/zoom)*({x_start}+"
            f"({x_end}-{x_start})*on/{total_frames})"
        )
        y_motion = (
            f"(ih-ih/zoom)*({y_start}+"
            f"({y_end}-{y_start})*on/{total_frames})"
        )
        video_filter = (
            "zoompan=z='min(1+0.00065*on,1.045)':"
            f"x='{x_motion}':y='{y_motion}':"
            "d=1:s=1080x1920:fps=24,"
            "format=yuv420p"
        )
        video_filter += "," + motion_accent_filter(scene_index, duration=duration)
    else:
        video_filter = "scale=1080:1920," + motion_accent_filter(scene_index) + ",format=yuv420p"

    run_command([
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", str(frame_path),
        "-i", str(audio_path),
        "-vf", video_filter,
        "-af", f"apad,{voice_audio_filter(duration)}",
        "-t", str(duration),
        "-r", str(FPS),
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "19",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(output_path),
    ])


def make_ambient_sound(duration, destination):
    sample_rate = 44100
    frequencies = [87.31, 130.81, 164.81, 196.00]
    weights = [0.32, 0.27, 0.23, 0.18]

    total_samples = int(duration * sample_rate)
    fade = int(1.8 * sample_rate)

    with wave.open(str(destination), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)

        block = bytearray()

        for index in range(total_samples):
            t = index / sample_rate

            value = sum(
                weight * math.sin(
                    2 * math.pi * frequency * t
                )
                for frequency, weight in zip(
                    frequencies,
                    weights,
                )
            )

            envelope = 1.0

            if index < fade:
                envelope = index / fade
            elif index > total_samples - fade:
                envelope = max(
                    0.0,
                    (total_samples - index) / fade,
                )

            sample = int(value * envelope * 3500)
            sample = max(-32767, min(32767, sample))

            block.extend(struct.pack("<h", sample))

            if len(block) >= 65536:
                wav.writeframes(block)
                block.clear()

        if block:
            wav.writeframes(block)


def create_end_card(destination):
    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        DEEP_FOREST,
    )

    draw = ImageDraw.Draw(image)

    draw.rectangle(
        (64, 64, WIDTH - 64, HEIGHT - 64),
        outline=MUTED_GOLD,
        width=3,
    )

    logo_font = font(112, serif=True, bold=True)
    tagline_font = font(38, serif=True)

    logo_bounds = draw.textbbox(
        (0, 0),
        WORDMARK,
        font=logo_font,
    )

    logo_x = (
        WIDTH - (logo_bounds[2] - logo_bounds[0])
    ) // 2

    draw.text(
        (logo_x, 790),
        WORDMARK,
        fill=WARM_IVORY,
        font=logo_font,
    )

    draw.line(
        (
            WIDTH // 2 - 100,
            940,
            WIDTH // 2 + 100,
            940,
        ),
        fill=MUTED_GOLD,
        width=3,
    )

    tagline_bounds = draw.textbbox(
        (0, 0),
        TAGLINE,
        font=tagline_font,
    )

    tagline_x = (
        WIDTH - (tagline_bounds[2] - tagline_bounds[0])
    ) // 2

    draw.text(
        (tagline_x, 985),
        TAGLINE,
        fill=WARM_IVORY,
        font=tagline_font,
    )

    image.save(destination, format="JPEG", quality=95)

    return destination


def run_qa(image_path, video_path, plan):
    from output_validation import validate_media_outputs

    failures = []
    output_validation = validate_media_outputs(image_path, video_path)

    all_text = json.dumps(plan, ensure_ascii=False)

    if "NŪR" in all_text or "N□R" in all_text:
        failures.append("Incorrect brand spelling found.")

    scenes = plan.get("video", {}).get("scenes", [])
    visual_prompts = {
        " ".join(str(scene.get("image_prompt", "")).lower().split())
        for scene in scenes
    }
    if len(scenes) != 4 or len(visual_prompts) != 4:
        failures.append("Video scenes must contain four distinct visual prompts.")
    video = plan.get("video", {})
    if video.get("story_mode") == "original_character_story":
        if video.get("visual_source_policy") != "original_only":
            failures.append("Story video must use original-character-only visual sourcing.")
        if any(scene.get("visual_asset_type") != "original_character_scene" for scene in scenes):
            failures.append("Story scene contains a non-original visual source policy.")
        if any(item.get("media_type") in ("stock_video", "stock_photograph") for item in ASSET_ATTRIBUTIONS):
            failures.append("Stock media was recorded in an original-character story run.")

    harmful_terms = [
        "pathetic", "loser", "worthless", "lazy",
        "punish yourself", "you should be ashamed",
    ]
    lowered = all_text.lower()
    for term in harmful_terms:
        if term in lowered:
            failures.append(f"Potentially shaming language found: {term}")

    scene_assets = plan.get("_generated_scene_paths", [])
    visual_report = inspect_generated_scenes(scene_assets) if scene_assets else {
        "status": "not_run", "reason": "Generated scene paths were not supplied to QA.",
        "manual_review_required": True,
    }
    if visual_report.get("status") == "failed":
        failures.append("Generated scene image technical checks failed: " + ", ".join(visual_report.get("failures", [])))
    if failures:
        raise RuntimeError("Quality checks failed:\n- " + "\n- ".join(failures))

    return {
        "status": "passed",
        "checks": [
            *output_validation["checks"],
            "Generated text brand spelling",
            "Four distinct scene visual prompts",
            "Basic non-shaming language check",
            "Generated scene image integrity and framing checks",
        ],
        "media_metadata": output_validation["metadata"],
        "visual_quality": visual_report,
        "ai_media_disclosure": {"required_if_realistic": True, "status": "pending_human_confirmation"},
        "manual_review_required": True,
        "manual_review_note": (
            "Automated checks cannot reliably detect watermarks, poor composition "
            "or visual defects. Review both assets before publishing."
        ),
    }


def persistent_workspace():
    """Use NUR_WORKDIR when resuming; otherwise use an ephemeral temp directory.

    Returns (workspace_path, cleanup_handle) where cleanup_handle is None for a
    persistent directory and a TemporaryDirectory for ephemeral runs.
    """
    configured = os.getenv("NUR_WORKDIR", "").strip()
    if configured:
        folder = Path(configured)
        folder.mkdir(parents=True, exist_ok=True)
        return folder, None
    handle = tempfile.TemporaryDirectory(prefix="nur_media_")
    return Path(handle.name), handle


def _record_reused_cloudflare_asset(path: Path, *, reference_conditioned: bool,
                                    scene_index: int | None = None) -> None:
    """Preserve provenance and honest telemetry for checkpoint-reused AI imagery."""
    ASSET_ATTRIBUTIONS.append({
        "provider": "Cloudflare Workers AI",
        "model": "@cf/black-forest-labs/flux-2-klein-4b",
        "asset_id": path.name, "creator": "AI-generated", "source_page": None,
        "license": "FLUX.2 Klein 4B; review applicable model licence",
        "license_url": "https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/",
        "media_type": "ai_generated_image", "character_id": CHARACTER_ID,
        "reference_conditioned": reference_conditioned, "scene_index": scene_index,
        "reused_from_checkpoint": True, "review_required": True,
    })
    trace = new_trace("cloudflare_klein", skipped_reason="checkpoint_reused")
    trace.update({"status": "reused", "quota_state": "ok"})
    PROVIDER_TRACE.append(trace)


async def run_pipeline():
    PROVIDER_TRACE.clear()
    VOICEOVER_TRACE.clear()
    ASSET_ATTRIBUTIONS.clear()
    _USED_ASSET_IDS.clear()
    run_id = os.getenv("NUR_STUDIO_REQUEST_ID", "").strip() or f"run_{int(time.time())}"
    run_manifest = new_run_manifest(run_id)
    manifest_path = OUTPUT / "production_run.json"
    save_run_manifest(manifest_path, run_manifest)
    update_stage(run_manifest, "tool_preflight", "started")
    save_run_manifest(manifest_path, run_manifest)
    require_tools()
    update_stage(run_manifest, "tool_preflight", "completed")
    save_run_manifest(manifest_path, run_manifest)

    brand = load_json(
        ROOT / "brand_config.json",
        {"pillars": ["Digital Self-Control"]},
    )

    history = load_json(ROOT / "history.json", [])

    if not isinstance(history, list):
        history = []

    update_stage(run_manifest, "editorial_plan", "started")
    save_run_manifest(manifest_path, run_manifest)
    print("1. Creating editorial plan...")

    try:
        plan = generate_editorial_plan(brand, history)
    except Exception:
        # Preserve pre-failure provider evidence even before the asset workspace opens.
        run_manifest["provider_trace"] = list(PROVIDER_TRACE)
        run_manifest["secrets_exposed"] = False
        save_run_manifest(manifest_path, run_manifest)
        raise
    save_json(OUTPUT / "studio_storyboard.json", plan)
    editorial_quality = evaluate_editorial_plan(plan)
    if editorial_quality["score"] < 80:
        raise RuntimeError("Editorial quality gate failed: minimum 80/100 required before image generation.")
    critique = plan.get("editorial_critique", {})
    if critique.get("status") == "unavailable" and os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes"):
        raise RuntimeError("Strict AI media mode requires a successful independent editorial critique.")
    update_stage(run_manifest, "editorial_plan", "completed", "Editorial plan created and scored")
    save_run_manifest(manifest_path, run_manifest)
    quality_score = editorial_quality["score"]
    quality_max = editorial_quality["max_score"]
    quality_passed = editorial_quality["checks_passed"]
    quality_total = editorial_quality["checks_total"]
    print(f"Editorial quality: {quality_score}/{quality_max} ({quality_passed}/{quality_total} checks)")
    if editorial_quality["warnings"]:
        print("Editorial warnings:")
        for warning in editorial_quality["warnings"]:
            print(f"- {warning}")
    ASSET_ATTRIBUTIONS.clear()
    _USED_ASSET_IDS.clear()
    run_manifest["story_mode"] = {
        "mode": "original_character_story",
        "visual_source_policy": "original_only",
        "character_id": CHARACTER_ID,
        "character_description": CHARACTER_DESCRIPTION,
        "reference_status": "pending",
        "stock_assets_permitted": False,
    }
    save_run_manifest(manifest_path, run_manifest)

    temp, cleanup_handle = persistent_workspace()
    try:
        checkpoint = temp / "checkpoint.json"
        generation_config = {
            key: os.getenv(key, "")
            for key in (
                "GEMINI_MODEL", "GROQ_MODEL", "CLOUDFLARE_FREE_PLAN_CONFIRMED",
                "ENABLE_CLOUDFLARE_IMAGE_GENERATION", "CLOUDFLARE_MAX_IMAGES_PER_RUN",
                "NUR_STRICT_AI_MEDIA", "NUR_FREE_ONLY", "NUR_STUDIO_AUTHOR_PROVIDER",
                "NUR_STUDIO_PLAN_PATH",
            )
        }
        inputs_digest = compute_inputs_digest(plan, generation_config)
        run_manifest["inputs"] = {
            "run_id": run_id,
            "author_provider": plan.get("author_provider") or os.getenv("NUR_STUDIO_AUTHOR_PROVIDER", "").strip() or None,
            "strict_ai_media": os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes"),
            "free_only": os.getenv("NUR_FREE_ONLY", "true").strip().lower() in ("1", "true", "yes"),
            "inputs_digest": inputs_digest,
            "resumable_workspace": cleanup_handle is None,
        }
        run_manifest["provider_trace"] = []
        run_manifest["review_state"] = "pending_human_review"
        run_manifest["asset_manifest"] = ASSET_ATTRIBUTIONS
        reused_artifacts: list[str] = []

        update_stage(run_manifest, "image_generation", "started")
        save_run_manifest(manifest_path, run_manifest)
        print("2. Preparing recurring character reference...")
        character_reference = None
        strict_ai = os.getenv("NUR_STRICT_AI_MEDIA", "").strip().lower() in ("1", "true", "yes")
        cloudflare_enabled = os.getenv("ENABLE_CLOUDFLARE_IMAGE_GENERATION", "").strip().lower() in ("1", "true", "yes")
        if strict_ai and not cloudflare_enabled:
            raise RuntimeError("Strict AI media mode requires ENABLE_CLOUDFLARE_IMAGE_GENERATION=true.")
        if cloudflare_enabled:
            try:
                raw_reference = temp / "character_reference_raw.png"
                if checkpoint_valid(checkpoint, "character_reference_raw", raw_reference, inputs_digest=inputs_digest):
                    reused_artifacts.append("character_reference_raw")
                    _record_reused_cloudflare_asset(raw_reference, reference_conditioned=False)
                else:
                    reference_ops = {
                        "cloudflare_klein": lambda: generate_cloudflare_image(
                            "Create one clean, front-facing character identity reference portrait. "
                            + CHARACTER_DESCRIPTION
                            + " Neutral warm studio background, head and upper torso visible, natural expression, no text, no collage.",
                            raw_reference, width=512, height=512,
                        ),
                    }
                    try:
                        _, reference_traces = run_with_fallback(
                            "image", reference_ops, chain=("cloudflare_klein",), live=True,
                        )
                    except (ProviderExhaustedError, ProviderCallError) as exc:
                        PROVIDER_TRACE.extend(getattr(exc, "traces", []))
                        raise
                    PROVIDER_TRACE.extend(reference_traces)
                    checkpoint_record(checkpoint, "character_reference_raw", raw_reference, inputs_digest=inputs_digest)
                character_reference = make_reference_thumbnail(raw_reference, temp / "character_reference.jpg")
                run_manifest["story_mode"]["reference_status"] = "cloudflare_klein_reference_ready"
                run_manifest["story_mode"]["reference_sha256"] = reference_fingerprint(character_reference)
                ASSET_ATTRIBUTIONS.append({
                    "provider":"Cloudflare Workers AI", "model":"@cf/black-forest-labs/flux-2-klein-4b",
                    "asset_id":reference_fingerprint(character_reference)[:16], "creator":"AI-generated character reference",
                    "source_page":None, "license":"FLUX.2 Klein 4B; review applicable model licence",
                    "license_url":"https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/",
                    "media_type":"character_reference", "character_id":CHARACTER_ID,
                    "reference_dimensions":"under_512x512", "review_required":True,
                })
            except Exception as exc:
                PROVIDER_TRACE.extend(getattr(exc, "traces", []))
                if strict_ai:
                    raise RuntimeError("Strict AI media mode could not create the character reference; stopping without fallback.") from None
                print(f"Character reference generation unavailable; using original illustrated fallback: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")
                character_reference = None
        else:
            run_manifest["story_mode"]["reference_status"] = "local_consistent_illustration_fallback"
        save_run_manifest(manifest_path, run_manifest)
        print("3. Preparing the original character-led poster from the first AI scene...")

        graphic_photo = None
        if not strict_ai:
            graphic_photo = generate_photo(
                plan["graphic"]["photo_prompt"],
                872,
                440,
                temp / "graphic_photo.jpg",
                allow_stock=False,
                allow_cloudflare=False,
                character_story=True,
            )

        update_stage(run_manifest, "image_generation", "completed")
        save_run_manifest(manifest_path, run_manifest)
        update_stage(run_manifest, "scene_rendering", "started")
        save_run_manifest(manifest_path, run_manifest)
        print("4. Preparing a consistent four-scene character sequence...")

        scene_asset_start = len(ASSET_ATTRIBUTIONS)

        def _conditioned_scene(scene, index, destination, reference):
            if checkpoint_valid(checkpoint, f"scene_{index}", destination, inputs_digest=inputs_digest):
                reused_artifacts.append(f"scene_{index}")
                _record_reused_cloudflare_asset(
                    destination, reference_conditioned=True, scene_index=index,
                )
                return destination
            scene_context = dict(scene)
            scene_context["sequence_direction"] = scene_sequence_direction(index, len(plan["video"]["scenes"]))
            scene_context["scene_index"] = index
            result = generate_photo(
                scene["image_prompt"], WIDTH, HEIGHT, destination,
                scene=scene_context, allow_stock=False, allow_cloudflare=True,
                reference_images=[reference], character_story=True,
            )
            checkpoint_record(checkpoint, f"scene_{index}", result, inputs_digest=inputs_digest)
            return result

        scene_set = generate_consistent_scene_set(
            plan["video"]["scenes"], temp / "story_scenes", WIDTH, HEIGHT,
            reference_image=character_reference,
            conditioned_generator=_conditioned_scene if character_reference else None,
            allow_fallback=not strict_ai,
        )
        if scene_set["source"] == "local_illustration":
            # Discard partial AI-scene provenance if even one conditioned scene failed.
            del ASSET_ATTRIBUTIONS[scene_asset_start:]
            for index, scene in enumerate(plan["video"]["scenes"]):
                ASSET_ATTRIBUTIONS.append({
                    "provider":"Nūr Social AI local character illustrator",
                    "asset_id":reference_fingerprint(scene_set["images"][index])[:16],
                    "creator":"Generated locally by Nūr Social AI",
                    "source_page":None, "license":"Original generated artwork", "license_url":None,
                    "media_type":"original_character_illustration", "character_id":CHARACTER_ID,
                    "scene_index":index, "reference_conditioned":False,
                })
            if character_reference:
                run_manifest["story_mode"]["reference_status"] = "generated_but_scene_conditioning_failed"
            else:
                run_manifest["story_mode"]["reference_status"] = "local_consistent_illustration_fallback"
        plan["_generated_scene_paths"] = [str(path) for path in scene_set["images"]]
        run_manifest["story_mode"]["scene_visual_source"] = scene_set["source"]
        run_manifest["story_mode"]["scene_fallback_reason"] = scene_set["fallback_reason"]
        save_run_manifest(manifest_path, run_manifest)

        if strict_ai:
            # Reuse the first generated scene for the poster: no sixth image request.
            graphic_photo = scene_set["images"][0]
        update_stage(run_manifest, "graphic_render", "started")
        save_run_manifest(manifest_path, run_manifest)
        print("5. Building editorial graphic...")
        image_path = OUTPUT / "nur_post.png"
        build_editorial_graphic(plan, image_path, graphic_photo)
        update_stage(run_manifest, "graphic_render", "completed")
        save_run_manifest(manifest_path, run_manifest)

        # Generate all narration once, then plan the 20-30s rulebook timeline from
        # measured speech before rendering any segment. Speech is never clipped;
        # infeasible scripts fail closed with a rewrite request.
        scene_audio_paths = [
            temp / f"voice_{index}.mp3"
            for index in range(len(plan["video"]["scenes"]))
        ]
        end_audio = temp / "end_voice.mp3"
        for index, scene in enumerate(plan["video"]["scenes"]):
            if checkpoint_valid(checkpoint, f"voice_{index}", scene_audio_paths[index], inputs_digest=inputs_digest):
                reused_artifacts.append(f"voice_{index}")
            else:
                await make_voiceover(scene["voiceover"], scene_audio_paths[index])
                checkpoint_record(checkpoint, f"voice_{index}", scene_audio_paths[index], inputs_digest=inputs_digest)
        if checkpoint_valid(checkpoint, "voice_end", end_audio, inputs_digest=inputs_digest):
            reused_artifacts.append("voice_end")
        else:
            await make_voiceover(
                "Nūr. Build the person you want to become.",
                end_audio,
            )
            checkpoint_record(checkpoint, "voice_end", end_audio, inputs_digest=inputs_digest)
        scene_spoken = [probe_duration(path) for path in scene_audio_paths]
        end_spoken = probe_duration(end_audio)
        tempo_decision = plan_voice_tempo(scene_spoken, end_spoken)
        if not tempo_decision["feasible"]:
            raise RuntimeError("Rulebook duration policy: " + tempo_decision["reason"])
        if tempo_decision["adjusted"]:
            print(
                f"Adjusting narration tempo to {tempo_decision['tempo']:.3f}x "
                "to meet the 20-30 second rulebook range without clipping speech."
            )
            for path in scene_audio_paths + [end_audio]:
                adjusted = apply_voice_tempo(
                    path,
                    path.with_name(path.stem + "_tempo.mp3"),
                    tempo_decision["tempo"],
                )
                adjusted.replace(path)
            scene_spoken = [probe_duration(path) for path in scene_audio_paths]
            end_spoken = probe_duration(end_audio)
        run_manifest["duration_policy"] = {
            "tempo": tempo_decision["tempo"],
            "projected_duration": tempo_decision["projected_duration"],
            "planned_duration": tempo_decision.get("planned_duration"),
            "max_tempo": tempo_decision["max_tempo"],
            "speech_clipped": False,
        }
        save_run_manifest(manifest_path, run_manifest)

        segments = []
        for index, scene in enumerate(
            plan["video"]["scenes"]
        ):
            print(f"Scene {index + 1}/4")

            clip = None
            if (plan["video"].get("visual_source_policy") != "original_only"
                    and scene.get("visual_asset_type") == "licensed_stock_video"
                    and os.getenv("PIXABAY_API_KEY", "").strip()):
                try:
                    print("Searching for explicitly approved licensed footage...")
                    clip = search_pixabay_video(
                        build_stock_search_query(
                            scene["image_prompt"], narration=scene.get("voiceover", "")
                        ),
                        temp / f"scene_{index}.mp4",
                        registry=ASSET_ATTRIBUTIONS,
                        exclude_asset_ids={
                            str(item.get("asset_id")) for item in ASSET_ATTRIBUTIONS
                            if item.get("asset_id") is not None
                        },
                    )
                except Exception as exc:
                    print(f"Stock video unavailable for scene {index + 1}: {type(exc).__name__}: {sanitize_diagnostic_text(exc, 180)}")

            photo = None
            frame = None
            overlay = None
            if clip is None:
                photo = scene_set["images"][index]
                frame = build_scene_frame(
                    photo,
                    scene,
                    temp / f"frame_{index}.jpg",
                    scene_index=index,
                    visual_style=plan["video"].get("visual_style", "cinematic_documentary"),
                )
            else:
                overlay = render_scene_overlay(
                    scene,
                    temp / f"overlay_{index}.png",
                    scene_index=index,
                    visual_style=plan["video"].get("visual_style", "cinematic_documentary"),
                )

            audio = scene_audio_paths[index]
            voice_duration = scene_spoken[index]
            duration = voice_duration + 0.6
            segment = temp / f"segment_{index}.mp4"
            agnes_clip = None

            # Animate only Nūr-generated stills. Existing stock video remains the
            # first choice, and the local FFmpeg still-image path remains fallback.
            if clip is None and photo is not None:
                agnes_clip = generate_agnes_scene_clip(
                    photo,
                    scene["image_prompt"],
                    temp / f"agnes_scene_{index}.mp4",
                    duration,
                    logger=lambda message: print(f"Scene {index + 1}: {message}"),
                )

            if clip is not None or agnes_clip is not None:
                if overlay is None:
                    overlay = render_scene_overlay(
                        scene,
                        temp / f"overlay_{index}.png",
                        scene_index=index,
                        visual_style=plan["video"].get("visual_style", "cinematic_documentary"),
                    )
                source_clip = clip if clip is not None else agnes_clip
                make_video_segment_from_clip(
                    source_clip, overlay, audio, segment, duration,
                    scene_index=index,
                    visual_style=plan["video"].get("visual_style", "cinematic_documentary"),
                )
            else:
                make_video_segment(
                    frame, audio, segment, duration,
                    zoom=True, scene_index=index,
                    movement=scene.get("movement", "slow push in"),
                )

            segments.append(segment)

        update_stage(run_manifest, "scene_rendering", "completed", f"{len(segments)} scenes rendered")
        save_run_manifest(manifest_path, run_manifest)
        print("5. Creating closing card...")

        end_card = create_end_card(
            temp / "end_card.jpg"
        )

        end_duration = end_spoken + 1.2

        end_segment = temp / "end_segment.mp4"

        make_video_segment(
            end_card,
            end_audio,
            end_segment,
            end_duration,
            zoom=False,
        )

        segments.append(end_segment)

        update_stage(run_manifest, "end_card", "started")
        save_run_manifest(manifest_path, run_manifest)
        update_stage(run_manifest, "end_card", "completed")
        save_run_manifest(manifest_path, run_manifest)
        print("6. Joining scenes with restrained crossfades...")
        video_path = OUTPUT / "nur_reel.mp4"
        join_video_segments(
            segments,
            video_path,
            transition=VIDEO_TRANSITION_DURATION,
            transitions=[scene.get("transition", "fade") for scene in plan["video"]["scenes"]],
        )

        # Captions are timed proportionally to each spoken narration duration.
        # This is approximate alignment, not word-level speech recognition.
        scene_audio_durations = [
            probe_duration(temp / f"voice_{index}.mp3")
            for index in range(len(plan["video"]["scenes"]))
        ]
        caption_tracks = build_production_caption_tracks(
            plan["video"]["scenes"],
            scene_audio_durations,
            "Nūr. Build the person you want to become.",
            probe_duration(end_audio),
            end_duration,
            transition_duration=VIDEO_TRANSITION_DURATION,
        )
        combined_srt = write_combined_srt(
            caption_tracks,
            temp / "captions.srt",
        )
        captioned_video = OUTPUT / "nur_reel_captioned.mp4"
        burn_subtitle_track(video_path, combined_srt, captioned_video)
        captioned_video.replace(video_path)

        update_stage(run_manifest, "video_join", "completed")
        run_manifest["outputs"]["image"] = str(image_path)
        run_manifest["outputs"]["video"] = str(video_path)
        save_run_manifest(manifest_path, run_manifest)
        update_stage(run_manifest, "quality_checks", "started")
        save_run_manifest(manifest_path, run_manifest)
        print("8. Running quality checks...")

        qa = run_qa(
            image_path,
            video_path,
            plan,
        )

        save_json(
            OUTPUT / "latest_post.json",
            {
                "topic": plan["topic_slug"],
                "image_caption": plan["caption_image"],
                "video_caption": plan["caption_video"],
                "assets": ASSET_ATTRIBUTIONS,
                "editorial_quality": editorial_quality,
                "human_review": build_human_review_checklist(),
                "editorial_critique": plan.get("editorial_critique", {"status": "unavailable"}),
                "rulebook": plan.get("rulebook", {}),
                "ai_media_disclosure": qa.get("ai_media_disclosure", {}),
                "qa": qa,
            },
        )

        update_stage(run_manifest, "quality_checks", "completed", qa.get("status", "unknown"))
        update_stage(run_manifest, "package_metadata", "completed")
        run_manifest["outputs"]["package_metadata"] = str(OUTPUT / "latest_post.json")
        run_manifest["reused_artifacts"] = reused_artifacts
        run_manifest["image_usage"] = image_usage_summary(
            reused_artifacts, ASSET_ATTRIBUTIONS,
            int(os.getenv("CLOUDFLARE_MAX_IMAGES_PER_RUN", "5")),
        )
        run_manifest["status"] = "completed"
        run_manifest["updated_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        save_run_manifest(manifest_path, run_manifest)
        history.append(plan["topic_slug"])

        save_json(
            ROOT / "history.json",
            history[-50:],
        )

        print("Nūr media generation completed.")
        print(f"Image: {image_path}")
        print(f"Video: {video_path}")
        print("Manual review is required before publishing.")
    finally:
        # Persist the full provider trace on both success and failure paths so
        # an interrupted run never loses diagnostic evidence.
        run_manifest["provider_trace"] = [
            *PROVIDER_TRACE,
            *VOICEOVER_TRACE,
            {
                "adapter": "ffmpeg_motion", "provider": "FFmpeg local",
                "model": "h264/aac still-image motion assembly",
                "call_type": "live" if run_manifest["status"] == "completed" else "skipped",
                "status": "success" if run_manifest["status"] == "completed" else "unknown",
                "quota_state": "ok" if run_manifest["status"] == "completed" else "unknown",
                "free_tier_eligibility": "local_free",
                "motion_disclosure": "still_image_motion_not_full_ai_video",
            },
        ]
        run_manifest["secrets_exposed"] = False
        save_run_manifest(manifest_path, run_manifest)
        if cleanup_handle is not None:
            cleanup_handle.cleanup()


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
    response=post_groq_with_retries(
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


class EditorialCritiqueRejected(RuntimeError):
    """A valid independent critic rejected the creative plan; do not retry author models."""


def _format_critique_rejection(result: dict[str, Any], criteria: dict[str, int],
                               score: int, minimum: int) -> str:
    """Build concise, sanitized diagnostics without dumping the campaign plan."""
    provider = sanitize_diagnostic_text(result.get("provider") or "unknown", 40)
    model = sanitize_diagnostic_text(result.get("model") or "unknown", 80)
    breakdown = ", ".join(f"{key}={value}/5" for key, value in criteria.items())
    issues = [
        sanitize_diagnostic_text(item, 140)
        for item in result.get("blocking_issues", [])[:5]
    ]
    suggestions = [
        sanitize_diagnostic_text(item, 140)
        for item in result.get("suggestions", [])[:4]
    ]
    parts = [
        f"provider={provider}",
        f"model={model}",
        f"score={score}/30",
        f"minimum_criterion={minimum}/5",
        f"criteria=[{breakdown}]",
    ]
    if issues:
        parts.append("blocking_issues=[" + " | ".join(issues) + "]")
    if suggestions:
        parts.append("suggestions=[" + " | ".join(suggestions) + "]")
    if not result.get("approved"):
        parts.append("critic_decision=not_approved")
    return "; ".join(parts)


def run_second_model_critique(plan: dict[str, Any], author_provider: str | None = None) -> dict[str, Any]:
    """Use a provider different from the author; never override a valid rejection."""
    gemini_key=os.environ.get("GEMINI_API_KEY","").strip()
    groq_key=os.environ.get("GROQ_API_KEY","").strip()
    candidates=[]
    if author_provider != "gemini" and gemini_key:
        candidates.append(("gemini", lambda: critique_with_gemini(plan, gemini_key, os.environ.get("GEMINI_MODEL"))))
    if author_provider != "groq" and groq_key:
        candidates.append(("groq", lambda: critique_with_groq(plan, groq_key, os.environ.get("GROQ_MODEL"))))
    if not candidates:
        if os.getenv("NUR_STRICT_AI_MEDIA","").strip().lower() in ("1","true","yes"):
            raise RuntimeError("Strict AI media mode requires an alternate configured editorial provider for independent critique.")
        return {"status":"unavailable","reason":"No alternate configured provider","human_review_required":True}
    rejection: EditorialCritiqueRejected | None = None

    def checked_critique(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        nonlocal rejection
        result = call()
        # Once a valid critique exists, its rejection is authoritative. Do not
        # ask another model until one agrees simply to obtain a pass.
        result["status"] = "completed"
        result["author_provider"] = author_provider
        criteria = result["criteria"]
        score = sum(criteria.values())
        minimum = min(criteria.values())
        result["quality_score"] = score
        result["quality_max_score"] = 30
        result["quality_minimum"] = 3
        if not result["approved"] or result["blocking_issues"] or score < 24 or minimum < 3:
            details = _format_critique_rejection(result, criteria, score, minimum)
            rejection = EditorialCritiqueRejected(
                "Independent editorial critique rejected content: "
                + details
                + "; requires at least 24/30 and no criterion below 3."
            )
            raise ProviderCallError("policy", "editorial_critique_rejected") from None
        return result

    operations = {
        f"{name}_text": (lambda call=call: checked_critique(call))
        for name, call in candidates
    }
    chain = tuple(f"{name}_text" for name, _ in candidates)
    try:
        result, traces = run_with_fallback(
            "text_author", operations, chain=chain, live=True,
            max_attempts=2, base_delay=1.0,
            model_from_result=lambda value: value.get("model") if isinstance(value, dict) else None,
        )
        traces[-1].update({
            "capability": "text_critique", "author_provider": author_provider,
            "quality_score": result.get("quality_score"),
        })
        PROVIDER_TRACE.extend(traces)
        return result
    except ProviderExhaustedError as error:
        PROVIDER_TRACE.extend(getattr(error, "traces", []))
        if rejection is not None:
            raise rejection from None
        raise RuntimeError(
            "Independent editorial critique failed: " + sanitize_diagnostic_text(error, 400)
        ) from None


if __name__ == "__main__":
    try:
        asyncio.run(run_pipeline())
    except Exception as exc:
        try:
            manifest_path = OUTPUT / "production_run.json"
            manifest = load_json(manifest_path, new_run_manifest("failed_run"))
            record_failure(manifest, exc)
            save_run_manifest(manifest_path, manifest)
        except Exception as manifest_error:
            print(f"Could not save production failure manifest: {type(manifest_error).__name__}")
        # Do not let Python's final traceback print a raw requests/FFmpeg
        # exception (which can contain authenticated URLs or provider payloads).
        raise RuntimeError(
            f"Production run failed: {sanitize_diagnostic_text(exc, 500)}"
        ) from None
