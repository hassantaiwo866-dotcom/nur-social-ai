import { z } from "zod";

export const platforms = ["Instagram", "LinkedIn", "X"] as const;
export const contentRequestSchema = z.object({
  topic: z.string().trim().min(3).max(1200),
  goal: z.string().trim().min(3).max(300),
  audience: z.string().trim().max(300).default("Adults interested in focus, self-control and intentional growth"),
  platforms: z.array(z.enum(platforms)).min(1).max(3)
}).strict();

export const contentResponseSchema = z.object({
  posts: z.array(z.object({
    platform: z.enum(platforms),
    hook: z.string().min(3).max(240),
    body: z.string().min(10).max(1800),
    call_to_action: z.string().min(2).max(240),
    hashtags: z.array(z.string().regex(/^#[\\p{L}\\p{N}_]+$/u)).max(12)
  }).strict()).min(1).max(3)
}).strict();

export const imageRequestSchema = z.object({
  prompt: z.string().trim().min(8).max(1800),
  format: z.enum(["square", "portrait", "landscape"])
}).strict();

export function cleanText(value: string, maxLength: number): string {
  return value
    .replace(/[\\u0000-\\u0008\\u000B\\u000C\\u000E-\\u001F\\u007F]/g, "")
    .replace(/<\\/?(?:script|style|iframe|object|embed)[^>]*>/gi, "")
    .trim()
    .slice(0, maxLength);
}

export const directorRequestSchema = z.object({
  brief: z.string().trim().min(8).max(1800),
  audience: z.string().trim().max(300).default("Adults interested in focus, self-control and intentional growth"),
  duration: z.enum(["30", "45", "60"]).default("30")
}).strict();

const sceneSchema = z.object({
  scene_number: z.number().int().min(1).max(4),
  beat: z.enum(["HOOK / OPEN LOOP", "DEVELOPMENT", "RE-HOOK", "PAYOFF"]),
  duration_seconds: z.number().int().min(4).max(20),
  narration: z.string().min(8).max(500),
  on_screen_text: z.string().min(2).max(100),
  visual_description: z.string().min(20).max(1200),
  image_prompt: z.string().min(30).max(1800),
  camera_direction: z.string().min(8).max(500),
  movement: z.string().min(8).max(500),
  lighting: z.string().min(8).max(400),
  sound_design: z.string().min(4).max(400),
  transition: z.string().min(3).max(160),
  continuity_notes: z.string().min(8).max(500)
}).strict();

export const directorResponseSchema = z.object({
  title: z.string().min(3).max(100),
  creative_concept: z.string().min(20).max(600),
  audience_insight: z.string().min(15).max(400),
  visual_language: z.string().min(20).max(700),
  character_bible: z.string().min(20).max(800),
  story_arc: z.string().min(20).max(500),
  scenes: z.array(sceneSchema).length(4)
}).strict();
