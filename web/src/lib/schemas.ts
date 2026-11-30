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