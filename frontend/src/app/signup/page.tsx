import type { Metadata } from 'next';
import SignupForm from '@/features/auth/SignupForm';

export const metadata: Metadata = {
  title: 'Sign Up | RE:Flow Supply Chain Intelligence',
  description: 'Create an account to access RE:Flow supply-chain decision support.',
};

export default function SignupPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-slate-950 px-4 py-12">
      <SignupForm />
    </main>
  );
}
