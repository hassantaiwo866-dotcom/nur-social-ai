import { NextResponse } from "next/server";
import { contentRequestSchema, contentResponseSchema, cleanText } from "@/lib/schemas";
import { getOpenAI } from "@/lib/openai";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";
export const maxDuration = 60;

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
    const raw = await request.json();
    const parsed = contentRequestSchema.safeParse(raw);
    if (!parsed.success) {
      return NextResponse.json({ error: "Check the topic, goal and selected platforms.", details: parsed.error.flatten() }, { status: 400 });
    }

    const input = {
      topic: cleanText(parsed.data.topic, 1200),
      goal: cleanText(parsed.data.goal, 300),
      audience: cleanText(parsed.data.audience, 300),
      platforms: parsed.data.platforms
    };

    const response = await getOpenAI().responses.create({
      model: process.env.OPENAI_TEXT_MODEL || "gpt-4o",
      instructions: BRAND_RULES,
      input: `Create one polished, original social post for each requested platform. Return JSON only in this exact shape: { "posts": [{ "platform": "Instagram|LinkedIn|X", "hook": "...", "body": "...", "call_to_action": "...", "hashtags": ["#..."] }] }. Respect each platform's normal length and writing conventions. Topic: ${input.topic}\nGoal: ${input.goal}\nAudience: ${input.audience}\nPlatforms: ${input.platforms.join(", ")}`,
      text: { format: { type: "json_object" } }
    });

    const output = response.output_text;
    if (!output) throw new Error("The AI returned an empty content response.");
    const decoded: unknown = JSON.parse(output);
    const validated = contentResponseSchema.safeParse(decoded);
    if (!validated.success) {
      return NextResponse.json({ error: "The AI response did not meet the content contract. Please regenerate." }, { status: 502 });
    }
    const posts = validated.data.posts.filter(post => input.platforms.includes(post.platform));
    return NextResponse.json({ posts, provider: "openai", model: process.env.OPENAI_TEXT_MODEL || "gpt-4o" });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unexpected generation error.";
    const safeMessage = message.includes("OPENAI_API_KEY") ? message : "Content generation failed. Check server configuration and try again.";
    return NextResponse.json({ error: safeMessage }, { status: 500 });
  }
}