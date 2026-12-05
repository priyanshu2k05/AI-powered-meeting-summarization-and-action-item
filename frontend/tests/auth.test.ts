import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import {
  canDeleteMeeting,
  canEditOrAddActionItem,
  formatAuthError,
  getIntakeWriteControls,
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

test("DEMO_READONLY disables every write control helper across Intake, Action Items, and History", () => {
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

  // Action items + Delete gated cleanly
  assert.equal(canEditOrAddActionItem(false), true);
  assert.equal(canEditOrAddActionItem(true), false);
  assert.equal(canDeleteMeeting(false), true);
  assert.equal(canDeleteMeeting(true), false);

  // Intake inputs and submit disabled in DEMO_READONLY even when API key + payload ready
  assert.deepEqual(
    getIntakeWriteControls({
      demoReadOnly: true,
      healthError: null,
      apiKeyConfigured: true,
      isJobActive: false,
      isReadyToSubmit: true,
    }),
    { inputsDisabled: true, submitDisabled: true }
  );

  assert.deepEqual(
    getIntakeWriteControls({
      demoReadOnly: false,
      healthError: null,
      apiKeyConfigured: true,
      isJobActive: false,
      isReadyToSubmit: true,
    }),
    { inputsDisabled: false, submitDisabled: false }
  );

  // Confirm every modified write component actually imports & invokes these helpers
  const intakeSrc = readFileSync(
    join(import.meta.dirname, "../src/components/IntakeSheet.tsx"),
    "utf8"
  );
  const actionsSrc = readFileSync(
    join(import.meta.dirname, "../src/components/ActionItemsSection.tsx"),
    "utf8"
  );
  const historySrc = readFileSync(
    join(import.meta.dirname, "../src/components/HistoryRail.tsx"),
    "utf8"
  );
  assert.ok(intakeSrc.includes("getIntakeWriteControls"));
  assert.ok(actionsSrc.includes("canEditOrAddActionItem(demoReadOnly)"));
  assert.ok(historySrc.includes("canDeleteMeeting(demoReadOnly)"));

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
