'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { supabase } from '@/shared/lib/supabaseClient';
import {
  ALLOWED_JOB_TITLES,
  JobTitle,
  SignupFormValues,
  ValidationErrors,
  validateSignupForm,
} from './authSchema';

const INITIAL_VALUES: SignupFormValues = {
  full_name: '',
  email: '',
  password: '',
  confirm_password: '',
  organisation: '',
  job_title: '',
};

export default function SignupForm() {
  const [values, setValues] = useState<SignupFormValues>(INITIAL_VALUES);
  const [errors, setErrors] = useState<ValidationErrors<SignupFormValues>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSuccess, setIsSuccess] = useState(false);

  const handleChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>
  ) => {
    const { name, value } = e.target;
    setValues((prev) => ({
      ...prev,
      [name]: value,
    }));

    if (errors[name as keyof SignupFormValues]) {
      setErrors((prev) => ({
        ...prev,
        [name]: undefined,
      }));
    }
    if (serverError) {
      setServerError(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setServerError(null);

    const validationErrors = validateSignupForm(values);
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    if (!supabase) {
      setServerError(
        'Authentication service is not configured. Please check Supabase environment settings.'
      );
      return;
    }

    setIsSubmitting(true);

    try {
      // Note: 'role' is intentionally excluded from user_metadata per security rules.
      // New accounts default to 'viewer' on the backend/database trigger.
      const { error } = await supabase.auth.signUp({
        email: values.email.trim(),
        password: values.password,
        options: {
          data: {
            full_name: values.full_name.trim(),
            organisation: values.organisation.trim(),
            job_title: values.job_title as JobTitle,
          },
        },
      });

      if (error) {
        setServerError(error.message);
        return;
      }

      setIsSuccess(true);
      setValues(INITIAL_VALUES);
    } catch {
      setServerError('An unexpected error occurred during signup. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isSuccess) {
    return (
      <div className="w-full max-w-md rounded-xl border border-emerald-500/30 bg-slate-900/90 p-8 shadow-xl">
        <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
          ✓
        </div>
        <h2 className="text-xl font-semibold text-white">Verify your work email</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-300">
          Your RE:Flow account has been created with <span className="font-medium text-white">Viewer</span> access.
          Please check your inbox and click the verification link before signing in.
        </p>
        <div className="mt-6">
          <Link
            href="/login"
            className="inline-flex w-full justify-center rounded-lg bg-cyan-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-cyan-500"
          >
            Proceed to Login
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900/90 p-8 shadow-xl">
      <div className="mb-6">
        <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
          RE:Flow • Team Photon
        </p>
        <h1 className="mt-1 text-2xl font-bold text-white">Create your account</h1>
        <p className="mt-1 text-sm text-slate-400">
          Register to monitor supply-chain dependencies, disruptions, and recovery plans.
        </p>
      </div>

      {serverError && (
        <div
          role="alert"
          className="mb-4 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300"
        >
          {serverError}
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {/* Full Name */}
        <div>
          <label htmlFor="full_name" className="block text-sm font-medium text-slate-200">
            Full Name
          </label>
          <input
            id="full_name"
            name="full_name"
            type="text"
            autoComplete="name"
            placeholder="e.g., Kanak Alani"
            value={values.full_name}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
          {errors.full_name && (
            <p className="mt-1 text-xs text-rose-400">{errors.full_name}</p>
          )}
        </div>

        {/* Work Email */}
        <div>
          <label htmlFor="email" className="block text-sm font-medium text-slate-200">
            Work Email
          </label>
          <input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="name@company.com"
            value={values.email}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
          {errors.email && (
            <p className="mt-1 text-xs text-rose-400">{errors.email}</p>
          )}
        </div>

        {/* Organisation */}
        <div>
          <label htmlFor="organisation" className="block text-sm font-medium text-slate-200">
            Organisation
          </label>
          <input
            id="organisation"
            name="organisation"
            type="text"
            autoComplete="organization"
            placeholder="e.g., EPAM Supply Operations"
            value={values.organisation}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
          {errors.organisation && (
            <p className="mt-1 text-xs text-rose-400">{errors.organisation}</p>
          )}
        </div>

        {/* Job Title */}
        <div>
          <label htmlFor="job_title" className="block text-sm font-medium text-slate-200">
            Job Title
          </label>
          <select
            id="job_title"
            name="job_title"
            value={values.job_title}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          >
            <option value="">Select your operational role</option>
            {ALLOWED_JOB_TITLES.map((title) => (
              <option key={title} value={title}>
                {title}
              </option>
            ))}
          </select>
          {errors.job_title && (
            <p className="mt-1 text-xs text-rose-400">{errors.job_title}</p>
          )}
        </div>

        {/* Password */}
        <div>
          <label htmlFor="password" className="block text-sm font-medium text-slate-200">
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="new-password"
            placeholder="Min. 8 chars, 1 letter & 1 number"
            value={values.password}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
          {errors.password && (
            <p className="mt-1 text-xs text-rose-400">{errors.password}</p>
          )}
        </div>

        {/* Confirm Password */}
        <div>
          <label
            htmlFor="confirm_password"
            className="block text-sm font-medium text-slate-200"
          >
            Confirm Password
          </label>
          <input
            id="confirm_password"
            name="confirm_password"
            type="password"
            autoComplete="new-password"
            placeholder="Re-enter your password"
            value={values.confirm_password}
            onChange={handleChange}
            className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
          />
          {errors.confirm_password && (
            <p className="mt-1 text-xs text-rose-400">{errors.confirm_password}</p>
          )}
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          className="mt-2 w-full rounded-lg bg-cyan-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-cyan-500 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSubmitting ? 'Creating account...' : 'Create Account'}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-400">
        Already have an account?{' '}
        <Link href="/login" className="font-medium text-cyan-400 hover:text-cyan-300">
          Sign in
        </Link>
      </p>
    </div>
  );
}
