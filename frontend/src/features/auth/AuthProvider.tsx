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
  hasMinRole,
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
  canPlan: boolean;
  canAdmin: boolean;
  loading: boolean;
  isAuthEnabled: boolean;
  setAuthenticatedSession: (nextSession: Session | null) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const normalizedPath = normalizePathname(pathname);
  const isPublicPage = isPublicAuthPath(normalizedPath);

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
      let active = true;
      const client = supabase;
      if (!client) {
        router.replace("/");
        return;
      }
      void client.auth.getSession().then(({ data }) => {
        if (!active) return;
        if (data.session) {
          setSession(data.session);
        } else {
          router.replace("/");
        }
      });
      return () => {
        active = false;
      };
    }
    if (session && (normalizedPath === "/login" || normalizedPath === "/signup")) {
      router.replace("/dashboard");
    }
  }, [isPublicPage, loading, normalizedPath, router, session]);

  const setAuthenticatedSession = useCallback((nextSession: Session | null) => {
    setSession(nextSession);
    setLoading(false);
  }, []);

  const signOut = useCallback(async () => {
    if (!supabase) {
      return;
    }
    await supabase.auth.signOut();
    setSession(null);
    router.replace("/");
    router.refresh();
  }, [router]);

  const role = useMemo<AppRole>(
    () => getRoleFromAccessToken(session?.access_token),
    [session?.access_token]
  );

  const canPlan = !isSupabaseConfigured || hasMinRole(role, "planner");
  const canAdmin = !isSupabaseConfigured || hasMinRole(role, "admin");

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user: session?.user ?? null,
      role,
      canPlan,
      canAdmin,
      loading,
      isAuthEnabled: isSupabaseConfigured,
      setAuthenticatedSession,
      signOut,
    }),
    [canAdmin, canPlan, loading, role, session, setAuthenticatedSession, signOut]
  );

  const shouldBlockProtectedContent =
    isSupabaseConfigured && !isPublicPage && (loading || !session);

  return (
    <AuthContext.Provider value={value}>
      {shouldBlockProtectedContent ? (
        <div className="bg-page-gradient flex min-h-screen items-center justify-center px-4 text-sm text-ink-muted">
          {loading ? "Checking session…" : "Returning to public page…"}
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
