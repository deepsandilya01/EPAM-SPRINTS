import assert from "node:assert/strict";
import test from "node:test";

import {
  validateLoginForm,
  validateSignupForm,
} from "../src/features/auth/authSchema.ts";
import {
  getRoleFromAccessToken,
  hasMinRole,
} from "../src/shared/lib/supabaseClient.ts";

function makeJwt(payload) {
  const header = Buffer.from(JSON.stringify({ alg: "ES256", typ: "JWT" })).toString("base64url");
  const body = Buffer.from(JSON.stringify(payload)).toString("base64url");
  return `${header}.${body}.signature`;
}

test("validateLoginForm accepts standard emails (including 's') and rejects invalid inputs", () => {
  assert.deepEqual(
    validateLoginForm({ email: "sonal@company.com", password: "Password1" }),
    {}
  );
  assert.deepEqual(
    validateLoginForm({ email: "qa.user+planner@gmail.com", password: "Password1" }),
    {}
  );

  const badEmail = validateLoginForm({ email: "sonal@", password: "Password1" });
  assert.ok(badEmail.email);

  const emptyBoth = validateLoginForm({ email: "   ", password: "" });
  assert.ok(emptyBoth.email);
  assert.ok(emptyBoth.password);
});

test("validateSignupForm enforces length, password strength, confirm match, and job_title", () => {
  const valid = validateSignupForm({
    full_name: "Kanak Alani",
    email: "kanak@company.com",
    password: "Password1",
    confirm_password: "Password1",
    organisation: "EPAM",
    job_title: "Operations",
  });
  assert.deepEqual(valid, {});

  const tooShortName = validateSignupForm({
    full_name: "A",
    email: "kanak@company.com",
    password: "short",
    confirm_password: "mismatch",
    organisation: "X",
    job_title: "",
  });
  assert.ok(tooShortName.full_name);
  assert.ok(tooShortName.password);
  assert.ok(tooShortName.confirm_password);
  assert.ok(tooShortName.organisation);
  assert.ok(tooShortName.job_title);

  const lettersOnlyPassword = validateSignupForm({
    full_name: "Anushka QA",
    email: "anushka@company.com",
    password: "onlyletters",
    confirm_password: "onlyletters",
    organisation: "Team Photon",
    job_title: "Planner",
  });
  assert.ok(lettersOnlyPassword.password);
});

test("getRoleFromAccessToken decodes user_role safely and defaults invalid tokens to viewer", () => {
  const prevWindow = globalThis.window;
  globalThis.window = {
    atob: (b64) => Buffer.from(b64, "base64").toString("binary"),
  };

  try {
    assert.equal(getRoleFromAccessToken(null), "viewer");
    assert.equal(getRoleFromAccessToken("not-a-jwt"), "viewer");
    assert.equal(getRoleFromAccessToken("a.!!!invalid-base64!!!.c"), "viewer");
    assert.equal(getRoleFromAccessToken(makeJwt({ user_role: "superadmin" })), "viewer");
    assert.equal(getRoleFromAccessToken(makeJwt({ user_role: "planner" })), "planner");
    assert.equal(getRoleFromAccessToken(makeJwt({ user_role: "admin" })), "admin");
  } finally {
    globalThis.window = prevWindow;
  }
});

test("hasMinRole enforces viewer < planner < admin hierarchy", () => {
  assert.equal(hasMinRole("viewer", "viewer"), true);
  assert.equal(hasMinRole("viewer", "planner"), false);
  assert.equal(hasMinRole("planner", "viewer"), true);
  assert.equal(hasMinRole("planner", "planner"), true);
  assert.equal(hasMinRole("planner", "admin"), false);
  assert.equal(hasMinRole("admin", "admin"), true);
});
