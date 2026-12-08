import { NextResponse } from "next/server";
import { imageRequestSchema, cleanText } from "@/lib/schemas";
import { generateCloudflareImage } from "@/lib/ai-provider";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";
export const maxDuration = 180;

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
    const generated = await generateCloudflareImage(prompt, parsed.data.format);
    return NextResponse.json({
      image: generated.dataUrl,
      format: parsed.data.format,
      source: "Cloudflare Workers AI",
      model: generated.model,
      quality: "provider-generated; human review required"
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message || "Image generation failed. Check Cloudflare configuration and free allowance." }, { status: 503 });
  }
}