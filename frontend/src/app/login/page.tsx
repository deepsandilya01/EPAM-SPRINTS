import type { Metadata } from "next";

import { AuthShell } from "@/features/auth/AuthShell";
import LoginForm from "@/features/auth/LoginForm";

export const metadata: Metadata = {
  title: "Sign In | RE:Flow Supply Chain Intelligence",
  description: "Sign in to access your RE:Flow supply-chain workspace.",
};

export default function LoginPage() {
  return (
    <AuthShell mode="login">
      <LoginForm />
    </AuthShell>
  );
}
