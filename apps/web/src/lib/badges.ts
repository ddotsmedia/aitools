/**
 * Utility for rendering source badges
 * Can be used in both server and client components
 */

export type SourceBadgeTone = "sun" | "teal" | "neutral";

export interface SourceBadgeConfig {
  color: SourceBadgeTone;
  label: string;
}

export function getSourceBadgeConfig(source?: string): SourceBadgeConfig {
  const colors: Record<string, SourceBadgeTone> = {
    PRODUCT_HUNT: "sun",
    GITHUB_TRENDING: "neutral",
    HACKERNEWS: "neutral",
  };

  const labels: Record<string, string> = {
    PRODUCT_HUNT: "PH",
    GITHUB_TRENDING: "GitHub",
    HACKERNEWS: "HN",
    USER_SUBMITTED: "User",
  };

  const normalizedSource = source || "USER_SUBMITTED";

  return {
    color: colors[normalizedSource] || "neutral",
    label: labels[normalizedSource] || "User",
  };
}
