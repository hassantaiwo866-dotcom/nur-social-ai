# Visual provider system

## Purpose
Nūr's visual pipeline must use topic-matched, high-quality visual material rather than treating a generated text prompt as a finished scene. This document records the provider layer and its operational safeguards.

## Available provider adapters
- **Google Gemini image generation**: opt-in image generation using `GEMINI_API_KEY`. The default image model is `gemini-3.1-flash-lite-image`; override with `GEMINI_IMAGE_MODEL`. Image generation is a paid API capability; the provider adapter never runs merely because a text-generation key exists. Enable it deliberately in workflow configuration before production use.
- **Pixabay photographs and video**: optional stock media using `PIXABAY_API_KEY`. Search results are downloaded, not hotlinked. Photo dimensions are validated with Pillow. Video streams are checked with ffprobe. Attribution metadata and the Pixabay Content License reference are recorded for human review.
- **Wikimedia Commons**: existing image source remains available with its existing licence-screening rules.
- **Nūr motion graphics**: generated locally with Pillow/FFmpeg for explanatory sequences and branded transitions; these are not presented as photography or footage.
- **Agnes Video 2.5 Flash**: a gated adapter is present and called by the Python scene pipeline to animate Nūr-generated stills. Its use requires explicit opt-in, an API key and operator confirmation of the current promotional price. The current adapter has a one-successful-video-per-process cap, so it does not yet provide AI motion for all four scenes in one campaign. Confirm current price and access in the authenticated Agnes console before any live request; a promotion is not a guaranteed allowance.

## Quality and safety rules
- Original character-story mode is stock-free: Pixabay and Wikimedia assets must not replace story scenes. Stock media is permitted only in a separately selected non-story editorial format.
- Prefer AI-generated images when the desired scene is unavailable in stock libraries or would otherwise be visually incoherent.
- Never label an AI image as a photograph captured by a human.
- Keep source, creator, asset ID, licence and source page in the media manifest where supplied.
- Reject undersized, invalid or unplayable assets.
- Human review remains mandatory for composition, representation, rights, privacy, watermarking and relevance.
- Missing optional keys must not break the production workflow. They must not silently trigger a paid generation request.
- No public publishing is performed by this provider layer.

## API cost note
Gemini image generation has no free tier in the current published Gemini Developer API pricing. The 1K Gemini 3.1 Flash Lite Image output is listed at approximately USD 0.0336 per image, excluding input and any additional processing. Confirm current pricing and billing before enabling it. See https://ai.google.dev/gemini-api/docs/pricing.

## Current integration status
The provider adapters are implemented and unit-tested independently. The next integration step is to connect provider selection to the editorial poster and scene renderer, then inspect actual outputs on a phone. Adapter tests do not establish that the user's API credentials, account billing, stock search results or production assets are working.


## Cloudflare Workers AI — free-plan image generation

- Agnes Video 2.5 Flash is called by `nur_generator.py` through `scene_video_provider.py` for Nūr-generated stills when explicitly enabled. The current one-successful-video-per-process cap means the other scenes use local FFmpeg still-motion. This is an integration limitation, not a full AI-video result. The paid `agnes-video-2.5` model is explicitly excluded. Replicate/MiniMax remains excluded.
- The Cloudflare adapter on this feature branch adds FLUX.2 Klein 4B (`@cf/black-forest-labs/flux-2-klein-4b`) as the image-generation path used by the cinematic generator. FLUX.1 Schnell remains available as a separately callable legacy adapter; it is not an automatic fallback. Agnes video is a separate provider adapter.
- Cloudflare documents a shared allowance of 10,000 Neurons per day on Workers Free, resetting at 00:00 UTC. Workers Free rejects requests after the allowance is exhausted. Workers Paid can bill usage above the free allocation, so Nūr requires the account to remain on **Workers Free**; do not enable this integration on Workers Paid.
- Legacy FLUX.1 Schnell is priced at 4.80 Neurons per 512x512 tile plus 9.60 Neurons per inference step. Its existing adapter requests four steps. FLUX.2 Klein 4B has separate pricing documented below. Both share the five-image per-process cap; actual daily output depends on dimensions and other Workers AI use in the same account.
- The API is disabled by default. After account verification, configure Actions secrets `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN`, then repository variables `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`.
- The adapter validates returned images, enforces the five-image process cap and has no paid fallback. On provider error or quota exhaustion, the generator continues to Pixabay, Wikimedia Commons and original local illustration.
- Adapter tests use mocked responses only. No live account, API token, quota or generated output has been verified.

Official references:
- Pricing and daily allocation: https://developers.cloudflare.com/workers-ai/platform/pricing/
- FLUX.1 Schnell model and REST API: https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/
- API limits and exhausted-quota error: https://developers.cloudflare.com/workers-ai/platform/errors/


