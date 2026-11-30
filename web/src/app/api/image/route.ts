import { NextResponse } from "next/server";
import { imageRequestSchema, cleanText } from "@/lib/schemas";
import { getOpenAI } from "@/lib/openai";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";
export const maxDuration = 120;

const SIZE_BY_FORMAT = {
  square: "1024x1024",
  portrait: "1024x1792",
  landscape: "1536x864"
} as const;

export async function POST(request: Request) {
  const limit = rateLimit(request, "image", 5, 10 * 60 * 1000);
  if (!limit.allowed) return NextResponse.json({ error: "Image generation limit reached. Try again later." }, { status: 429, headers: { "Retry-After": String(limit.retryAfter) } });
  try {
    const parsed = imageRequestSchema.safeParse(await request.json());
    if (!parsed.success) return NextResponse.json({ error: "Provide a visual brief and select a supported format." }, { status: 400 });

    const brief = cleanText(parsed.data.prompt, 1800);
    const prompt = `Create a premium, photorealistic social-media campaign visual for Nūr. Creative brief: ${brief}
Art direction: cinematic human-centred photography, believable subjects and environments, strong focal hierarchy, natural directional light, tactile detail, rich but restrained colour, deep forest green #064E3B and emerald #0B5D3B used as considered accents, warm ivory #F5F0E1 and muted gold #D4AF37 where appropriate. Sophisticated agency campaign quality, intentional composition, realistic anatomy and hands, professional lens and lighting choices, visually distinctive rather than generic stock imagery.
Do not render any words, letters, logos, captions, watermarks, UI mockups or typography. Leave intentional negative space for a separately typeset headline. Avoid generic gradients, neon, clutter and illustration-like low-detail shortcuts.`;

    const result = await getOpenAI().images.generate({
      model: process.env.OPENAI_IMAGE_MODEL || "gpt-image-2.5-flare",
      prompt,
      size: SIZE_BY_FORMAT[parsed.data.format],
      quality: "high",
      output_format: "png",
      n: 1
    });
    const image = result.data?.[0]?.b64_json;
    if (!image) throw new Error("Image provider returned no image data.");
    return NextResponse.json({
      image: `data:image/png;base64,${image}`,
      format: parsed.data.format,
      source: "OpenAI GPT Image",
      quality: "high"
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Unexpected image generation error.";
    const safeMessage = message.includes("OPENAI_API_KEY") ? message : "Image generation failed. Check provider access, billing and server logs.";
    return NextResponse.json({ error: safeMessage }, { status: 500 });
  }
}