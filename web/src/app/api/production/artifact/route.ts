import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const maxDuration = 60;

const REPOSITORY = "hassantaiwo866-dotcom/nur-social-ai";
const WORKFLOW = "studio-production.yml";
const API_ROOT = "https://api.github.com";

function githubHeaders() {
  const token = process.env.NUR_GITHUB_TOKEN?.trim();
  if (!token) throw new Error("Studio-to-GitHub connection is not configured.");
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
  };
}

export async function GET(request: NextRequest) {
  const requestId = request.nextUrl.searchParams.get("requestId") ?? "";
  if (!/^[0-9a-f-]{36}$/i.test(requestId)) {
    return NextResponse.json({ error: "A valid production request ID is required." }, { status: 400 });
  }
  try {
    const headers = githubHeaders();
    const runsResponse = await fetch(
      `${API_ROOT}/repos/${REPOSITORY}/actions/workflows/${WORKFLOW}/runs?branch=development&per_page=30`,
      { headers, cache: "no-store", signal: AbortSignal.timeout(20_000) }
    );
    if (!runsResponse.ok) throw new Error("Could not find the production run.");
    const runs = await runsResponse.json() as { workflow_runs?: Array<{ id: number; conclusion: string | null; display_title?: string }> };
    const run = (runs.workflow_runs ?? []).find(item => item.display_title?.endsWith(requestId));
    if (!run || run.conclusion !== "success") {
      return NextResponse.json({ error: "The private review package is not ready. Check the production run status." }, { status: 409 });
    }
    const artifactsResponse = await fetch(
      `${API_ROOT}/repos/${REPOSITORY}/actions/runs/${run.id}/artifacts`,
      { headers, cache: "no-store", signal: AbortSignal.timeout(20_000) }
    );
    if (!artifactsResponse.ok) throw new Error("Could not list production artifacts.");
    const payload = await artifactsResponse.json() as { artifacts?: Array<{ name: string; expired: boolean; archive_download_url: string }> };
    const artifact = (payload.artifacts ?? []).find(item =>
      item.name === `nur-studio-production-${requestId}` && !item.expired
    );
    if (!artifact) return NextResponse.json({ error: "The production artifact is missing or has expired." }, { status: 404 });
    const archive = await fetch(artifact.archive_download_url, {
      headers, cache: "no-store", signal: AbortSignal.timeout(55_000)
    });
    if (!archive.ok || !archive.body) throw new Error("GitHub could not provide the production archive.");
    return new Response(archive.body, {
      headers: {
        "Content-Type": "application/zip",
        "Content-Disposition": `attachment; filename="nur-studio-review-${requestId}.zip"`,
        "Cache-Control": "private, no-store"
      }
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    return NextResponse.json({ error: message || "Could not download the review package." }, { status: 503 });
  }
}
