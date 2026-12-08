"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUpRight, Check, Copy, Download, Image as ImageIcon, Layers3, LoaderCircle, MessageSquareText, Sparkles, WandSparkles } from "lucide-react";
import CreativeDirector from "@/components/creative-director";

type Platform = "Instagram" | "LinkedIn" | "X";
type Post = { platform: Platform; hook: string; body: string; call_to_action: string; hashtags: string[] };
type Format = "square" | "portrait" | "landscape";

const platformDescriptions: Record<Platform, string> = {
  Instagram: "Visual-first · conversational",
  LinkedIn: "Insight-led · professional",
  X: "Concise · direct"
};
const formatLabels: Record<Format, string> = { square: "1:1 Square", portrait: "9:16 Story / Reel", landscape: "16:9 Landscape" };

export default function Studio() {
  const [topic, setTopic] = useState("");
  const [goal, setGoal] = useState("Build brand awareness and meaningful engagement");
  const [audience, setAudience] = useState("Adults interested in focus, self-control and intentional growth");
  const [platforms, setPlatforms] = useState<Platform[]>(["Instagram", "LinkedIn", "X"]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [copyBusy, setCopyBusy] = useState(false);
  const [visualBrief, setVisualBrief] = useState("");
  const [format, setFormat] = useState<Format>("portrait");
  const [image, setImage] = useState("");
  const [imageBusy, setImageBusy] = useState(false);
  const [headline, setHeadline] = useState("Build the person you want to become.");
  const [subline, setSubline] = useState("Small choices. Meaningful change.");
  const [error, setError] = useState("");
  const [productionBrief, setProductionBrief] = useState("");
  const [productionRequestId, setProductionRequestId] = useState("");
  const [productionStatus, setProductionStatus] = useState<{ status: string; conclusion?: string | null; url?: string; error?: string } | null>(null);
  const [productionBusy, setProductionBusy] = useState(false);
  const [downloadBusy, setDownloadBusy] = useState(false);
  const [copied, setCopied] = useState("");
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const aspectClass = useMemo(() => format === "square" ? "aspect-square" : format === "landscape" ? "aspect-video" : "aspect-[9/16]", [format]);

  function togglePlatform(platform: Platform) {
    setPlatforms(current => current.includes(platform) ? current.filter(item => item !== platform) : [...current, platform]);
  }

  async function generateCopy() {
    setError("");
    setCopyBusy(true);
    try {
      const response = await fetch("/api/content", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, goal, audience, platforms })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not generate copy.");
      setPosts(data.posts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Content generation failed.");
    } finally { setCopyBusy(false); }
  }

  async function generateImage() {
    setError("");
    setImageBusy(true);
    try {
      const response = await fetch("/api/image", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: visualBrief, format })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not generate the visual.");
      setImage(data.image);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Image generation failed.");
    } finally { setImageBusy(false); }
  }

  useEffect(() => {
    if (!productionRequestId || !productionStatus || ["completed", "cancelled", "failure", "timed_out", "action_required"].includes(productionStatus.status)) return;
    let cancelled = false;
    let timer: number | undefined;
    const poll = async () => {
      try {
        const response = await fetch(`/api/production?requestId=${encodeURIComponent(productionRequestId)}`, { cache: "no-store" });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Could not check production status.");
        if (!cancelled) setProductionStatus(data);
      } catch (err) {
        if (!cancelled) setProductionStatus(current => current ? { ...current, error: err instanceof Error ? err.message : "Status check failed." } : current);
      }
      if (!cancelled) timer = window.setTimeout(poll, 20_000);
    };
    timer = window.setTimeout(poll, 2500);
    return () => { cancelled = true; if (timer !== undefined) window.clearTimeout(timer); };
  }, [productionRequestId, productionStatus?.status]);

  async function startPrivateProduction() {
    setError("");
    setProductionBusy(true);
    setProductionStatus(null);
    setProductionRequestId("");
    try {
      const response = await fetch("/api/production", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ brief: productionBrief, audience })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not start private production.");
      setProductionRequestId(data.requestId);
      setProductionStatus({ status: data.status || "queued" });
    } catch (err) {
      setProductionStatus({ status: "failed", error: err instanceof Error ? err.message : "Production dispatch failed." });
    } finally { setProductionBusy(false); }
  }

  async function downloadProductionArtifact() {
    if (!productionRequestId) return;
    setDownloadBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/production/artifact?requestId=${encodeURIComponent(productionRequestId)}`, { cache: "no-store" });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || "Could not download the private review package.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `nur-studio-review-${productionRequestId}.zip`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Artifact download failed.");
    } finally { setDownloadBusy(false); }
  }

  async function copyText(value: string, id: string) {
    await navigator.clipboard.writeText(value);
    setCopied(id);
    window.setTimeout(() => setCopied(""), 1800);
  }

  async function exportImage() {
    if (!image) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dimensions = format === "square" ? [1080, 1080] : format === "landscape" ? [1920, 1080] : [1080, 1920];
    canvas.width = dimensions[0]; canvas.height = dimensions[1];
    const context = canvas.getContext("2d");
    if (!context) return;
    const source = new window.Image();
    source.crossOrigin = "anonymous";
    source.src = image;
    await new Promise<void>((resolve, reject) => { source.onload = () => resolve(); source.onerror = () => reject(new Error("Could not load generated image.")); });
    const scale = Math.max(canvas.width / source.width, canvas.height / source.height);
    const width = source.width * scale, height = source.height * scale;
    context.drawImage(source, (canvas.width - width) / 2, (canvas.height - height) / 2, width, height);
    const gradient = context.createLinearGradient(0, 0, 0, canvas.height);
    gradient.addColorStop(0, "rgba(4,15,10,.04)");
    gradient.addColorStop(.58, "rgba(4,15,10,.04)");
    gradient.addColorStop(1, "rgba(4,15,10,.76)");
    context.fillStyle = gradient; context.fillRect(0, 0, canvas.width, canvas.height);
    const scaleFactor = canvas.width / 1080;
    context.fillStyle = "#F5F0E1";
    context.font = `700 ${Math.round(27 * scaleFactor)}px Arial`;
    context.fillText("Nūr", 66 * scaleFactor, 95 * scaleFactor);
    context.fillStyle = "#D4AF37"; context.fillRect(66 * scaleFactor, 120 * scaleFactor, 70 * scaleFactor, 4 * scaleFactor);
    const titleSize = Math.round((headline.length > 42 ? 42 : 54) * scaleFactor);
    context.font = `700 ${titleSize}px Arial`;
    context.textBaseline = "alphabetic";
    const maxWidth = canvas.width - 132 * scaleFactor;
    const words = headline.trim().split(/\\s+/);
    const lines: string[] = []; let line = "";
    for (const word of words) {
      const candidate = line ? `${line} ${word}` : word;
      if (context.measureText(candidate).width > maxWidth && line) { lines.push(line); line = word; } else line = candidate;
    }
    if (line) lines.push(line);
    const lineHeight = titleSize * 1.15;
    const startY = canvas.height - (lines.length + (subline ? 2 : 1)) * lineHeight - 100 * scaleFactor;
    lines.slice(0, 4).forEach((text, index) => context.fillText(text, 66 * scaleFactor, startY + index * lineHeight));
    if (subline) { context.font = `400 ${Math.round(23 * scaleFactor)}px Arial`; context.fillStyle = "rgba(245,240,225,.86)"; context.fillText(subline.slice(0, 100), 66 * scaleFactor, startY + lines.slice(0, 4).length * lineHeight + 42 * scaleFactor, maxWidth); }
    const link = document.createElement("a");
    link.download = `nur-social-${format}-1080.png`;
    link.href = canvas.toDataURL("image/png");
    link.click();
  }

  return (
    <main className="min-h-screen">
      <header className="border-b border-white/[.07]">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between px-5 py-5 lg:px-10">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-300/20 bg-emerald-400/10 text-xl font-semibold text-emerald-200">N</div>
            <div><div className="text-[15px] font-semibold tracking-wide">Nūr <span className="font-normal text-white/45">Studio</span></div><div className="text-[10px] tracking-[.18em] text-white/35">AI MEDIA WORKSPACE</div></div>
          </div>
          <div className="hidden items-center gap-2 rounded-full border border-emerald-300/15 bg-emerald-300/[.06] px-3 py-2 text-[11px] text-emerald-200 sm:flex"><span className="h-1.5 w-1.5 rounded-full bg-emerald-300" /> PRIVATE WORKSPACE</div>
          <a href="https://github.com/hassantaiwo866-dotcom/nur-social-ai" target="_blank" rel="noreferrer" className="text-xs text-white/45 transition hover:text-white">Engine status <ArrowUpRight size={14} className="ml-1 inline" /></a>
        </div>
      </header>

      <div className="mx-auto max-w-[1440px] px-5 pb-16 pt-10 lg:px-10 lg:pt-14">
        <div className="mb-10 flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div><div className="eyebrow mb-3">CREATIVE PRODUCTION · 01</div><h1 className="max-w-3xl text-3xl font-semibold tracking-[-.045em] sm:text-5xl">Make every idea <span className="text-emerald-300">worth seeing.</span></h1><p className="mt-3 max-w-2xl text-sm leading-6 text-white/48">Create platform-native campaigns and original visual assets with Nūr’s brand direction built in.</p></div>
          <div className="flex items-center gap-2 text-xs text-white/35"><Layers3 size={15} /> Copy studio <span className="text-white/15">/</span> Visual studio</div>
        </div>

        {error && <div role="alert" className="mb-6 rounded-xl border border-red-400/20 bg-red-400/[.07] px-4 py-3 text-sm text-red-200">{error}</div>}

        <div className="grid gap-6 xl:grid-cols-[.92fr_1.08fr]">
          <section className="panel rounded-2xl p-5 sm:p-7">
            <div className="mb-6 flex items-center justify-between"><div className="flex items-center gap-3"><div className="rounded-xl bg-emerald-300/10 p-2.5 text-emerald-200"><MessageSquareText size={19} /></div><div><h2 className="font-semibold">Campaign brief</h2><p className="mt-0.5 text-xs text-white/40">Start with the message, not the format.</p></div></div><span className="eyebrow">AI COPY</span></div>
            <label className="mb-2 block text-xs font-medium text-white/70">What are we communicating?</label>
            <textarea className="field min-h-32 resize-y text-sm leading-6" maxLength={1200} value={topic} onChange={event => setTopic(event.target.value)} placeholder="e.g. Why protecting your attention is the first step towards meaningful progress..." />
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div><label className="mb-2 block text-xs font-medium text-white/70">Campaign objective</label><input className="field text-sm" maxLength={300} value={goal} onChange={event => setGoal(event.target.value)} /></div>
              <div><label className="mb-2 block text-xs font-medium text-white/70">Target audience</label><input className="field text-sm" maxLength={300} value={audience} onChange={event => setAudience(event.target.value)} /></div>
            </div>
            <div className="mt-6"><div className="mb-3 text-xs font-medium text-white/70">Create for</div><div className="grid gap-2 sm:grid-cols-3">{(["Instagram", "LinkedIn", "X"] as Platform[]).map(platform => <button key={platform} onClick={() => togglePlatform(platform)} className={`rounded-xl border px-3 py-3 text-left transition ${platforms.includes(platform) ? "border-emerald-300/40 bg-emerald-300/[.09]" : "border-white/[.08] bg-white/[.02] hover:bg-white/[.05]"}`}><div className="flex items-center justify-between text-sm font-medium">{platform}{platforms.includes(platform) && <Check size={14} className="text-emerald-300" />}</div><div className="mt-1 text-[10px] text-white/35">{platformDescriptions[platform]}</div></button>)}</div></div>
            <button className="primary-btn mt-7 w-full" disabled={copyBusy || topic.trim().length < 3 || platforms.length === 0} onClick={generateCopy}>{copyBusy ? <LoaderCircle size={16} className="animate-spin" /> : <Sparkles size={16} />}{copyBusy ? "Writing campaign..." : "Generate campaign copy"}</button>
            <p className="mt-3 text-center text-[10px] text-white/30">AI-generated drafts · review before publishing</p>
          </section>

          <section className="panel rounded-2xl p-5 sm:p-7">
            <div className="mb-6 flex items-center justify-between"><div className="flex items-center gap-3"><div className="rounded-xl bg-amber-200/10 p-2.5 text-amber-100"><ImageIcon size={19} /></div><div><h2 className="font-semibold">Visual direction</h2><p className="mt-0.5 text-xs text-white/40">Original image generation with clean brand overlays.</p></div></div><span className="eyebrow">AI VISUALS</span></div>
            <label className="mb-2 block text-xs font-medium text-white/70">Describe the visual</label>
            <textarea className="field min-h-28 resize-y text-sm leading-6" maxLength={1800} value={visualBrief} onChange={event => setVisualBrief(event.target.value)} placeholder="A cinematic, natural-light photograph of a young professional stepping away from a crowded desk into a calm, sunlit workspace. Strong depth, thoughtful composition..." />
            <div className="mt-5"><div className="mb-3 text-xs font-medium text-white/70">Social format</div><div className="grid grid-cols-3 gap-2">{(Object.keys(formatLabels) as Format[]).map(item => <button key={item} onClick={() => setFormat(item)} className={`rounded-xl border px-2 py-3 text-xs transition ${format === item ? "border-emerald-300/40 bg-emerald-300/[.09] text-emerald-100" : "border-white/[.08] text-white/50 hover:bg-white/[.04]"}`}>{formatLabels[item]}</button>)}</div></div>
            <div className="mt-5 grid gap-3 sm:grid-cols-2"><div><label className="mb-2 block text-xs text-white/55">Headline overlay</label><input className="field text-sm" maxLength={100} value={headline} onChange={event => setHeadline(event.target.value)} /></div><div><label className="mb-2 block text-xs text-white/55">Supporting line</label><input className="field text-sm" maxLength={100} value={subline} onChange={event => setSubline(event.target.value)} /></div></div>
            <button className="primary-btn mt-6 w-full" disabled={imageBusy || visualBrief.trim().length < 8} onClick={generateImage}>{imageBusy ? <LoaderCircle size={16} className="animate-spin" /> : <WandSparkles size={16} />}{imageBusy ? "Creating original visual..." : "Generate AI visual"}</button>
            <p className="mt-3 text-center text-[10px] text-white/30">Cloudflare Workers AI · FLUX.2 Klein 4B · no embedded text</p>
          </section>
        </div>

        <CreativeDirector />

        <section className="panel mt-10 rounded-2xl p-5 sm:p-7" aria-labelledby="private-production-heading">
          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
            <div>
              <div className="eyebrow mb-2">CONNECTED AI · PRIVATE REVIEW</div>
              <h2 id="private-production-heading" className="text-xl font-semibold">Private production run</h2>
              <p className="mt-2 max-w-2xl text-sm leading-6 text-white/45">Send a campaign brief to the connected GitHub Actions engine. Gemini/Groq and Cloudflare credentials stay in repository secrets. Nothing is published automatically.</p>
            </div>
            <span className="shrink-0 rounded-full border border-emerald-300/20 bg-emerald-300/[.06] px-3 py-2 text-[10px] tracking-wide text-emerald-200">PRIVATE · 7-DAY ARTIFACT</span>
          </div>
          <label htmlFor="production-brief" className="mb-2 mt-6 block text-xs font-medium text-white/70">Production campaign brief</label>
          <textarea id="production-brief" className="field min-h-32 resize-y text-sm leading-6" maxLength={1800} value={productionBrief} onChange={event => setProductionBrief(event.target.value)} placeholder="Describe the campaign message, creative direction, key scenes, mood, brand requirements and call to action. Be specific; the connected AI engine will turn this into a production plan." />
          <div className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-[11px] leading-5 text-white/35">Audience is taken from the campaign audience field above. One run may use up to five AI-generated images.</p>
            <button className="primary-btn shrink-0" disabled={productionBusy || productionBrief.trim().length < 8 || (productionStatus !== null && !["completed", "failure", "cancelled", "timed_out", "action_required", "failed"].includes(productionStatus.status))} onClick={startPrivateProduction}>
              {productionBusy ? <LoaderCircle size={16} className="animate-spin" /> : <Sparkles size={16} />}
              {productionBusy ? "Submitting private run..." : "Start private production"}
            </button>
          </div>
          {productionStatus && <div className="mt-6 rounded-xl border border-white/[.08] bg-black/20 p-4" aria-live="polite">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="text-sm font-medium text-white">Production status</div>
                <div className="mt-1 text-xs capitalize text-emerald-200">{productionStatus.status.replaceAll("_", " ")}{productionStatus.conclusion ? ` · ${productionStatus.conclusion}` : ""}</div>
              </div>
              {productionStatus.url && <a className="text-xs text-emerald-200 underline underline-offset-4" href={productionStatus.url} target="_blank" rel="noreferrer">Open GitHub run <ArrowUpRight size={12} className="inline" /></a>}
            </div>
            {productionStatus.error && <p className="mt-3 text-xs text-red-200">{productionStatus.error}</p>}
            {productionStatus.status === "completed" && productionStatus.conclusion === "success" && <div className="mt-4">
              <p className="mb-3 text-xs leading-5 text-white/55">The workflow completed. Download the private ZIP and inspect the MP4, poster and production manifest before approving anything for publication.</p>
              <button className="primary-btn" disabled={downloadBusy} onClick={downloadProductionArtifact}>{downloadBusy ? <LoaderCircle size={15} className="animate-spin" /> : <Download size={15} />}{downloadBusy ? "Preparing download..." : "Download private review package"}</button>
            </div>}
            {productionStatus.status === "completed" && productionStatus.conclusion && productionStatus.conclusion !== "success" && <p className="mt-3 text-xs leading-5 text-red-200">The production run did not succeed. Open the GitHub run for its step-level logs. No review package will be offered as a successful output.</p>}
          </div>}
        </section>


        {posts.length > 0 && <section className="mt-10"><div className="mb-4 flex items-end justify-between"><div><div className="eyebrow mb-2">CAMPAIGN OUTPUT</div><h2 className="text-2xl font-semibold tracking-tight">Platform-ready copy</h2></div><span className="text-xs text-white/35">{posts.length} platform drafts</span></div><div className="grid gap-4 lg:grid-cols-3">{posts.map(post => <article key={post.platform} className="panel rounded-2xl p-5"><div className="mb-4 flex items-center justify-between"><span className="text-sm font-semibold">{post.platform}</span><button className="ghost-btn text-xs" onClick={() => copyText(`${post.hook}\n\n${post.body}\n\n${post.call_to_action}\n\n${post.hashtags.join(" ")}`, post.platform)}>{copied === post.platform ? <Check size={13} /> : <Copy size={13} />}{copied === post.platform ? "Copied" : "Copy post"}</button></div><h3 className="text-base font-semibold leading-6 text-emerald-100">{post.hook}</h3><p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-white/65">{post.body}</p><p className="mt-4 text-sm font-semibold text-white">{post.call_to_action}</p><div className="mt-4 flex flex-wrap gap-1.5">{post.hashtags.map(tag => <span key={tag} className="rounded-md bg-emerald-300/[.07] px-2 py-1 text-[10px] text-emerald-200/80">{tag}</span>)}</div></article>)}</div></section>}

        {image && <section className="mt-10"><div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-end"><div><div className="eyebrow mb-2">VISUAL OUTPUT</div><h2 className="text-2xl font-semibold tracking-tight">Your campaign visual</h2><p className="mt-1 text-xs text-white/40">Preview is cropped to the selected platform ratio. Export renders exact pixel dimensions.</p></div><button className="primary-btn" onClick={exportImage}><Download size={16} /> Export 1080px PNG</button></div><div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_280px]"><div className="panel flex min-h-80 items-center justify-center rounded-2xl p-5"><div className={`relative w-full max-w-[440px] overflow-hidden rounded-xl bg-black shadow-2xl ${aspectClass}`}><img src={image} alt="AI-generated Nūr campaign visual" className="absolute inset-0 h-full w-full object-cover" /><div className="absolute inset-0 bg-gradient-to-b from-black/10 via-transparent to-[#04100a]/80" /><div className="absolute left-[8%] top-[7%]"><div className="text-lg font-semibold text-[#F5F0E1]">Nūr</div><div className="mt-2 h-[3px] w-12 bg-[#D4AF37]" /></div><div className="absolute bottom-[9%] left-[8%] right-[8%]"><h3 className="text-balance text-2xl font-bold leading-[1.12] text-[#F5F0E1] sm:text-3xl">{headline}</h3>{subline && <p className="mt-3 text-sm text-white/85">{subline}</p>}</div></div></div><aside className="panel rounded-2xl p-5"><div className="mb-4 text-sm font-semibold">Export settings</div><div className="space-y-3 text-xs"><div className="flex justify-between text-white/45"><span>Format</span><span className="text-white/80">{formatLabels[format]}</span></div><div className="flex justify-between text-white/45"><span>Dimensions</span><span className="text-white/80">{format === "square" ? "1080 × 1080" : format === "portrait" ? "1080 × 1920" : "1920 × 1080"}</span></div><div className="flex justify-between text-white/45"><span>File type</span><span className="text-white/80">PNG</span></div><div className="flex justify-between text-white/45"><span>Brand overlay</span><span className="text-emerald-200">Editable</span></div></div><button className="primary-btn mt-6 w-full" onClick={exportImage}><Download size={15} /> Download artwork</button></aside></div></section>}

        <canvas ref={canvasRef} className="hidden" />
        <footer className="mt-16 flex flex-col justify-between gap-3 border-t border-white/[.07] pt-6 text-[10px] text-white/30 sm:flex-row"><span>Nūr Studio · Build the person you want to become.</span><span>AI drafts require human review · No automatic publishing</span></footer>
      </div>
    </main>
  );
}