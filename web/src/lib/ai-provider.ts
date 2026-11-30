import { Buffer } from "node:buffer";

type ProviderResult = { text: string; provider: "Google Gemini" | "Groq"; model: string };

async function discoverGeminiModel(apiKey: string): Promise<string> {
  const response = await fetch("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000", {
    headers: { "x-goog-api-key": apiKey }, cache: "no-store", signal: AbortSignal.timeout(20_000)
  });
  if (!response.ok) throw new Error("Gemini model discovery failed.");
  const payload = await response.json() as { models?: Array<{ name?: string; supportedGenerationMethods?: string[] }> };
  const models = (payload.models ?? [])
    .filter(model => model.supportedGenerationMethods?.includes("generateContent"))
    .map(model => (model.name ?? "").split("/").pop() ?? "")
    .filter(Boolean);
  const preferred = process.env.GEMINI_MODEL?.trim();
  if (preferred && models.includes(preferred)) return preferred;
  for (const candidate of ["gemini-3.8-flash", "gemini-3.0-flash"]) {
    if (models.includes(candidate)) return candidate;
  }
  const flash = models.find(model => /flash/i.test(model));
  if (flash) return flash;
  if (models.length) return models[0];
  throw new Error("No Gemini generateContent model is available for this account.");
}

async function discoverGroqModel(apiKey: string): Promise<string> {
  const response = await fetch("https://api.groq.com/openai/v1/models", {
    headers: { Authorization: `Bearer ${apiKey}` }, cache: "no-store", signal: AbortSignal.timeout(20_000)
  });
  if (!response.ok) throw new Error("Groq model discovery failed.");
  const payload = await response.json() as { data?: Array<{ id?: string; active?: boolean }> };
  const models = (payload.data ?? []).filter(model => model.active !== false).map(model => model.id ?? "").filter(Boolean);
  const preferred = process.env.GROQ_MODEL?.trim();
  if (preferred && models.includes(preferred)) return preferred;
  for (const candidate of ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]) {
    if (models.includes(candidate)) return candidate;
  }
  if (models.length) return models[0];
  throw new Error("No active Groq model is available for this account.");
}

async function generateWithGemini(instructions: string, input: string): Promise<ProviderResult> {
  const key = process.env.GEMINI_API_KEY?.trim();
  if (!key) throw new Error("Gemini is not configured.");
  const model = await discoverGeminiModel(key);
  const response = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`, {
    method: "POST",
    headers: { "x-goog-api-key": key, "Content-Type": "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(90_000),
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: instructions }] },
      contents: [{ role: "user", parts: [{ text: input }] }],
      generationConfig: { responseMimeType: "application/json", temperature: 0.75 }
    })
  });
  if (!response.ok) throw new Error("Gemini content generation failed.");
  const payload = await response.json() as { candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }> };
  const text = payload.candidates?.[0]?.content?.parts?.map(part => part.text ?? "").join("").trim();
  if (!text) throw new Error("Gemini returned an empty response.");
  return { text, provider: "Google Gemini", model };
}

async function generateWithGroq(instructions: string, input: string): Promise<ProviderResult> {
  const key = process.env.GROQ_API_KEY?.trim();
  if (!key) throw new Error("Groq is not configured.");
  const model = await discoverGroqModel(key);
  const response = await fetch("https://api.groq.com/openai/v1/chat/completions", {
    method: "POST",
    headers: { Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    cache: "no-store",
    signal: AbortSignal.timeout(90_000),
    body: JSON.stringify({
      model,
      messages: [{ role: "system", content: instructions }, { role: "user", content: input }],
      temperature: 0.75,
      response_format: { type: "json_object" }
    })
  });
  if (!response.ok) throw new Error("Groq content generation failed.");
  const payload = await response.json() as { choices?: Array<{ message?: { content?: string } }> };
  const text = payload.choices?.[0]?.message?.content?.trim();
  if (!text) throw new Error("Groq returned an empty response.");
  return { text, provider: "Groq", model };
}

/** Gemini is primary; Groq is the existing configured backup. No local copy fallback. */
export async function generateJson(instructions: string, input: string): Promise<ProviderResult> {
  const errors: string[] = [];
  for (const [name, enabled, run] of [
    ["Google Gemini", Boolean(process.env.GEMINI_API_KEY?.trim()), generateWithGemini],
    ["Groq", Boolean(process.env.GROQ_API_KEY?.trim()), generateWithGroq]
  ] as const) {
    if (!enabled) continue;
    try { return await run(instructions, input); }
    catch { errors.push(name); }
  }
  if (!errors.length) throw new Error("No AI text provider is configured. Add GEMINI_API_KEY or GROQ_API_KEY to the server environment.");
  throw new Error(`Configured AI text providers failed: ${errors.join(", ")}. Check provider access and try again.`);
}

export async function generateCloudflareImage(
  prompt: string,
  format: "square" | "portrait" | "landscape"
): Promise<{ dataUrl: string; model: string }> {
  const enabled = process.env.ENABLE_CLOUDFLARE_IMAGE_GENERATION?.trim().toLowerCase();
  if (!["1", "true", "yes"].includes(enabled ?? "")) {
    throw new Error("Cloudflare image generation is disabled. Enable it only after confirming the account is on Workers Free.");
  }
  if (process.env.CLOUDFLARE_FREE_PLAN_CONFIRMED?.trim().toLowerCase() !== "yes") {
    throw new Error("Confirm the Cloudflare account is on Workers Free (not Workers Paid) before enabling image generation.");
  }
  const account = process.env.CLOUDFLARE_ACCOUNT_ID?.trim();
  const token = process.env.CLOUDFLARE_API_TOKEN?.trim();
  if (!account || !token) throw new Error("Cloudflare image credentials are not configured on the server.");
  const dimensions = format === "square" ? [1024, 1024] : format === "portrait" ? [1024, 1792] : [1536, 864];
  const form = new FormData();
  form.set("prompt", prompt.slice(0, 2048));
  form.set("width", String(dimensions[0]));
  form.set("height", String(dimensions[1]));
  const response = await fetch(
    `https://api.cloudflare.com/client/v4/accounts/${account}/ai/run/@cf/black-forest-labs/flux-2-klein-4b`,
    { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form, cache: "no-store", signal: AbortSignal.timeout(150_000) }
  );
  if (!response.ok) throw new Error("Cloudflare FLUX.2 Klein image generation failed or the free allowance is unavailable.");
  const contentType = response.headers.get("content-type") ?? "";
  let bytes: Buffer;
  let mime = contentType.split(";")[0] || "image/png";
  if (contentType.startsWith("image/")) {
    bytes = Buffer.from(await response.arrayBuffer());
  } else {
    const payload = await response.json() as { image?: string; result?: { image?: string } };
    const encoded = payload.result?.image ?? payload.image;
    if (!encoded) throw new Error("Cloudflare returned no image data.");
    bytes = Buffer.from(encoded, "base64");
    mime = "image/png";
  }
  const validPng = bytes.length > 5_000 && bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
  const validJpeg = bytes.length > 5_000 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff;
  const validWebp = bytes.length > 5_000 && bytes.toString("ascii", 0, 4) === "RIFF" && bytes.toString("ascii", 8, 12) === "WEBP";
  if (!validPng && !validJpeg && !validWebp) throw new Error("Cloudflare returned an invalid or undersized image.");
  if (validPng) mime = "image/png";
  else if (validJpeg) mime = "image/jpeg";
  else if (validWebp) mime = "image/webp";
  return { dataUrl: `data:${mime};base64,${bytes.toString("base64")}`, model: "@cf/black-forest-labs/flux-2-klein-4b" };
}
