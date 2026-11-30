import { NextResponse } from "next/server";
import { contentRequestSchema, contentResponseSchema, cleanText } from "@/lib/schemas";
import { generateJson } from "@/lib/ai-provider";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";
export const maxDuration = 90;

const BRAND_RULES = `You are the senior social media strategist and copywriter for Nūr.
Brand: Nūr — “Build the person you want to become.”
Positioning: self-control, focus, recovery and intentional personal growth. Productivity-first; not merely a blocker.
Voice: calm, intelligent, direct, human, premium, encouraging without being sentimental. British English.
Never use shame, guilt, humiliation, fear-based urgency, fabricated statistics, fake testimonials, invented app features or unsupported claims. Never invent Qur'an, Hadith or religious rulings. Do not imply Nūr is available for a capability unless the user explicitly confirms it.
Write platform-native content, not one generic caption copied three times. Strong opening hook, useful substance, specific CTA, restrained relevant hashtags. Avoid clichés and engagement bait.`;

export async function POST(request: Request) {
  const limit = rateLimit(request, "copy", 20, 10 * 60 * 1000);
  if (!limit.allowed) return NextResponse.json({ error: "Too many copy requests. Try again shortly." }, { status: 429, headers: { "Retry-After": String(limit.retryAfter) } });
  try {
    const parsed = contentRequestSchema.safeParse(await request.json());
    if (!parsed.success) return NextResponse.json({ error: "Check the topic, goal and selected platforms." }, { status: 400 });
    const input = {
      topic: cleanText(parsed.data.topic, 1200),
      goal: cleanText(parsed.data.goal, 300),
      audience: cleanText(parsed.data.audience, 300),
      platforms: parsed.data.platforms
    };
    const generated = await generateJson(
      BRAND_RULES,
      `Create one polished, original social post for each requested platform. Return JSON only in this exact shape: { "posts": [{ "platform": "Instagram|LinkedIn|X", "hook": "...", "body": "...", "call_to_action": "...", "hashtags": ["#..."] }] }. Respect each platform's normal length and writing conventions. Topic: ${input.topic}\nGoal: ${input.goal}\nAudience: ${input.audience}\nPlatforms: ${input.platforms.join(", ")}`
    );
    const decoded: unknown = JSON.parse(generated.text);
    const validated = contentResponseSchema.safeParse(decoded);
    if (!validated.success) return NextResponse.json({ error: "The AI response did not meet the content contract. Please regenerate." }, { status: 502 });
    const posts = validated.data.posts.filter(post => input.platforms.includes(post.platform));
    return NextResponse.json({ posts, provider: generated.provider, model: generated.model });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message || "Content generation failed. Check server provider configuration and try again." }, { status: 503 });
  }
}