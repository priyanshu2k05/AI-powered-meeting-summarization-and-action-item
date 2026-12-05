import type { AuthStatusResponse } from "../types/api";

export interface HttpStatusCarrier {
  status: number;
  code?: string;
  message?: string;
}

export function isUnauthorizedError(error: unknown): boolean {
  if (!error || typeof error !== "object") {
    return false;
  }
  const maybeStatus = (error as Partial<HttpStatusCarrier>).status;
  return maybeStatus === 401;
}

export function shouldShowLoginScreen(
  authStatus: AuthStatusResponse | null
): boolean {
  if (!authStatus) {
    return false;
  }
  return authStatus.auth_required && !authStatus.authenticated;
}

export function isWriteBlocked(authStatus: AuthStatusResponse | null): boolean {
  return Boolean(authStatus?.demo_readonly);
}

export function formatAuthError(error: unknown, fallback: string): string {
  if (error && typeof error === "object") {
    const carrier = error as Partial<HttpStatusCarrier>;
    if (carrier.code === "rate_limited" && carrier.message) {
      return carrier.message;
    }
    if (carrier.code === "invalid_passcode") {
      return "The passcode did not match. Please try again.";
    }
    if (typeof carrier.message === "string" && carrier.message.trim()) {
      return carrier.message;
    }
  }
  return fallback;
}