## Agnes AI investigation — 21 November 2026

- Agnes's official site currently advertises a Free API and lists Image 2.5 Flash and Video 2.5 Flash among its model family. Its official integration skill documents `agnes-image-2.5-flash` at `POST /v1/images/generations` and `agnes-video-2.5-flash` at `POST /v1/videos`, with video polling via `video_id` and `model_name`.
- The official model reference says Video 2.5 Flash is 720P and has a limited-time `$0/sec` promotion. The standard `agnes-video-2.5` is paid. Promotions can change; confirm in the authenticated platform console immediately before use.
- Public Agnes reference tables show free/default image request-rate limits by resolution (1K: 20 executable RPM; 2K: 10; 3K: 1; 4K: 1) and free/default video at 1 executable RPM. These are rate limits, not a published daily generation allowance. No reliable free-tier daily image/video quota was found in the public official material reviewed.
- An independent free-tier tracker checked 6 November 2026 reports free access to `agnes-image-2.5-flash` and temporary free access to `agnes-video-2.5-flash`, no card required, with video limited to about one effective request per minute. This is secondary evidence, not a guarantee or contract.
- API base: `https://apihub.agnes-ai.com/v1`; auth: `Authorization: Bearer <AGNES_API_KEY>`. Official integration instructions: https://github.com/AgnesAI-Labs/skills/tree/main/agnes-ai-models. Official site: https://agnes-ai.com/.
- Current Nūr status: `agnes_video.py` implements one-video text-to-video creation, polling by `video_id` + `model_name`, and MP4 download. It is disabled unless both `ENABLE_AGNES_VIDEO_GENERATION=true` and `AGNES_VIDEO_FREE_PRICE_CONFIRMED=yes` are set, and `AGNES_API_KEY` is present. It has a one-video process cap, defaults to 4 seconds, fixes output at 720P, and never selects the paid model or retries a paid route. The confirmation variable is an operator attestation, not an automated billing guarantee.
- Tests mock the HTTP API. They verify the model allowlist, opt-in, free-price gate, request cap, polling and basic MP4 validation. They do not verify the user's API key, account eligibility, price, quota, queue availability, or real generated video.
- The adapter is wired into `nur_generator.py` through `scene_video_provider.py`, but the one-video process cap prevents four-scene AI-video coverage. Before any live request, verify the exact model price in the authenticated Agnes Platform console and confirm the key has free access. Stop if payment is required or any non-zero price appears. Never ask the user to paste the key into chat or commit it.


## FLUX.2 Klein 4B integration — feature branch

- Model: `@cf/black-forest-labs/flux-2-klein-4b`; endpoint uses Cloudflare Workers AI REST API.
- The Klein REST endpoint requires multipart form data, including when no reference images are supplied. The adapter sends prompt, width and height as multipart fields.
- Klein uses a fixed four-step inference process; Nūr does not send a configurable `steps` field.
- Supports up to four reference images. Each reference image must be smaller than 512x512. The adapter validates this locally before making a request.
- Output dimensions are bounded to 256–1920px per side. Nūr's current photo pipeline enforces at least 512px per side to meet its image validation rules.
- The existing Cloudflare opt-in, explicit Workers Free confirmation, credential checks and five-image per-process cap are shared with FLUX.1 Schnell. The adapter never attempts paid fallback. If generation fails or the shared Workers AI free allowance is exhausted, the pipeline continues through its existing stock/local-illustration fallbacks.
- The adapter is disabled by default. Existing repository secrets `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` are required, along with repository variables `CLOUDFLARE_FREE_PLAN_CONFIRMED=yes` and `ENABLE_CLOUDFLARE_IMAGE_GENERATION=true`.
- Unit tests use mocked HTTP responses. They do not verify the live Cloudflare credentials, actual account quota, generated image quality or production cost. A live smoke test requires a deliberate, separately approved generation.
- Pricing is not zero-cost per image: the current Cloudflare pricing table lists Klein 4B at 5.37 Neurons per 512x512 input tile and 26.05 Neurons per 512x512 output tile. Workers Free includes a shared daily 10,000-Neuron allowance. Check current account usage before enabling production runs.

Official references:
- FLUX.2 Klein 4B API and multipart/reference-image requirements: https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/
- Workers AI pricing and free allowance: https://developers.cloudflare.com/workers-ai/platform/pricing/


## Agnes Video 2.5 Flash adapter — feature branch

