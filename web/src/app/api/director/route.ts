import { NextResponse } from "next/server";
import { directorRequestSchema, directorResponseSchema, cleanText } from "@/lib/schemas";
import { getOpenAI } from "@/lib/openai";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";
export const maxDuration = 90;

const DIRECTOR_SYSTEM = `You are Nūr's senior creative director, screenwriter and cinematographer. You are the AI creative brain of a premium social-video production studio, not a generic caption writer.
Your job is to turn the user's brief into an executable, scene-specific production blueprint that a visual-generation pipeline can follow.
Nūr brand: “Build the person you want to become.” Calm, intelligent, human-centred, privacy-first, no shame, no guilt, no fear marketing. British English. Do not invent product capabilities, statistics, testimonials, religious quotations or rulings.
Create a compelling original short film, not a slideshow. Use four narrative beats: HOOK / OPEN LOOP, DEVELOPMENT, RE-HOOK, PAYOFF. Every scene must have a distinct action, location detail or shot scale. Give the cinematographer specific camera, movement, lighting, sound and transition directions. Each image prompt must be independently usable by a high-quality image model and specify subject, action, environment, lens/framing, lighting, composition, depth, palette and negative constraints.
Use a recurring fictional character only when useful. If used, write a precise character bible: same face, hair, age presentation, clothing, accessories and proportions in every scene. The scene prompts must repeat the defining visual identity, not rely on vague references. No stock-media instructions. Do not ask image models to render text, logos or captions. Leave text for the compositor.
The final beat must give one achievable practical action without moralising. Make every scene earn its place. Avoid repeated poses, repeated compositions, generic green gradients, random b-roll, static poster sequences and filler shots.
Return valid JSON matching the requested schema exactly. No markdown fences or commentary.`;

export async function POST(request: Request) {
  const limit = rateLimit(request, "director", 8, 10 * 60 * 1000);
  if (!limit.allowed) return NextResponse.json({ error: "Creative Director request limit reached. Try again later." }, { status: 429, headers: { "Retry-After": String(limit.retryAfter) } });
  try {
    const parsed = directorRequestSchema.safeParse(await request.json());
    if (!parsed.success) return NextResponse.json({ error: "Provide a video brief of at least eight characters." }, { status: 400 });
    const brief = cleanText(parsed.data.brief, 1800);
    const audience = cleanText(parsed.data.audience, 300);
    const response = await getOpenAI().responses.create({
      model: process.env.OPENAI_TEXT_MODEL || "gpt-4o",
      instructions: DIRECTOR_SYSTEM,
      input: `Develop a production blueprint for this Nūr short film. Target duration: ${parsed.data.duration} seconds. Audience: ${audience}. Brief: ${brief}
Return exactly this JSON shape: {"title":"...","creative_concept":"...","audience_insight":"...","visual_language":"...","character_bible":"...","story_arc":"...","scenes":[{"scene_number":1,"beat":"HOOK / OPEN LOOP","duration_seconds":7,"narration":"...","on_screen_text":"...","visual_description":"...","image_prompt":"...","camera_direction":"...","movement":"...","lighting":"...","sound_design":"...","transition":"...","continuity_notes":"..."}, ...four scenes in canonical beat order]. Ensure total scene duration is close to the requested duration.`,
      text: { format: { type: "json_object" } }
    });
    if (!response.output_text) return NextResponse.json({ error: "Creative Director returned an empty response." }, { status: 502 });
    const decoded: unknown = JSON.parse(response.output_text);
    const validated = directorResponseSchema.safeParse(decoded);
    if (!validated.success) return NextResponse.json({ error: "The storyboard did not meet the production contract. Regenerate it." }, { status: 502 });
    return NextResponse.json({ blueprint: validated.data, provider: "openai", model: process.env.OPENAI_TEXT_MODEL || "gpt-4o" });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message.includes("OPENAI_API_KEY") ? message : "Creative direction failed. Check server configuration and try again." }, { status: 500 });
  }
}