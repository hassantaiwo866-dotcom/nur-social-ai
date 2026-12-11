import { randomUUID } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";
import { directorResponseSchema } from "@/lib/schemas";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";

const REPOSITORY = "hassantaiwo866-dotcom/nur-social-ai";
const WORKFLOW = "studio-production.yml";
const API_ROOT = "https://api.github.com";

function githubHeaders() {
  const token = process.env.NUR_GITHUB_TOKEN?.trim();
  if (!token) throw new Error("Studio-to-GitHub connection is not configured. Add NUR_GITHUB_TOKEN to the server environment.");
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "Content-Type": "application/json"
  };
}

async function findRun(requestId: string) {
  const response = await fetch(
    `${API_ROOT}/repos/${REPOSITORY}/actions/workflows/${WORKFLOW}/runs?branch=development&per_page=30`,
    { headers: githubHeaders(), cache: "no-store", signal: AbortSignal.timeout(20_000) }
  );
  if (!response.ok) throw new Error("Could not read the Nūr production workflow status from GitHub.");
  const payload = await response.json() as { workflow_runs?: Array<{
    id: number; status: string; conclusion: string | null; html_url: string;
    display_title?: string; run_started_at?: string | null; updated_at?: string;
  }> };
  return (payload.workflow_runs ?? []).find(run => run.display_title?.endsWith(requestId)) ?? null;
}

export async function POST(request: NextRequest) {
  const limit = rateLimit(request, "production-dispatch", 3, 60 * 60 * 1000);
  if (!limit.allowed) return NextResponse.json({ error: "Production request limit reached. Try again later." }, { status: 429 });
  try {
    const body = await request.json() as { blueprint?: unknown; brief?: unknown; audience?: unknown; authorProvider?: unknown };
    let serialized = "";
    let campaignBrief = "";
    let authorProvider = "";
    if (body.blueprint !== undefined) {
      if (body.authorProvider !== "gemini" && body.authorProvider !== "groq") {
        return NextResponse.json({ error: "The storyboard author provider is required for independent review." }, { status: 400 });
      }
      authorProvider = body.authorProvider;
      const parsed = directorResponseSchema.safeParse(body.blueprint);
      if (!parsed.success) return NextResponse.json({ error: "The storyboard is invalid. Regenerate or review it before production." }, { status: 400 });
      serialized = JSON.stringify(parsed.data);
    } else {
      if (typeof body.brief !== "string" || body.brief.trim().length < 8 || body.brief.length > 1800) {
        return NextResponse.json({ error: "Provide a campaign brief of 8–1,800 characters." }, { status: 400 });
      }
      const audience = typeof body.audience === "string" ? body.audience.trim().slice(0, 300) : "";
      campaignBrief = `Audience: ${audience || "Adults interested in focus, self-control and intentional growth"}. Campaign brief: ${body.brief.trim()}`;
    }
    if (Buffer.byteLength(serialized || campaignBrief, "utf8") > 48_000) {
      return NextResponse.json({ error: "The production brief is too large to submit." }, { status: 413 });
    }
    const requestId = randomUUID();
    const response = await fetch(
      `${API_ROOT}/repos/${REPOSITORY}/actions/workflows/${WORKFLOW}/dispatches`,
      {
        method: "POST",
        headers: githubHeaders(),
        cache: "no-store",
        signal: AbortSignal.timeout(20_000),
        body: JSON.stringify({
          ref: "development",
          inputs: { studio_request_id: requestId, studio_storyboard_json: serialized, studio_campaign_brief: campaignBrief, studio_author_provider: authorProvider }
        })
      }
    );
    if (response.status !== 204 && response.status !== 200) {
      return NextResponse.json({ error: "GitHub rejected the private production request. Check the repository Actions permission and workflow availability." }, { status: 502 });
    }
    const dispatchData = response.status === 200 ? await response.json() as { workflow_run_id?: number } : {};
    return NextResponse.json({ requestId, runId: dispatchData.workflow_run_id, status: "queued", message: "Private production workflow queued. Nothing will be published." }, { status: 202 });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message || "Could not start private production." }, { status: 503 });
  }
}

export async function GET(request: NextRequest) {
  const statusLimit = rateLimit(request, "production-status", 240, 60 * 60 * 1000);
  if (!statusLimit.allowed) return NextResponse.json({ error: "Too many status checks. Try again shortly." }, { status: 429 });
  const requestId = request.nextUrl.searchParams.get("requestId") ?? "";
  if (!/^[0-9a-f-]{36}$/i.test(requestId)) {
    return NextResponse.json({ error: "A valid production request ID is required." }, { status: 400 });
  }
  try {
    const run = await findRun(requestId);
    if (!run) return NextResponse.json({ requestId, status: "queued", conclusion: null });
    return NextResponse.json({
      requestId,
      runId: run.id,
      status: run.status,
      conclusion: run.conclusion,
      url: run.html_url,
      updatedAt: run.updated_at
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message || "Could not retrieve production status." }, { status: 503 });
  }
}