- Model allowlist: `agnes-video-2.5-flash` only. The paid `agnes-video-2.5` model is never selected.
- Create endpoint: `POST https://apihub.agnes-ai.com/v1/videos`; poll endpoint: `GET https://apihub.agnes-ai.com/agnesapi?video_id=<VIDEO_ID>&model_name=agnes-video-2.5-flash`.
- The request supports text-to-video and reference-image video, one output, 720P, 9:16 by default, and 4 seconds by default. The supported duration range is 4–12 seconds. Reference mode accepts up to five publicly accessible HTTPS image URLs and uses Agnes `<Picture N>` prompt references.
- The adapter is disabled by default and requires `ENABLE_AGNES_VIDEO_GENERATION=true`, `AGNES_VIDEO_FREE_PRICE_CONFIRMED=yes`, and the existing `AGNES_API_KEY` secret. Optional `AGNES_BASE_URL` must use HTTPS and end in `/v1`.
- The free-price confirmation is deliberately manual. Agnes currently describes the Flash price as a limited-time $0/sec promotion; promotions, access, rate limits, and queue availability can change. A successful API key or mocked test does not prove that a user's account is free.
- A hard cap allows one video per Python process. The adapter does not automatically retry video creation, switch to the paid model, or fall back to another paid provider. It polls the asynchronous task and downloads only a secure HTTPS MP4 result. The earlier URL-reference limitation is superseded by the Day 4 inline Base64 first-frame handoff described below.
- Unit tests use mocked responses only. No live Agnes API request or video generation has been performed. Production scene assembly remains opt-in and falls back to local FFmpeg still-motion if Agnes is unavailable.

Official references:
- Agnes integration skill: https://github.com/AgnesAI-Labs/skills/tree/main/agnes-ai-models
- Agnes model catalogue: https://github.com/AgnesAI-Labs/skills/blob/main/agnes-ai-models/references/model_catalog.md
- Agnes platform: https://platform.agnes-ai.com/


## Day 4 — direct inline image-to-video handoff

### Design
- Nūr-generated FLUX images remain local until the video stage.
- `scene_video_provider.py` reads the selected local PNG/JPEG/WebP image, enforces a 10 MiB maximum, Base64-encodes it, and passes it to Agnes Video 2.5 Flash using `first_frame` with `mode: img2video`.
- No public URL, temporary hosting, storage account, bucket, signed URL, or R2 credential is required.
- Original character-story mode does not use stock video. Agnes remains opt-in; local FFmpeg still-motion is the fallback.

### Safety limits
- Disabled unless `ENABLE_AGNES_VIDEO_GENERATION=true` and the existing free-price confirmation is present in the Agnes adapter.
- Maximum image size is 10 MiB; accepted types are PNG, JPEG and WebP.
- Base64 image bytes are included in the HTTPS API request and are not persisted by the bridge as a separate upload.
- The existing one-video-per-process cap remains; no paid model or paid fallback is used.
- Tests mock the provider API. No live Agnes request, account pricing, or generated video has been verified.

### Official reference
- Agnes Video API reference: https://github.com/AgnesAI-Labs/skills/tree/main/agnes-ai-models
- Model catalogue: https://github.com/AgnesAI-Labs/skills/blob/main/agnes-ai-models/references/model_catalog.md


## Day 5 — canonical brand tokens

- Added `brand_tokens.py` as the single source of truth for Nūr Media's palette and wordmark/tagline constants.
- Palette: primary emerald `#0B5D3B`, deep forest `#064E3B`, near-black `#080808`, warm ivory `#F5F0E1`, muted gold `#D4AF37`, earth bronze `#A68A64`, charcoal `#1C1C1C`.
- `media_quality.py` and `nur_generator.py` now import these tokens instead of maintaining duplicated colour definitions.
- The brand system does not recolour source photography or footage; colour remains in graphic overlays, typography and accents.
- Added tests for canonical hex and RGB values and invalid palette lookups.
- No API, dependency, credential, generation cost or publishing behaviour changed.


## Original character-story mode

The generator now renders the recurring fictional lead as original illustrated scenes when reference-conditioned image generation is unavailable. When Cloudflare FLUX.2 Klein is enabled and the free-plan confirmation is present, it first creates one character reference, downsizes it below 512×512, and supplies that reference to each of the four scene calls. This uses the existing five-image per-run cap (one reference plus four scenes); the poster is generated locally and does not consume a provider request. No stock video or stock photograph fallback is permitted in this mode. The manifest records reference status and SHA-256 fingerprint. Text guidance or local illustration must not be described as reference-conditioned AI continuity.

## Original character-story mode

The production generator creates one recurring fictional character reference when the guarded FLUX.2 Klein provider is enabled, resizes the reference below 512×512, and passes it to each of the four original scene-generation calls. The one-reference-plus-four-scenes plan fits the existing five-image per-run cap. The poster does not consume a provider request. If the reference provider is unavailable, the generator uses a deterministic local character illustration with the same fixed character design and records that it is not reference-conditioned. No stock video, stock photograph or Wikimedia Commons asset may replace a story scene. Human review remains required; visual identity still needs manual confirmation in the rendered pilot.