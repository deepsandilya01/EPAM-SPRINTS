export const ALLOWED_JOB_TITLES = [
  'Planner',
  'Procurement',
  'Operations',
  'Warehouse',
  'Other',
] as const;

export type JobTitle = (typeof ALLOWED_JOB_TITLES)[number];

export interface SignupFormValues {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  organisation: string;
  job_title: JobTitle | '';
}

export interface LoginFormValues {
  email: string;
  password: string;
}

export type ValidationErrors<T> = Partial<Record<keyof T, string>>;

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const HAS_LETTER_REGEX = /[A-Za-z]/;
const HAS_NUMBER_REGEX = /\d/;

export function validateEmail(email: string): string | undefined {
  const trimmed = email.trim();
  if (!trimmed) {
    return 'Work email is required.';
  }
  if (!EMAIL_REGEX.test(trimmed)) {
    return 'Enter a valid work email address.';
  }
  return undefined;
}

export function validatePassword(password: string): string | undefined {
  if (!password) {
    return 'Password is required.';
  }
  if (password.length < 8) {
    return 'Password must be at least 8 characters long.';
  }
  if (!HAS_LETTER_REGEX.test(password) || !HAS_NUMBER_REGEX.test(password)) {
    return 'Password must contain at least one letter and one number.';
  }
  return undefined;
}

export function validateSignupForm(
  values: SignupFormValues
): ValidationErrors<SignupFormValues> {
  const errors: ValidationErrors<SignupFormValues> = {};

  const fullName = values.full_name.trim();
  if (!fullName) {
    errors.full_name = 'Full name is required.';
  } else if (fullName.length < 2 || fullName.length > 80) {
    errors.full_name = 'Full name must be between 2 and 80 characters.';
  }

  const emailError = validateEmail(values.email);
  if (emailError) {
    errors.email = emailError;
  }

  const passwordError = validatePassword(values.password);
  if (passwordError) {
    errors.password = passwordError;
  }

  if (!values.confirm_password) {
    errors.confirm_password = 'Confirm password is required.';
  } else if (values.password !== values.confirm_password) {
    errors.confirm_password = 'Passwords do not match.';
  }

  const organisation = values.organisation.trim();
  if (!organisation) {
    errors.organisation = 'Organisation name is required.';
  } else if (organisation.length < 2 || organisation.length > 120) {
    errors.organisation = 'Organisation must be between 2 and 120 characters.';
  }

  if (!values.job_title) {
    errors.job_title = 'Please select a job title.';
  } else if (!ALLOWED_JOB_TITLES.includes(values.job_title)) {
    errors.job_title = 'Selected job title is not valid.';
  }

  return errors;
}

export function validateLoginForm(
  values: LoginFormValues
): ValidationErrors<LoginFormValues> {
  const errors: ValidationErrors<LoginFormValues> = {};

  const emailError = validateEmail(values.email);
  if (emailError) {
    errors.email = emailError;
  }

  if (!values.password) {
    errors.password = 'Password is required.';
  }

  return errors;
}
