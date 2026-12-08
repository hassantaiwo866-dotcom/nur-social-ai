# Nūr Social AI

Prelaunch editorial media pipeline for Nūr: privacy-first self-control, protection, recovery and personal growth, communicated without shame, guilt or fear.

## Pipeline
- Editorial plan: Gemini → Groq → built-in local fallback.
- Models are discovered from each configured account's live model catalogue. `GEMINI_MODEL` and `GROQ_MODEL` are preferences used only when listed by that account.
- Visuals: original character-led story scenes by default. When explicitly enabled on a confirmed Workers Free account, Cloudflare FLUX.2 Klein creates one character reference and conditions all four original scene images. This uses the existing five-image request cap. If unavailable, Nūr renders a deterministic recurring-character illustration sequence. Story scenes never use stock footage, stock photos or Wikimedia Commons. Those sources are reserved for a separately selected editorial format. Provider adapters are documented in `docs/VISUAL_PROVIDER_SYSTEM.md`.
- Production: story-matched character artwork, consistent vertical scene design, Edge TTS voiceover and FFmpeg crossfade assembly.
- Human review remains mandatory. Telegram publishing retains its explicit `NUR_APPROVED=yes` gate and passing-QA requirement.

## GitHub Actions secrets
- `GEMINI_API_KEY` — optional text provider.
- `GROQ_API_KEY` — optional fallback text provider.
- `PIXABAY_API_KEY` — optional stock photograph and portrait-video search.
- `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` — optional Cloudflare Workers AI image generation credentials.
- `TELEGRAM_BOT_TOKEN` — optional bot token used only for private review delivery.
- `TELEGRAM_REVIEW_CHAT_ID` — optional dedicated review chat ID; if omitted, the existing `TELEGRAM_CHAT_ID` is reused.

Keep credentials in repository Actions secrets, never source files. Cloudflare image generation is disabled by default. To use it, keep the account on the **Workers Free plan**, add the two Cloudflare values above as Actions secrets, then set repository variables `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`. The pipeline allows at most five FLUX.2 Klein images per Python run and never switches to a paid provider. Do not use a Workers Paid account for this free-only setup. Gemini image generation remains paid and disabled in the normal free-only workflow. At least one text provider key is recommended.

## Local run
Python 3.11, FFmpeg and ffprobe are required.

```bash
python -m pip install -r requirements.txt
python nur_generator.py
```

Generated media is written to `output/`. Actions uploads it as an artifact and, when both Telegram review secrets are configured, sends the image and video to the configured private review chat. This preview path is separate from public publishing. The existing `telegram_publisher.py` still requires `NUR_APPROVED=yes` and passing QA.

## Image rights and review
Original character-story mode is stock-free and records whether each scene used reference-conditioned AI generation or deterministic local illustration. Local illustration is labelled as original artwork, not photography. The separate editorial mode retains licence screening and source attribution for external assets.

See [visual provider system](docs/VISUAL_PROVIDER_SYSTEM.md), [Day 1 stabilisation notes](docs/DAY1_STABILISATION.md), [Day 2 visual quality notes](docs/DAY2_VISUAL_QUALITY.md) and [private Telegram review setup](docs/TELEGRAM_PRIVATE_REVIEW.md).


## Day 4 — direct image-to-video handoff

The Day 4 feature branch sends a Nūr-generated scene image to Agnes Video 2.5 Flash as inline Base64 in the `first_frame` field (`mode: img2video`). No temporary hosting, public URL, storage subscription, or R2 credentials are required. Original character-led scenes are the default; Agnes is optional and local FFmpeg still-motion remains the fallback.

Live use remains disabled until configured. It requires the existing `AGNES_API_KEY` secret and explicit opt-in plus confirmation that the Flash model is currently $0. No paid model fallback is permitted. Images are limited to 10 MiB and PNG/JPEG/WebP. The API receives image bytes directly; no image hosting is created. Tests use mocked requests only; no live Agnes generation has been performed.


## Day 5 — canonical brand tokens

Nūr Media's graphic palette is centralized in `brand_tokens.py`: primary emerald `#0B5D3B`, deep forest `#064E3B`, near-black `#080808`, warm ivory `#F5F0E1`, muted gold `#D4AF37`, earth bronze `#A68A64`, and charcoal `#1C1C1C`. Photography and video retain natural colour; brand colour is used in overlays, type and graphic accents.

## Production preview

The [manual production preview guide](docs/PRODUCTION_PREVIEW_WORKFLOW.md) explains how to run one private review package through GitHub Actions after the workflow change is merged into the default branch. The preview does not publish content.

## Nūr Studio web workspace

The Next.js application in [web/](web/) provides an AI copy and campaign-image workspace. See [web studio setup and capability boundaries](docs/WEB_STUDIO.md). It is an additional interface, not a replacement for the Python story/video engine. Configure Gemini/Groq text-provider credentials and the explicitly gated Cloudflare Workers Free image credentials in the server environment; never commit API keys. The Studio no longer depends on OpenAI. The web CI workflow type-checks and builds the application without making live provider calls.
