"use client";

import { useState } from "react";
import { Check, Clapperboard, Copy, LoaderCircle, Sparkles } from "lucide-react";

type Scene = {
  scene_number: number; beat: string; duration_seconds: number; narration: string;
  on_screen_text: string; visual_description: string; image_prompt: string;
  camera_direction: string; movement: string; lighting: string; sound_design: string;
  transition: string; continuity_notes: string;
};
type Blueprint = {
  title: string; creative_concept: string; audience_insight: string;
  visual_language: string; character_bible: string; story_arc: string; scenes: Scene[];
};

export default function CreativeDirector() {
  const [brief, setBrief] = useState("");
  const [audience, setAudience] = useState("Adults interested in focus, self-control and intentional growth");
  const [duration, setDuration] = useState("25");
  const [blueprint, setBlueprint] = useState<Blueprint | null>(null);\n  const [authorProvider, setAuthorProvider] = useState<"gemini" | "groq" | "">("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [production, setProduction] = useState<{ requestId: string; status: string; conclusion?: string | null; url?: string; error?: string } | null>(null);
  const [productionBusy, setProductionBusy] = useState(false);
  const [productionError, setProductionError] = useState("");

  async function direct() {
    setBusy(true); setError(""); setBlueprint(null);
    try {
      const response = await fetch("/api/director", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief, audience, duration }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Creative direction failed.");
      setBlueprint(data.blueprint);\n      setAuthorProvider(data.provider === "Google Gemini" ? "gemini" : data.provider === "Groq" ? "groq" : "");
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Creative direction failed.");
    } finally { setBusy(false); }
  }

  async function copyBlueprint() {
    if (!blueprint) return;
    await navigator.clipboard.writeText(JSON.stringify(blueprint, null, 2));
    setCopied(true); window.setTimeout(() => setCopied(false), 1800);
  }

  async function producePrivateReview(useBlueprint: boolean) {
    if ((useBlueprint && !blueprint) || (!useBlueprint && brief.trim().length < 8) || productionBusy) return;
    setProductionBusy(true);
    setProductionError("");
    setProduction(null);
    try {
      const started = await fetch("/api/production", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(useBlueprint ? { blueprint, authorProvider } : { brief, audience })
      });
      const startData = await started.json();
      if (!started.ok) throw new Error(startData.error || "Could not queue production.");
      const requestId = String(startData.requestId);
      setProduction({ requestId, status: "queued" });

      for (let attempt = 0; attempt < 180; attempt += 1) {
        await new Promise(resolve => window.setTimeout(resolve, 10000));
        const checked = await fetch(`/api/production?requestId=${encodeURIComponent(requestId)}`, { cache: "no-store" });
        const statusData = await checked.json();
        if (!checked.ok) throw new Error(statusData.error || "Could not read production status.");
        setProduction({ requestId, ...statusData });
        if (statusData.status === "completed") {
          if (statusData.conclusion !== "success") throw new Error("Production failed. Open the GitHub run for its failure summary.");
          return;
        }
        if (statusData.status === "cancelled") throw new Error("Production was cancelled.");
      }
      throw new Error("Production is taking longer than expected. The GitHub run continues; use its status link to check it.");
    } catch (issue) {
      setProductionError(issue instanceof Error ? issue.message : "Private production failed.");
    } finally {
      setProductionBusy(false);
    }
  }

  return (
    <section className="panel mt-6 rounded-2xl p-5 sm:p-7">
      <div className="mb-6 flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div className="flex items-center gap-3"><div className="rounded-xl bg-violet-300/10 p-2.5 text-violet-200"><Clapperboard size={20} /></div><div><div className="eyebrow mb-1">AI CREATIVE DIRECTOR</div><h2 className="text-lg font-semibold">Direct the entire film</h2><p className="mt-1 text-xs text-white/40">AI writes the story, storyboard and scene-by-scene production instructions for a 20–30 second film.</p></div></div>
        <span className="rounded-full border border-violet-300/15 bg-violet-300/[.06] px-3 py-1.5 text-[10px] tracking-wider text-violet-200">4-SCENE STORY · 20–30s</span>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_220px]">
        <div><label className="mb-2 block text-xs font-medium text-white/70">What should this film communicate?</label><textarea className="field min-h-28 resize-y text-sm leading-6" maxLength={1800} value={brief} onChange={event => setBrief(event.target.value)} placeholder="Describe the human insight, topic, campaign objective or story idea. The AI director will develop the narrative and visual treatment..." /><label className="mb-2 mt-4 block text-xs font-medium text-white/70">Audience</label><input className="field text-sm" maxLength={300} value={audience} onChange={event => setAudience(event.target.value)} /></div>
        <div><label className="mb-2 block text-xs font-medium text-white/70">Target duration</label><div className="grid grid-cols-3 gap-2 lg:grid-cols-1">{["20", "25", "30"].map(value => <button key={value} onClick={() => setDuration(value)} className={`rounded-xl border px-3 py-3 text-xs transition ${duration === value ? "border-violet-300/40 bg-violet-300/[.09] text-violet-100" : "border-white/[.08] text-white/50"}`}>{value} seconds</button>)}</div><button className="primary-btn mt-4 w-full" disabled={busy || brief.trim().length < 8} onClick={direct}>{busy ? <LoaderCircle size={15} className="animate-spin" /> : <Sparkles size={15} />}{busy ? "Directing film..." : "Create film blueprint"}</button><button className="ghost-btn mt-2 w-full" disabled={productionBusy || brief.trim().length < 8} onClick={() => producePrivateReview(false)}>{productionBusy ? <LoaderCircle size={15} className="animate-spin" /> : <Clapperboard size={15} />}Generate & produce with connected AI</button><p className="mt-2 text-[10px] leading-4 text-white/40">Uses Gemini, Groq and Cloudflare credentials already stored in GitHub Actions. No local AI provider keys required.</p></div>
      </div>
      {(production || productionError) && <div className="mt-4 rounded-xl border border-emerald-200/15 bg-emerald-200/[.04] p-4">
        {production && <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="text-emerald-100/80">Production status: {production.status}{production.conclusion ? ` · ${production.conclusion}` : ""}</span>
          {production.url && <a className="text-violet-200 underline underline-offset-4" href={production.url} target="_blank" rel="noreferrer">Open GitHub run</a>}
          {production.status === "completed" && production.conclusion === "success" && <a className="rounded-lg bg-emerald-200 px-3 py-2 font-semibold text-[#06251B]" href={`/api/production/artifact?requestId=${encodeURIComponent(production.requestId)}`}>Download review package</a>}
        </div>}
        {productionError && <p role="alert" className="text-xs text-red-200">{productionError}</p>}
      </div>}
      {error && <p role="alert" className="mt-4 text-xs text-red-200">{error}</p>}
      {blueprint && <div className="mt-7 border-t border-white/[.08] pt-6">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start"><div><div className="eyebrow mb-2">DIRECTOR'S TREATMENT</div><h3 className="text-2xl font-semibold tracking-tight">{blueprint.title}</h3><p className="mt-2 max-w-3xl text-sm leading-6 text-white/60">{blueprint.creative_concept}</p></div><button className="ghost-btn shrink-0 text-xs" onClick={copyBlueprint}>{copied ? <Check size={14} /> : <Copy size={14} />}{copied ? "Copied blueprint" : "Copy production JSON"}</button></div>
        <div className="mt-5 grid gap-3 md:grid-cols-3"><div className="rounded-xl border border-white/[.07] bg-black/20 p-4"><div className="eyebrow mb-2">AUDIENCE INSIGHT</div><p className="text-xs leading-5 text-white/65">{blueprint.audience_insight}</p></div><div className="rounded-xl border border-white/[.07] bg-black/20 p-4"><div className="eyebrow mb-2">VISUAL LANGUAGE</div><p className="text-xs leading-5 text-white/65">{blueprint.visual_language}</p></div><div className="rounded-xl border border-white/[.07] bg-black/20 p-4"><div className="eyebrow mb-2">CHARACTER BIBLE</div><p className="text-xs leading-5 text-white/65">{blueprint.character_bible}</p></div></div>
        <div className="mt-5 space-y-3">{blueprint.scenes.map(scene => <details key={scene.scene_number} className="group rounded-xl border border-white/[.08] bg-black/20 p-4" open={scene.scene_number === 1}><summary className="flex cursor-pointer list-none items-center justify-between gap-3"><div className="flex items-center gap-3"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-300/10 text-xs font-semibold text-emerald-200">0{scene.scene_number}</span><div><div className="text-sm font-semibold">{scene.beat}</div><div className="mt-1 text-[10px] text-white/35">{scene.duration_seconds}s · {scene.on_screen_text}</div></div></div><span className="text-xs text-white/30 group-open:rotate-180">⌄</span></summary><div className="mt-4 grid gap-4 border-t border-white/[.07] pt-4 md:grid-cols-2"><div className="md:col-span-2"><div className="eyebrow mb-2">VISUAL DESCRIPTION</div><p className="text-sm leading-6 text-white/70">{scene.visual_description}</p></div><div><div className="eyebrow mb-2">NARRATION</div><p className="text-xs leading-5 text-white/65">{scene.narration}</p></div><div><div className="eyebrow mb-2">CAMERA & MOVEMENT</div><p className="text-xs leading-5 text-white/65">{scene.camera_direction} {scene.movement}</p></div><div><div className="eyebrow mb-2">LIGHTING & SOUND</div><p className="text-xs leading-5 text-white/65">{scene.lighting} {scene.sound_design}</p></div><div><div className="eyebrow mb-2">TRANSITION & CONTINUITY</div><p className="text-xs leading-5 text-white/65">{scene.transition} {scene.continuity_notes}</p></div><div className="md:col-span-2"><div className="eyebrow mb-2">IMAGE GENERATION PROMPT</div><p className="rounded-lg bg-white/[.035] p-3 text-xs leading-5 text-white/60">{scene.image_prompt}</p></div></div></details>)}</div>
        <div className="mt-5 rounded-xl border border-emerald-200/15 bg-emerald-200/[.04] p-4">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div><div className="eyebrow mb-1">PRIVATE PRODUCTION</div><p className="text-xs leading-5 text-white/65">Submit this storyboard to GitHub Actions. A different text provider critiques the storyboard before image generation; Cloudflare generates the images. No public post is created.</p></div>
            <button className="primary-btn shrink-0" disabled={productionBusy} onClick={() => producePrivateReview(true)}>{productionBusy ? <LoaderCircle size={15} className="animate-spin" /> : <Clapperboard size={15} />}{productionBusy ? "Producing review..." : "Produce private review video"}</button>
          </div>
          <p className="mt-3 text-[10px] leading-4 text-white/40">AI-only scene imagery uses up to five Cloudflare image requests. The storyboard author provider is recorded so the critic must be different. The current workflow assembles the generated scenes with FFmpeg motion; Agnes AI video motion is deliberately disabled pending separate price and access verification. Human review is required before publishing.</p>
        </div>
      </div>}
    </section>
  );
}