"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import type { Session, User } from "@supabase/supabase-js";

import {
  getRoleFromAccessToken,
  isSupabaseConfigured,
  supabase,
  type AppRole,
} from "@/shared/lib/supabaseClient";

const PUBLIC_PATHS = new Set(["/", "/privacy", "/login", "/signup"]);

export function normalizePathname(pathname: string | null | undefined): string {
  if (!pathname || pathname === "/") {
    return "/";
  }
  return pathname.replace(/\/+$/, "") || "/";
}

export function isPublicAuthPath(pathname: string | null | undefined): boolean {
  return PUBLIC_PATHS.has(normalizePathname(pathname));
}

export interface AuthContextValue {
  session: Session | null;
  user: User | null;
  role: AppRole;
  loading: boolean;
  isAuthEnabled: boolean;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const isPublicPage = isPublicAuthPath(pathname);

  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState<boolean>(isSupabaseConfigured);

  useEffect(() => {
    const client = supabase;
    if (!client) {
      setSession(null);
      setLoading(false);
      return;
    }

    let active = true;

    void client.auth
      .getSession()
      .then(({ data }) => {
        if (!active) return;
        setSession(data.session ?? null);
        setLoading(false);
      })
      .catch(() => {
        if (!active) return;
        setSession(null);
        setLoading(false);
      });

    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((_event, nextSession) => {
      if (!active) return;
      setSession(nextSession ?? null);
      setLoading(false);
    });

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!isSupabaseConfigured || loading) {
      return;
    }
    if (!session && !isPublicPage) {
      router.replace("/login");
    }
  }, [isPublicPage, loading, router, session]);

  const signOut = useCallback(async () => {
    if (!supabase) {
      return;
    }
    await supabase.auth.signOut();
    setSession(null);
    router.replace("/login");
  }, [router]);

  const role = useMemo<AppRole>(
    () => getRoleFromAccessToken(session?.access_token),
    [session?.access_token]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user: session?.user ?? null,
      role,
      loading,
      isAuthEnabled: isSupabaseConfigured,
      signOut,
    }),
    [loading, role, session, signOut]
  );

  const shouldBlockProtectedContent =
    isSupabaseConfigured && !isPublicPage && (loading || !session);

  return (
    <AuthContext.Provider value={value}>
      {shouldBlockProtectedContent ? (
        <div className="flex min-h-screen items-center justify-center bg-canvas px-4 text-sm text-ink-muted">
          {loading ? "Checking session…" : "Redirecting to sign in…"}
        </div>
      ) : (
        children
      )}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
