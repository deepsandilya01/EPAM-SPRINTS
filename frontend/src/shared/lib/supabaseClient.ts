import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export type AppRole = "viewer" | "planner" | "admin";

export const ROLE_HIERARCHY: Record<AppRole, number> = {
  viewer: 1,
  planner: 2,
  admin: 3,
};

export function hasMinRole(userRole: AppRole, requiredRole: AppRole): boolean {
  return ROLE_HIERARCHY[userRole] >= ROLE_HIERARCHY[requiredRole];
}

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL?.trim() || "";
const supabasePublishableKey =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY?.trim() || "";

export const isSupabaseConfigured = Boolean(supabaseUrl && supabasePublishableKey);

export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(supabaseUrl, supabasePublishableKey)
  : null;

function decodeBase64Url(segment: string): string | null {
  try {
    const normalized = segment.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(Math.ceil(normalized.length / 4) * 4, "=");
    if (typeof window !== "undefined" && typeof window.atob === "function") {
      const binary = window.atob(padded);
      const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
      return new TextDecoder().decode(bytes);
    }
    return null;
  } catch {
    return null;
  }
}

export function getRoleFromAccessToken(accessToken: string | null | undefined): AppRole {
  if (!accessToken) {
    return "viewer";
  }
  const parts = accessToken.split(".");
  if (parts.length !== 3 || !parts[1]) {
    return "viewer";
  }
  const decoded = decodeBase64Url(parts[1]);
  if (!decoded) {
    return "viewer";
  }
  try {
    const payload = JSON.parse(decoded) as { user_role?: unknown };
    if (payload.user_role === "admin" || payload.user_role === "planner") {
      return payload.user_role;
    }
  } catch {
    return "viewer";
  }
  return "viewer";
}
