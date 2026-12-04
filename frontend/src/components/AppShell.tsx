import { useEffect, useRef, useState, type ReactNode } from "react";
import type { HealthResponse } from "../types/api";
import "./AppShell.css";

interface AppShellProps {
  health: HealthResponse | null;
  healthError: string | null;
  onNewMeeting: () => void;
  sidebar: ReactNode;
  children: ReactNode;
}

export function AppShell({
  health,
  healthError,
  onNewMeeting,
  sidebar,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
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

        <div
          className="history-rail__slot"
          onClick={(event) => {
            const target = event.target as HTMLElement;
            if (drawerOpen && target.closest(".history-item__select")) {
              setDrawerOpen(false);
            }
          }}
        >
          {sidebar}
        </div>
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
              onClick={() => {
                setDrawerOpen(false);
                onNewMeeting();
              }}
            >
              New meeting
            </button>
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
          {children}
        </main>
      </div>
    </div>
  );
}
