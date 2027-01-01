"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertCircle, ArrowRight, Eye, EyeOff, LockKeyhole } from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { validateLoginForm } from "@/features/auth/authSchema";
import { Button } from "@/shared/components/Button";
import { FormField, Input } from "@/shared/components/FormControls";
import { supabase } from "@/shared/lib/supabaseClient";

export default function LoginForm() {
  const router = useRouter();
  const { setAuthenticatedSession } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function validate() {
    const errors = validateLoginForm({ email, password });
    return errors.email ?? errors.password ?? "";
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const message = validate();
    if (message) {
      setError(message);
      return;
    }
    if (!supabase) {
      setError("Authentication is not configured.");
      return;
    }
    setLoading(true);
    try {
      const { data, error: authError } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (authError) throw authError;
      if (!data.user || !data.session) throw new Error("No active session returned.");
      setAuthenticatedSession(data.session);
      router.replace("/dashboard");
    } catch (err) {
      const detail =
        err instanceof Error && err.message ? ` (${err.message})` : "";
      setError(`Login failed. Check your email and password, then try again.${detail}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="glass-surface w-full max-w-md rounded-2xl border border-hairline p-6 shadow-card sm:p-8">
      <div className="mb-6 space-y-2">
        <span className="glass-secondary inline-flex items-center gap-2 rounded-full border border-hairline px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-secondary">
          <LockKeyhole className="h-3 w-3 text-accent-label" aria-hidden="true" />
          RE:Flow · Team PHOTON
        </span>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">
          Sign in to workspace
        </h1>
        <p className="text-xs leading-relaxed text-ink-secondary sm:text-sm">
          Authenticate to access your supply-chain graph, disruption simulator, and recovery planner.
        </p>
      </div>

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <FormField id="login-email" label="Work Email" required>
          <Input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="name@company.com"
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <FormField id="login-password" label="Password" required>
          <div className="relative">
            <Input
              id="login-password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Your password"
              className="rounded-lg py-2.5 pr-10 text-sm"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-ink-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </FormField>

        {error ? (
          <div
            role="alert"
            aria-live="polite"
            className="flex items-start gap-2 rounded-xl border border-status-danger-border bg-status-danger-bg px-3.5 py-2.5 text-xs text-status-danger"
          >
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </div>
        ) : null}

        <Button
          type="submit"
          variant="primary"
          size="md"
          loading={loading}
          className="mt-1 h-10 w-full rounded-xl text-xs font-semibold shadow-sm sm:text-sm"
        >
          {loading ? "Signing in…" : "Sign in"}
          {!loading ? <ArrowRight className="h-4 w-4" aria-hidden="true" /> : null}
        </Button>
      </form>

      <p className="mt-6 border-t border-hairline pt-4 text-center text-xs text-ink-secondary">
        Don&apos;t have an account?{" "}
        <Link
          href="/signup"
          className="font-semibold text-ink underline decoration-hairline-strong underline-offset-4 transition-colors hover:text-accent-label"
        >
          Create account
        </Link>
      </p>
    </section>
  );
}
