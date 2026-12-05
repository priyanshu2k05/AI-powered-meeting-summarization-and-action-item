import assert from "node:assert/strict";
import test from "node:test";
import {
  formatAuthError,
  isUnauthorizedError,
  isWriteBlocked,
  shouldShowLoginScreen,
} from "../src/utils/auth.ts";

test("shouldShowLoginScreen reflects auth_required and authenticated flags", () => {
  assert.equal(shouldShowLoginScreen(null), false);
  assert.equal(
    shouldShowLoginScreen({
      auth_required: false,
      authenticated: true,
      demo_readonly: false,
      deployed_mode: false,
    }),
    false
  );
  assert.equal(
    shouldShowLoginScreen({
      auth_required: true,
      authenticated: false,
      demo_readonly: false,
      deployed_mode: true,
    }),
    true
  );
  assert.equal(
    shouldShowLoginScreen({
      auth_required: true,
      authenticated: true,
      demo_readonly: true,
      deployed_mode: true,
    }),
    false
  );
});

test("isUnauthorizedError detects HTTP 401 errors reliably", () => {
  assert.equal(isUnauthorizedError({ status: 401, code: "unauthorized" }), true);
  assert.equal(isUnauthorizedError({ status: 403, code: "demo_readonly" }), false);
  assert.equal(isUnauthorizedError(new Error("network down")), false);
  assert.equal(isUnauthorizedError(null), false);
});

test("isWriteBlocked and formatAuthError return accurate state and user copy", () => {
  assert.equal(isWriteBlocked(null), false);
  assert.equal(
    isWriteBlocked({
      auth_required: true,
      authenticated: true,
      demo_readonly: true,
      deployed_mode: true,
    }),
    true
  );

  assert.equal(
    formatAuthError({ status: 401, code: "invalid_passcode", message: "Invalid passcode." }, "fallback"),
    "The passcode did not match. Please try again."
  );
  assert.equal(
    formatAuthError({ status: 429, code: "rate_limited", message: "Too many failed login attempts." }, "fallback"),
    "Too many failed login attempts."
  );
  assert.equal(formatAuthError(null, "fallback"), "fallback");
});
