"""Original recurring-character artwork for Nūr story mode.

The renderer is a deterministic, clearly labelled illustrated fallback. It is
not presented as photography or as a reference-conditioned AI image.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

CHARACTER_ID = "nur_lead_01"
CHARACTER_DESCRIPTION = (
    "The recurring fictional lead is an adult man in his late twenties with "
    "medium-brown skin, short natural coiled hair and a neatly trimmed beard. "
    "He wears the same deep forest-green overshirt over a warm ivory crew-neck "
    "shirt and charcoal trousers, with no visible logos or changing accessories. "
    "Keep his face, hairstyle, skin tone, apparent age, body proportions and "
    "clothing recognisably identical in every scene."
)


def _character(draw, width: int, height: int, pose: str) -> None:
    """Draw the same recognisable lead with small story-specific pose changes."""
    cx = int(width * (0.50 if pose != "walking" else 0.56))
    scale = min(width, height) / 900
    def p(value: float) -> int:
        return int(value * scale)
    # Soft cast shadow and legs.
    draw.ellipse((cx-p(160), int(height*.83), cx+p(170), int(height*.88)), fill="#26362F")
    leg_top = int(height*.68)
    draw.rounded_rectangle((cx-p(105), leg_top, cx-p(12), int(height*.88)),
                           radius=p(28), fill="#26343A")
    draw.rounded_rectangle((cx+p(12), leg_top, cx+p(105), int(height*.88)),
                           radius=p(28), fill="#26343A")
    # Shoes.
    draw.rounded_rectangle((cx-p(125), int(height*.86), cx-p(4), int(height*.91)),
                           radius=p(18), fill="#1B2424")
    draw.rounded_rectangle((cx+p(3), int(height*.86), cx+p(130), int(height*.91)),
                           radius=p(18), fill="#1B2424")
    # Shirt and overshirt: same palette and silhouette in every frame.
    torso_top, torso_bottom = int(height*.39), int(height*.72)
    draw.rounded_rectangle((cx-p(150), torso_top, cx+p(150), torso_bottom),
                           radius=p(58), fill="#0B5D3B", outline="#073F2C", width=p(5))
    draw.polygon([(cx-p(40),torso_top+p(8)),(cx,torso_top+p(70)),
                  (cx+p(40),torso_top+p(8)),(cx+p(12),torso_top+p(165)),
                  (cx-p(12),torso_top+p(165))], fill="#F5F0E1")
    draw.line((cx,torso_top+p(70),cx,torso_bottom-p(22)), fill="#D4AF37", width=max(1,p(3)))
    # Arms vary gently by action, while body/clothing remain fixed.
    if pose == "phone":
        draw.line((cx-p(125),torso_top+p(75),cx-p(190),torso_top+p(205),cx-p(40),torso_top+p(240)),
                  fill="#925A3D", width=p(43), joint="curve")
        draw.rounded_rectangle((cx-p(70),torso_top+p(200),cx-p(28),torso_top+p(290)),
                               radius=p(12), fill="#222C31")
    elif pose == "writing":
        draw.line((cx+p(125),torso_top+p(80),cx+p(190),torso_top+p(220),cx+p(35),torso_top+p(245)),
                  fill="#925A3D", width=p(43), joint="curve")
    elif pose == "walking":
        draw.line((cx-p(125),torso_top+p(80),cx-p(200),torso_top+p(215)),
                  fill="#925A3D", width=p(43))
        draw.line((cx+p(125),torso_top+p(80),cx+p(195),torso_top+p(200)),
                  fill="#925A3D", width=p(43))
    else:
        draw.line((cx-p(125),torso_top+p(80),cx-p(185),torso_top+p(235)),
                  fill="#925A3D", width=p(43))
        draw.line((cx+p(125),torso_top+p(80),cx+p(185),torso_top+p(235)),
                  fill="#925A3D", width=p(43))
    # Neck, ears, face, hair and beard.
    head_y = int(height*.27)
    draw.rounded_rectangle((cx-p(42),head_y+p(80),cx+p(42),head_y+p(155)),
                           radius=p(25), fill="#925A3D")
    draw.ellipse((cx-p(112),head_y-p(5),cx+p(112),head_y+p(245)), fill="#A96E4C")
    draw.ellipse((cx-p(125),head_y+p(75),cx-p(88),head_y+p(130)), fill="#925A3D")
    draw.ellipse((cx+p(88),head_y+p(75),cx+p(125),head_y+p(130)), fill="#925A3D")
    draw.pieslice((cx-p(116),head_y-p(15),cx+p(116),head_y+p(135)),
                  180,360, fill="#171D1B")
    draw.rounded_rectangle((cx-p(90),head_y+p(135),cx+p(90),head_y+p(238)),
                           radius=p(48), fill="#3B2924")
    draw.arc((cx-p(42),head_y+p(130),cx-p(8),head_y+p(155)),180,350,fill="#201B19",width=p(5))
    draw.arc((cx+p(8),head_y+p(130),cx+p(42),head_y+p(155)),180,350,fill="#201B19",width=p(5))
    draw.line((cx-p(18),head_y+p(180),cx+p(18),head_y+p(180)),fill="#E3B18B",width=p(4))


def render_character_scene(prompt: str, width: int, height: int,
                           destination: str | Path, *, scene_index: int = 0) -> Path:
    """Render an original story frame with the same lead and varied settings."""
    text = str(prompt or "").lower()
    pose = ("phone" if any(w in text for w in ("phone","scroll","screen","bed","night"))
            else "writing" if any(w in text for w in ("write","journal","notebook","desk","work"))
            else "walking" if any(w in text for w in ("walk","outside","street","morning","step"))
            else "standing")
    image = Image.new("RGB", (int(width), int(height)), "#182B25")
    draw = ImageDraw.Draw(image)
    # Atmospheric setting changes are deterministic and linked to the scene prompt.
    if any(w in text for w in ("night","bed","phone","scroll")):
        draw.rectangle((0,0,width,height), fill="#18222B")
        draw.rectangle((int(width*.07),int(height*.08),int(width*.42),int(height*.45)), fill="#304653")
        draw.line((int(width*.245),int(height*.08),int(width*.245),int(height*.45)),fill="#A9B8B5",width=max(2,width//240))
        draw.line((int(width*.07),int(height*.26),int(width*.42),int(height*.26)),fill="#A9B8B5",width=max(2,width//240))
        draw.ellipse((int(width*.68),int(height*.12),int(width*.86),int(height*.22)),fill="#D6C99D")
        draw.rectangle((0,int(height*.79),width,height),fill="#27332F")
    elif any(w in text for w in ("desk","work","write","notebook")):
        draw.rectangle((0,0,width,height),fill="#D7C7A7")
        draw.rectangle((int(width*.08),int(height*.1),int(width*.92),int(height*.47)),fill="#8EA59B")
        draw.rectangle((0,int(height*.73),width,height),fill="#4A4035")
        draw.rounded_rectangle((int(width*.16),int(height*.68),int(width*.84),int(height*.76)),
                               radius=max(4,width//90),fill="#B18B5D")
        draw.polygon([(int(width*.18),int(height*.68)),(int(width*.45),int(height*.62)),
                      (int(width*.66),int(height*.68)),(int(width*.4),int(height*.73))],fill="#F5F0E1")
    else:
        draw.rectangle((0,0,width,height),fill="#A8B9A7")
        draw.ellipse((int(width*.58),int(height*.08),int(width*.88),int(height*.28)),fill="#E6C986")
        for i in range(5):
            x=int(width*(.08+i*.2))
            draw.polygon([(x,int(height*.62)),(x+int(width*.12),int(height*.2)),
                          (x+int(width*.24),int(height*.62))],fill="#486B59")
        draw.rectangle((0,int(height*.72),width,height),fill="#526D55")
    # Light veil and a consistent character silhouette.
    _character(draw, int(width), int(height), pose)
    # Small scene label is omitted: captions are rendered by the video compositor.
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="JPEG", quality=94, optimize=True)
    return path


def make_reference_thumbnail(source: str | Path, destination: str | Path) -> Path:
    """Resize an approved character image to Klein's strict sub-512 reference limit."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        image = opened.convert("RGB")
        image.thumbnail((384, 384), Image.Resampling.LANCZOS)
        if image.width >= 512 or image.height >= 512:
            raise ValueError("Character reference must be smaller than 512x512.")
        image.save(path, "JPEG", quality=92, optimize=True)
    return path


