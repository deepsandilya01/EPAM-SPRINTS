"use client";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { supabase } from "@/shared/lib/supabaseClient";

export default function LoginForm() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function validate() {
    if (!email.trim() || !password) return "Email and password are required.";
    if (!/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(email.trim()))
      return "Enter a valid email address.";
    return "";
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    const message = validate();
    if (message) { setError(message); return; }
    if (!supabase) {
      setError("Authentication is not configured.");
      return;
    }
    setLoading(true);
    try {
      const { data, error: authError } = await supabase.auth.signInWithPassword({
        email: email.trim(), password
      });
      if (authError) throw authError;
      if (!data.user || !data.session) throw new Error("No active session returned.");
      router.replace("/dashboard"); // Change if the project uses another landing route.
      router.refresh();
    } catch {
      setError("Login failed. Check your email and password, then try again.");
    } finally {
      setLoading(false);
    }
  }

  return <section className="mx-auto w-full max-w-md rounded-xl border bg-white p-6 shadow-sm">
    <h1 className="text-2xl font-semibold">Sign in to RE:Flow</h1>
    <p className="mt-1 text-sm text-gray-600">Access your supply-chain workspace.</p>
    <form onSubmit={handleSubmit} className="mt-6 space-y-4">
      <div>
        <label htmlFor="login-email" className="mb-1 block text-sm font-medium">Work email</label>
        <input id="login-email" type="email" autoComplete="email" required value={email}
          onChange={e => setEmail(e.target.value)} className="w-full rounded-md border px-3 py-2"
          placeholder="name@company.com" />
      </div>
      <div>
        <label htmlFor="login-password" className="mb-1 block text-sm font-medium">Password</label>
        <input id="login-password" type="password" autoComplete="current-password" required
          value={password} onChange={e => setPassword(e.target.value)}
          className="w-full rounded-md border px-3 py-2" placeholder="Your password" />
      </div>
      {error && <p role="alert" aria-live="polite" className="rounded-md bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      <button type="submit" disabled={loading}
        className="w-full rounded-md bg-blue-700 px-4 py-2 font-medium text-white disabled:opacity-60">
        {loading ? "Signing in…" : "Login"}
      </button>
    </form>
    <p className="mt-4 text-center text-sm text-gray-600">
      Don&apos;t have an account? <a className="text-blue-700 underline" href="/signup">Sign up</a>
    </p>
  </section>;
}
