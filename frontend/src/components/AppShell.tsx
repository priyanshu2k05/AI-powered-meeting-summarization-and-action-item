import { useEffect, useRef, useState, type ReactNode } from "react";
import type { AuthStatusResponse, HealthResponse } from "../types/api";
import { getFocusableElements } from "../utils/uiHelpers";
import "./AppShell.css";

interface AppShellProps {
  health: HealthResponse | null;
  healthError: string | null;
  authStatus?: AuthStatusResponse | null;
  loggingOut?: boolean;
  onLogout?: () => void;
  activeView: "home" | "meeting";
  meetingCount: number;
  drawerOpen: boolean;
  drawerOpener?: HTMLElement | null;
  modalSuspended?: boolean;
  onOpenDrawer: (trigger?: HTMLElement | null) => void;
  onCloseDrawer: () => void;
  onNewMeeting: () => void;
  drawerContent: ReactNode;
  children: ReactNode;
}

export function AppShell({
  health,
  healthError,
  authStatus = null,
  loggingOut = false,
  onLogout,
  activeView,
  meetingCount,
  drawerOpen,
  drawerOpener = null,
  modalSuspended = false,
  onOpenDrawer,
  onCloseDrawer,
  onNewMeeting,
  drawerContent,
  children,
}: AppShellProps) {
  const drawerRef = useRef<HTMLElement | null>(null);
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const lastTriggerRef = useRef<HTMLElement | null>(null);
  const [statusDotTone, setStatusDotTone] = useState<
    "verified" | "caution" | "neutral"
  >("neutral");

  useEffect(() => {
    if (drawerOpener) {
      lastTriggerRef.current = drawerOpener;
    }
  }, [drawerOpener]);

  useEffect(() => {
    if (healthError) {
      setStatusDotTone("caution");
    } else if (health) {
      setStatusDotTone(health.api_key_configured ? "verified" : "caution");
    } else {
      setStatusDotTone("neutral");
    }
  }, [health, healthError]);

  useEffect(() => {
    if (!drawerOpen || modalSuspended) {
      return;
    }

    const drawerEl = drawerRef.current;
    if (drawerEl && !drawerEl.contains(document.activeElement)) {
      closeBtnRef.current?.focus();
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseDrawer();
        lastTriggerRef.current?.focus();
        return;
      }

      if (event.key === "Tab" && drawerEl) {
        const focusables = getFocusableElements(drawerEl);
        if (focusables.length === 0) {
          event.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen, modalSuspended, onCloseDrawer]);

  const handleTriggerDrawer = (trigger: HTMLElement | null) => {
    lastTriggerRef.current = trigger;
    onOpenDrawer(trigger);
  };

  const handleCloseDrawer = () => {
    onCloseDrawer();
    window.requestAnimationFrame(() => {
      lastTriggerRef.current?.focus();
    });
  };

  let statusText = "Checking server";
  if (healthError) {
    statusText = "Server unreachable";
  } else if (health) {
    statusText = health.api_key_configured ? "Ready" : "API key missing";
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className="top-bar">
        <div className="top-bar__inner">
          <button
            type="button"
            className="wordmark-btn"
            onClick={onNewMeeting}
            aria-label="Meeting Notes — Return to new note home"
          >
            <svg
              width="20"
              height="20"
              viewBox="0 0 20 20"
              fill="none"
              aria-hidden="true"
            >
              <circle cx="5.5" cy="5.5" r="2.2" fill="currentColor" />
              <circle cx="14.5" cy="5.5" r="2.2" fill="currentColor" />
              <circle cx="5.5" cy="14.5" r="2.2" fill="currentColor" />
              <circle cx="14.5" cy="14.5" r="2.2" fill="currentColor" />
            </svg>
            <span className="wordmark-btn__text">Meeting Notes</span>
          </button>

          <nav className="top-nav" aria-label="Primary">
            <button
              type="button"
              className="top-nav__link"
              aria-current={activeView === "home" ? "page" : undefined}
              onClick={onNewMeeting}
            >
              New note
            </button>
            <button
              type="button"
              className="top-nav__link tabular"
              aria-expanded={drawerOpen}
              aria-controls="history-drawer"
              onClick={(e) => handleTriggerDrawer(e.currentTarget)}
            >
              History ({meetingCount})
            </button>
          </nav>

          <div className="top-bar__right">
            <button
              type="button"
              className="btn mobile-menu-btn"
              aria-expanded={drawerOpen}
              aria-controls="history-drawer"
              onClick={(e) => handleTriggerDrawer(e.currentTarget)}
            >
              Menu
            </button>

            <span
              className={`status-pill-outline status-pill-outline--${statusDotTone}`}
              role="status"
              aria-live="polite"
            >
              <span className="status-pill-outline__dot" aria-hidden="true" />
              <span>{statusText}</span>
            </span>

            {authStatus?.auth_required && authStatus.authenticated && onLogout && (
              <button
                type="button"
                className="btn btn-sm-pill"
                disabled={loggingOut}
                onClick={onLogout}
              >
                {loggingOut ? "Signing out..." : "Sign out"}
              </button>
            )}
          </div>
        </div>
      </header>

      {authStatus?.deployed_mode && (
        <div className="top-notice-wrap">
          <div className="notice-banner notice-banner--sage" role="note">
            <strong>Deployed preview:</strong> Storage on this free server is
            temporary and resets on spin-down or restart. Uploaded audio and
            transcripts are sent to Google&apos;s Gemini API (free-tier terms
            may permit review of inputs) — never upload confidential
            recordings.
            {authStatus.demo_readonly
              ? " Demo is currently in read-only mode (viewing and exports enabled)."
              : ""}
          </div>
        </div>
      )}

      {!authStatus?.deployed_mode && authStatus?.demo_readonly && (
        <div className="top-notice-wrap">
          <div className="notice-banner notice-banner--sage" role="note">
            Read-only demo mode enabled — viewing saved notes, Evidence Trail,
            and Markdown/PDF/JSON exports remain available.
          </div>
        </div>
      )}

      {healthError && (
        <div className="top-notice-wrap">
          <div className="notice-banner" role="alert">
            {healthError}
          </div>
        </div>
      )}

      {!healthError && health && !health.api_key_configured && (
        <div className="top-notice-wrap">
          <div className="notice-banner" role="status">
            GEMINI_API_KEY is not configured in .env. New processing requires an API key, while saved notes and exports remain available.
          </div>
        </div>
      )}

      <main id="main-content" className="workspace" tabIndex={-1}>
        {children}
      </main>

      {drawerOpen && (
        <button
          type="button"
          className="drawer-backdrop"
          aria-label="Close history drawer"
          onClick={handleCloseDrawer}
        />
      )}

      <aside
        ref={drawerRef}
        id="history-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Saved meetings history"
        aria-hidden={!drawerOpen}
        className={`history-drawer ${drawerOpen ? "history-drawer--open" : ""}`}
      >
        <div className="history-drawer__header">
          <h2 className="history-drawer__title">History</h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="btn btn-ghost"
            onClick={handleCloseDrawer}
          >
            Close
          </button>
        </div>

        <div className="history-drawer__quick-nav">
          <button
            type="button"
            className="btn btn-primary history-drawer__new-btn"
            onClick={() => {
              onCloseDrawer();
              onNewMeeting();
            }}
          >
            Start a new note
          </button>
        </div>

        <div className="history-drawer__body">{drawerContent}</div>
      </aside>
    </div>
  );
}