def reference_fingerprint(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def generate_consistent_scene_set(scenes, directory, width, height, *,
                                 reference_image=None, conditioned_generator=None,
                                 allow_fallback=True):
    """Generate all four scenes with one source strategy, never a mixed fallback.

    If any reference-conditioned scene fails, partial outputs are discarded and
    all four scenes are rendered locally with the same recurring character.
    """
    if not isinstance(scenes, list) or len(scenes) != 4:
        raise ValueError("A consistent character story requires exactly four scenes.")
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    generated = []
    if reference_image is not None and callable(conditioned_generator):
        try:
            for index, scene in enumerate(scenes):
                destination = root / f"scene_{index}.jpg"
                result = conditioned_generator(scene, index, destination, reference_image)
                result = Path(result)
                if not result.is_file():
                    raise RuntimeError("A reference-conditioned scene was not created.")
                generated.append(result)
            return {"images": generated, "source": "reference_conditioned", "fallback_reason": None}
        except Exception as exc:
            for path in generated:
                path.unlink(missing_ok=True)
            for index in range(len(scenes)):
                (root / f"scene_{index}.jpg").unlink(missing_ok=True)
            fallback_reason = type(exc).__name__
            if not allow_fallback:
                raise RuntimeError("Reference-conditioned scene generation failed; strict AI mode forbids local fallback.") from None
    else:
        fallback_reason = None

    if not allow_fallback:
        raise RuntimeError("Strict AI mode requires a generated character reference and conditioned AI scene provider.")
    local = []
    for index, scene in enumerate(scenes):
        prompt = str(scene.get("image_prompt", ""))
        destination = root / f"scene_{index}.jpg"
        local.append(render_character_scene(prompt, width, height, destination, scene_index=index))
    return {"images": local, "source": "local_illustration", "fallback_reason": fallback_reason}
