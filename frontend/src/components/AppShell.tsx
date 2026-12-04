import { useEffect, useRef, useState } from "react";
import type { HealthResponse } from "../types/api";
import "./AppShell.css";

export type ShellViewMode = "new" | "workspace";

interface AppShellProps {
  health: HealthResponse | null;
  healthError: string | null;
  viewMode: ShellViewMode;
  onChangeViewMode: (mode: ShellViewMode) => void;
}

export function AppShell({
  health,
  healthError,
  viewMode,
  onChangeViewMode,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const menuButtonRef = useRef<HTMLButtonElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!drawerOpen) {
      return;
    }
    closeButtonRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDrawerOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const closeDrawer = () => {
    setDrawerOpen(false);
    menuButtonRef.current?.focus();
  };

  let statusBadgeClass = "status-badge status-badge--neutral";
  let statusText = "Checking server";
  if (healthError) {
    statusBadgeClass = "status-badge status-badge--caution";
    statusText = "Server offline";
  } else if (health) {
    if (health.api_key_configured) {
      statusBadgeClass = "status-badge status-badge--verified";
      statusText = "Ready";
    } else {
      statusBadgeClass = "status-badge status-badge--caution";
      statusText = "API key missing";
    }
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      {drawerOpen && (
        <button
          type="button"
          className="rail-backdrop"
          aria-label="Close history drawer"
          onClick={closeDrawer}
        />
      )}

      <aside
        id="history-rail"
        className={`history-rail ${drawerOpen ? "history-rail--open" : ""}`}
        aria-label="Meeting history"
      >
        <div className="history-rail__header">
          <span className="history-rail__brand">Meeting Notes</span>
          <button
            ref={closeButtonRef}
            type="button"
            className="btn btn-ghost history-rail__close"
            onClick={closeDrawer}
          >
            Close
          </button>
        </div>

        <div>
          <label htmlFor="history-search" className="sr-only">
            Search saved meetings
          </label>
          <input
            id="history-search"
            type="search"
            className="history-rail__search"
            placeholder="Search titles..."
            value={searchQuery}
            onChange={(event) => setSearchQuery(event.target.value)}
          />
        </div>

        <nav className="history-rail__nav" aria-label="Saved meetings">
          <div className="history-rail__empty">
            {searchQuery.trim()
              ? `No meetings match "${searchQuery.trim()}".`
              : "No saved meetings loaded yet. Saved meetings and deletion controls arrive in Phase R3."}
          </div>
        </nav>
      </aside>

      <div className="app-main-col">
        <header className="top-bar">
          <div className="top-bar__left">
            <button
              ref={menuButtonRef}
              type="button"
              className="btn mobile-menu-btn"
              aria-expanded={drawerOpen}
              aria-controls="history-rail"
              onClick={() => setDrawerOpen((prev) => !prev)}
            >
              History
            </button>

            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onChangeViewMode("new")}
            >
              New meeting
            </button>

            <div
              className="shell-mode-switch"
              role="group"
              aria-label="Layout mode"
            >
              <button
                type="button"
                className="shell-mode-switch__btn"
                aria-pressed={viewMode === "new"}
                onClick={() => onChangeViewMode("new")}
              >
                Intake
              </button>
              <button
                type="button"
                className="shell-mode-switch__btn"
                aria-pressed={viewMode === "workspace"}
                onClick={() => onChangeViewMode("workspace")}
              >
                Meeting shell
              </button>
            </div>
          </div>

          <div className="top-bar__right">
            <span className={statusBadgeClass} role="status" aria-live="polite">
              {statusText}
            </span>
          </div>
        </header>

        {healthError && (
          <div className="notice-banner" role="alert">
            {healthError}
          </div>
        )}

        {!healthError && health && !health.api_key_configured && (
          <div className="notice-banner" role="status">
            GEMINI_API_KEY is not configured in .env. New processing requires an API key, while saved meetings and exports remain available.
          </div>
        )}

        <main id="main-content" className="workspace" tabIndex={-1}>
          {viewMode === "new" ? (
            <section className="intake-sheet" aria-labelledby="intake-heading">
              <div>
                <h1 id="intake-heading">New meeting note</h1>
                <p className="intake-sheet__lead">
                  Upload an audio recording or transcript to extract verified
                  decisions, action items, owners, and supporting quotes.
                </p>
              </div>

              <div className="intake-sheet__placeholder">
                <h3>Ready for Phase R3 input workflow</h3>
                <p className="muted-copy">
                  Audio upload ({health?.max_audio_mb ?? 15} MB cap), `.txt` /
                  `.vtt` / `.srt` parsing, pasted text, and live job stages will
                  wire into this single-column intake sheet next.
                </p>
                <p className="intake-sheet__privacy">
                  Audio and transcript text are sent to Google&apos;s Gemini API
                  for processing; saved notes remain in your local SQLite
                  database.
                </p>
              </div>
            </section>
          ) : (
            <article
              className="meeting-shell"
              aria-labelledby="workspace-heading"
            >
              <header className="meeting-shell__header">
                <div>
                  <h1 id="workspace-heading">Meeting workspace layout</h1>
                  <p className="meeting-shell__meta tabular">
                    55% Results Ledger · 45% Evidence Transcript · Desktop split
                  </p>
                </div>
                <span className="status-badge status-badge--verified">
                  Quote found in the transcript
                </span>
              </header>

              <div className="meeting-shell__panes">
                <section
                  className="meeting-shell__results"
                  aria-label="Meeting results"
                >
                  <div className="meeting-shell__section">
                    <h2>Summary</h2>
                    <p className="muted-copy">
                      Concise summary, key points, decisions, and editable
                      action items render cleanly in this left ledger.
                    </p>
                  </div>

                  <div className="meeting-shell__section">
                    <h2>Decisions &amp; Action Items</h2>
                    <p className="muted-copy">
                      Each extracted item keeps a direct &ldquo;Show in
                      transcript&rdquo; link so you can verify the exact source
                      sentence.
                    </p>
                  </div>
                </section>

                <section
                  className="meeting-shell__transcript"
                  aria-label="Transcript pane"
                >
                  <h3>Full transcript</h3>
                  <p className="muted-copy tabular">
                    <span className="tabular">00:01</span> Speaker labels and
                    spoken timestamps stay readable beside the results.
                  </p>
                  <p className="transcript-sample-quote">
                    Selected evidence quotes appear highlighted in Archive
                    Cobalt right inside the transcript stream.
                  </p>
                </section>
              </div>
            </article>
          )}
        </main>
      </div>
    </div>
  );
}
