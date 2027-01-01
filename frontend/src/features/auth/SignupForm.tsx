"use client";

import React, { useState } from "react";
import Link from "next/link";
import { AlertCircle, ArrowRight, CheckCircle2, UserPlus } from "lucide-react";

import { Button, buttonClasses } from "@/shared/components/Button";
import { FormField, Input, Select } from "@/shared/components/FormControls";
import { supabase } from "@/shared/lib/supabaseClient";

import {
  ALLOWED_JOB_TITLES,
  JobTitle,
  SignupFormValues,
  ValidationErrors,
  validateSignupForm,
} from "./authSchema";

const INITIAL_VALUES: SignupFormValues = {
  full_name: "",
  email: "",
  password: "",
  confirm_password: "",
  organisation: "",
  job_title: "",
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
        "Authentication service is not configured. Please check Supabase environment settings."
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
      setServerError("An unexpected error occurred during signup. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isSuccess) {
    return (
      <section className="glass-surface w-full max-w-md rounded-2xl border border-status-feasible-border p-6 shadow-card sm:p-8">
        <div className="mb-4 inline-flex h-10 w-10 items-center justify-center rounded-xl border border-status-feasible-border bg-status-feasible-bg text-status-feasible">
          <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
        </div>
        <h1 className="font-display text-xl font-semibold tracking-tight text-ink">
          Verify your work email
        </h1>
        <p className="mt-2 text-xs leading-relaxed text-ink-secondary sm:text-sm">
          Your RE:Flow account has been created with{" "}
          <span className="font-semibold text-ink">Viewer</span> access. Please check your
          inbox and click the verification link before signing in.
        </p>
        <div className="mt-6">
          <Link
            href="/login"
            className={buttonClasses({
              variant: "primary",
              size: "md",
              className: "h-10 w-full rounded-xl text-xs font-semibold shadow-sm sm:text-sm",
            })}
          >
            Proceed to Sign in
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </section>
    );
  }

  return (
    <section className="glass-surface w-full max-w-md rounded-2xl border border-hairline p-6 shadow-card sm:p-8">
      <div className="mb-6 space-y-2">
        <span className="glass-secondary inline-flex items-center gap-2 rounded-full border border-hairline px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-secondary">
          <UserPlus className="h-3 w-3 text-accent-label" aria-hidden="true" />
          RE:Flow · Team PHOTON
        </span>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">
          Create your account
        </h1>
        <p className="text-xs leading-relaxed text-ink-secondary sm:text-sm">
          Register to monitor supply-chain dependencies, disruptions, and recovery plans.
        </p>
      </div>

      {serverError ? (
        <div
          role="alert"
          aria-live="polite"
          className="mb-4 flex items-start gap-2 rounded-xl border border-status-danger-border bg-status-danger-bg px-3.5 py-2.5 text-xs text-status-danger"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{serverError}</span>
        </div>
      ) : null}

      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <FormField id="full_name" label="Full Name" required error={errors.full_name}>
          <Input
            id="full_name"
            name="full_name"
            type="text"
            autoComplete="name"
            placeholder="e.g., Kanak Alani"
            value={values.full_name}
            onChange={handleChange}
            hasError={Boolean(errors.full_name)}
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <FormField id="email" label="Work Email" required error={errors.email}>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            placeholder="name@company.com"
            value={values.email}
            onChange={handleChange}
            hasError={Boolean(errors.email)}
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <FormField id="organisation" label="Organisation" required error={errors.organisation}>
          <Input
            id="organisation"
            name="organisation"
            type="text"
            autoComplete="organization"
            placeholder="e.g., EPAM Supply Operations"
            value={values.organisation}
            onChange={handleChange}
            hasError={Boolean(errors.organisation)}
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <FormField id="job_title" label="Job Title" required error={errors.job_title}>
          <Select
            id="job_title"
            name="job_title"
            value={values.job_title}
            onChange={handleChange}
            hasError={Boolean(errors.job_title)}
            className="rounded-lg py-2.5 text-sm"
          >
            <option value="">Select your operational role</option>
            {ALLOWED_JOB_TITLES.map((title) => (
              <option key={title} value={title}>
                {title}
              </option>
            ))}
          </Select>
        </FormField>

        <FormField id="password" label="Password" required error={errors.password}>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="new-password"
            placeholder="Min. 8 chars, 1 letter & 1 number"
            value={values.password}
            onChange={handleChange}
            hasError={Boolean(errors.password)}
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <FormField
          id="confirm_password"
          label="Confirm Password"
          required
          error={errors.confirm_password}
        >
          <Input
            id="confirm_password"
            name="confirm_password"
            type="password"
            autoComplete="new-password"
            placeholder="Re-enter your password"
            value={values.confirm_password}
            onChange={handleChange}
            hasError={Boolean(errors.confirm_password)}
            className="rounded-lg py-2.5 text-sm"
          />
        </FormField>

        <Button
          type="submit"
          variant="primary"
          size="md"
          loading={isSubmitting}
          className="mt-2 h-10 w-full rounded-xl text-xs font-semibold shadow-sm sm:text-sm"
        >
          {isSubmitting ? "Creating account…" : "Create Account"}
          {!isSubmitting ? <ArrowRight className="h-4 w-4" aria-hidden="true" /> : null}
        </Button>
      </form>

      <p className="mt-6 border-t border-hairline pt-4 text-center text-xs text-ink-secondary">
        Already have an account?{" "}
        <Link
          href="/login"
          className="font-semibold text-ink underline decoration-hairline-strong underline-offset-4 transition-colors hover:text-accent-label"
        >
          Sign in
        </Link>
      </p>
    </section>
  );
}
