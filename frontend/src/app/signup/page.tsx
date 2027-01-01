import type { Metadata } from "next";

import { AuthShell } from "@/features/auth/AuthShell";
import SignupForm from "@/features/auth/SignupForm";

export const metadata: Metadata = {
  title: "Sign Up | RE:Flow Supply Chain Intelligence",
  description: "Create an account to access RE:Flow supply-chain decision support.",
};

export default function SignupPage() {
  return (
    <AuthShell mode="signup">
      <SignupForm />
    </AuthShell>
  );
}
