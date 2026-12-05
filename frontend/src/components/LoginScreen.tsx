import { useState, type FormEvent } from "react";
import "./LoginScreen.css";

interface LoginScreenProps {
  deployedMode: boolean;
  demoReadOnly: boolean;
  busy: boolean;
  errorMessage: string | null;
  onSubmitPasscode: (passcode: string) => void;
}

export function LoginScreen({
  deployedMode,
  demoReadOnly,
  busy,
  errorMessage,
  onSubmitPasscode,
}: LoginScreenProps) {
  const [passcode, setPasscode] = useState("");

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!passcode.trim() || busy) {
      return;
    }
    onSubmitPasscode(passcode);
  };

  return (
    <div className="login-page">
      <main className="login-card" aria-labelledby="login-heading">
        <div className="login-card__brand">
          <svg
            width="22"
            height="22"
            viewBox="0 0 20 20"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="5.5" cy="5.5" r="2.2" fill="currentColor" />
            <circle cx="14.5" cy="5.5" r="2.2" fill="currentColor" />
            <circle cx="5.5" cy="14.5" r="2.2" fill="currentColor" />
            <circle cx="14.5" cy="14.5" r="2.2" fill="currentColor" />
          </svg>
          <span>Meeting Notes</span>
        </div>

        <p className="login-card__eyebrow">Protected workspace</p>
        <h1 id="login-heading" className="login-card__title">
          Sign in to open your meeting notes
        </h1>
        <p className="login-card__lead">
          Enter the workspace passcode to inspect saved summaries, verify quotes
          against transcripts, and process new recordings.
        </p>

        {demoReadOnly && (
          <p className="login-card__mode-pill">
            Read-only demo mode enabled — viewing &amp; exports only
          </p>
        )}

        <form className="login-form" onSubmit={handleSubmit} noValidate>
          <div className="login-field">
            <label htmlFor="workspace-passcode" className="login-field__label">
              Access passcode
            </label>
            <input
              id="workspace-passcode"
              type="password"
              autoComplete="current-password"
              className="login-field__input"
              value={passcode}
              disabled={busy}
              onChange={(e) => setPasscode(e.target.value)}
            />
          </div>

          {errorMessage && (
            <div className="login-error" role="alert">
              {errorMessage}
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary login-submit"
            disabled={busy || !passcode.trim()}
          >
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>

        {deployedMode && (
          <div className="login-privacy-box" role="note">
            <strong>Deployed preview notice:</strong> Saved notes are stored in
            temporary server storage and are lost on instance spin-down or
            restart. Uploaded audio and transcript text are sent to Google&apos;s
            Gemini API; do not upload confidential recordings, as free-tier API
            terms may permit human review and model improvement.
          </div>
        )}
      </main>
    </div>
  );
}
