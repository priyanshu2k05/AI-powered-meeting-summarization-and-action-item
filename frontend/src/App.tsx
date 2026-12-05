import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiClientError,
  createAudioJob,
  createPastedTextJob,
  createTranscriptFileJob,
  deleteMeeting,
  getAuthStatus,
  getHealth,
  getJobStatus,
  getMeetingDetail,
  listMeetings,
  loginWithPasscode,
  logoutSession,
  replaceActionItems,
} from "./api/client";
import { AppShell } from "./components/AppShell";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { HeroSection } from "./components/HeroSection";
import { HistoryRail } from "./components/HistoryRail";
import { IntakeSheet, type IntakeSubmission } from "./components/IntakeSheet";
import { LoginScreen } from "./components/LoginScreen";
import { MeetingWorkspace } from "./components/MeetingWorkspace";
import { RecentNotes } from "./components/RecentNotes";
import type {
  ActionItemEditInput,
  AuthStatusResponse,
  HealthResponse,
  JobStatusResponse,
  MeetingDetailResponse,
  MeetingSummaryRow,
} from "./types/api";
import {
  formatAuthError,
  isUnauthorizedError,
  isWriteBlocked,
  shouldShowLoginScreen,
} from "./utils/auth";

function getUserErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  return fallback;
}

export function App() {
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [loginBusy, setLoginBusy] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [meetings, setMeetings] = useState<MeetingSummaryRow[]>([]);
  const [meetingsLoading, setMeetingsLoading] = useState(false);
  const [meetingsError, setMeetingsError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerOpener, setDrawerOpener] = useState<HTMLElement | null>(null);

  const [selectedMeetingId, setSelectedMeetingId] = useState<number | null>(
    null
  );
  const [selectedMeeting, setSelectedMeeting] =
    useState<MeetingDetailResponse | null>(null);
  const [meetingLoading, setMeetingLoading] = useState(false);
  const [meetingError, setMeetingError] = useState<string | null>(null);

  const [pendingDelete, setPendingDelete] = useState<MeetingSummaryRow | null>(
    null
  );
  const [deleting, setDeleting] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [activeJob, setActiveJob] = useState<JobStatusResponse | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const intakeSectionRef = useRef<HTMLElement | null>(null);

  const handleUnauthorized = useCallback((error: unknown): boolean => {
    if (!isUnauthorizedError(error)) {
      return false;
    }
    setAuthStatus((prev) =>
      prev
        ? { ...prev, auth_required: true, authenticated: false }
        : {
            auth_required: true,
            authenticated: false,
            demo_readonly: false,
            deployed_mode: true,
          }
    );
    setLoginError("Your session ended. Sign in again to continue.");
    setDrawerOpen(false);
    setPendingDelete(null);
    setSelectedMeetingId(null);
    setSelectedMeeting(null);
    setActiveJob(null);
    setMeetings([]);
    return true;
  }, []);

  const refreshMeetings = useCallback(
    async (signal?: AbortSignal) => {
      setMeetingsLoading(true);
      try {
        const rows = await listMeetings(signal);
        setMeetings(rows);
        setMeetingsError(null);
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        if (handleUnauthorized(error)) {
          return;
        }
        setMeetingsError(
          getUserErrorMessage(error, "Could not load saved meetings.")
        );
      } finally {
        setMeetingsLoading(false);
      }
    },
    [handleUnauthorized]
  );

  const openMeeting = useCallback(
    async (meetingId: number, signal?: AbortSignal) => {
      setDrawerOpen(false);
      setSelectedMeetingId(meetingId);
      setMeetingLoading(true);
      setMeetingError(null);
      try {
        const detail = await getMeetingDetail(meetingId, signal);
        setSelectedMeeting(detail);
      } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        if (handleUnauthorized(error)) {
          return;
        }
        setSelectedMeeting(null);
        setMeetingError(
          getUserErrorMessage(error, "Could not load this meeting.")
        );
      } finally {
        setMeetingLoading(false);
      }
    },
    [handleUnauthorized]
  );

  const loadHealth = useCallback((signal?: AbortSignal) => {
    return getHealth(signal)
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setHealth(null);
        setHealthError(
          "Could not reach the API server. Ensure the backend is running to process or open meetings."
        );
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    void loadHealth(controller.signal);

    getAuthStatus(controller.signal)
      .then((status) => {
        setAuthStatus(status);
        setAuthChecked(true);
        if (!shouldShowLoginScreen(status)) {
          void refreshMeetings(controller.signal);
        }
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setAuthChecked(true);
      });

    return () => controller.abort();
  }, [loadHealth, refreshMeetings]);

  useEffect(() => {
    if (
      !activeJob ||
      (activeJob.status !== "queued" && activeJob.status !== "running")
    ) {
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      getJobStatus(activeJob.job_id, controller.signal)
        .then((nextStatus) => {
          if (nextStatus.status === "done" && nextStatus.meeting_id !== null) {
            setActiveJob(null);
            setSubmitError(null);
            void refreshMeetings();
            void openMeeting(nextStatus.meeting_id);
          } else if (nextStatus.status === "failed") {
            setActiveJob(null);
            setSubmitError(
              nextStatus.error?.message ||
                "Meeting processing failed. Please try again."
            );
          } else {
            setActiveJob(nextStatus);
          }
        })
        .catch((error: unknown) => {
          if (error instanceof DOMException && error.name === "AbortError") {
            return;
          }
          if (handleUnauthorized(error)) {
            return;
          }
          setActiveJob(null);
          setSubmitError(
            getUserErrorMessage(
              error,
              "Lost connection while checking job progress."
            )
          );
        });
    }, 600);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [activeJob, handleUnauthorized, openMeeting, refreshMeetings]);

  const handleLoginSubmit = async (passcode: string) => {
    setLoginBusy(true);
    setLoginError(null);
    try {
      const nextStatus = await loginWithPasscode(passcode);
      setAuthStatus(nextStatus);
      void loadHealth();
      void refreshMeetings();
    } catch (error: unknown) {
      setLoginError(
        formatAuthError(error, "Could not sign in. Please try again.")
      );
    } finally {
      setLoginBusy(false);
    }
  };

  const handleLogout = async () => {
    setLoggingOut(true);
    try {
      const nextStatus = await logoutSession();
      setAuthStatus(nextStatus);
      setLoginError(null);
      setDrawerOpen(false);
      setPendingDelete(null);
      setSelectedMeetingId(null);
      setSelectedMeeting(null);
      setActiveJob(null);
      setMeetings([]);
    } catch (error: unknown) {
      if (!handleUnauthorized(error)) {
        setMeetingsError(
          getUserErrorMessage(error, "Could not sign out cleanly.")
        );
      }
    } finally {
      setLoggingOut(false);
    }
  };

  const handleNewMeeting = () => {
    setSelectedMeetingId(null);
    setSelectedMeeting(null);
    setMeetingError(null);
  };

  const handleFocusIntake = () => {
    const panel = intakeSectionRef.current;
    if (!panel) {
      return;
    }
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    panel.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
    const firstTab = panel.querySelector<HTMLElement>('[role="tab"]');
    if (firstTab) {
      firstTab.focus({ preventScroll: true });
    } else {
      panel.focus({ preventScroll: true });
    }
  };

  const handleSubmitIntake = async (submission: IntakeSubmission) => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const created =
        submission.kind === "audio"
          ? await createAudioJob(submission.file)
          : submission.kind === "transcript"
            ? await createTranscriptFileJob(submission.file)
            : await createPastedTextJob(submission.text, submission.sourceName);

      setActiveJob({
        job_id: created.job_id,
        status: "queued",
        stage: null,
        meeting_id: null,
        error: null,
      });
    } catch (error: unknown) {
      if (handleUnauthorized(error)) {
        return;
      }
      setSubmitError(
        getUserErrorMessage(error, "Could not start meeting processing.")
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!pendingDelete) {
      return;
    }
    const targetId = pendingDelete.id;
    setDeleting(true);
    try {
      await deleteMeeting(targetId);
      setPendingDelete(null);
      setMeetings((prev) => prev.filter((item) => item.id !== targetId));
      if (selectedMeetingId === targetId) {
        handleNewMeeting();
      }
    } catch (error: unknown) {
      setPendingDelete(null);
      if (handleUnauthorized(error)) {
        return;
      }
      setMeetingsError(
        getUserErrorMessage(error, "Could not delete the selected meeting.")
      );
    } finally {
      setDeleting(false);
    }
  };

  const handleReplaceActionItems = async (nextItems: ActionItemEditInput[]) => {
    if (!selectedMeeting) {
      return;
    }
    try {
      const updated = await replaceActionItems(selectedMeeting.id, nextItems);
      setSelectedMeeting(updated);
      setMeetings((prev) =>
        prev.map((row) =>
          row.id === updated.id
            ? { ...row, updated_at: updated.updated_at, title: updated.title }
            : row
        )
      );
    } catch (error: unknown) {
      handleUnauthorized(error);
      throw error;
    }
  };

  if (!authChecked && !healthError) {
    return (
      <div className="login-page">
        <div className="meeting-load-state" role="status">
          <p>Checking workspace access...</p>
        </div>
      </div>
    );
  }

  if (shouldShowLoginScreen(authStatus)) {
    return (
      <LoginScreen
        deployedMode={Boolean(authStatus?.deployed_mode)}
        demoReadOnly={Boolean(authStatus?.demo_readonly)}
        busy={loginBusy}
        errorMessage={loginError}
        onSubmitPasscode={(code) => void handleLoginSubmit(code)}
      />
    );
  }

  const demoReadOnly = isWriteBlocked(authStatus);
  const deployedMode = Boolean(authStatus?.deployed_mode);

  let mainContent;
  if (selectedMeetingId === null) {
    mainContent = (
      <>
        <HeroSection onStartNewNote={handleFocusIntake} />

        <IntakeSheet
          health={health}
          healthError={healthError}
          demoReadOnly={demoReadOnly}
          deployedMode={deployedMode}
          activeJob={activeJob}
          submitting={submitting}
          submitError={submitError}
          sectionRef={intakeSectionRef}
          onClearError={() => setSubmitError(null)}
          onSubmit={(sub) => void handleSubmitIntake(sub)}
        />

        <RecentNotes
          meetings={meetings}
          loading={meetingsLoading}
          onSelectMeeting={(id) => void openMeeting(id)}
          onOpenHistory={(trigger) => {
            setDrawerOpener(trigger ?? null);
            setDrawerOpen(true);
          }}
        />
      </>
    );
  } else if (meetingLoading) {
    mainContent = (
      <div className="meeting-load-state" role="status">
        <p>Loading meeting details...</p>
      </div>
    );
  } else if (meetingError) {
    mainContent = (
      <div className="meeting-load-state" role="alert">
        <p>{meetingError}</p>
        <button
          type="button"
          className="btn"
          onClick={() => void openMeeting(selectedMeetingId)}
        >
          Retry
        </button>
      </div>
    );
  } else if (selectedMeeting) {
    mainContent = (
      <MeetingWorkspace
        meeting={selectedMeeting}
        demoReadOnly={demoReadOnly}
        onReplaceActionItems={handleReplaceActionItems}
      />
    );
  }

  return (
    <>
      <AppShell
        health={health}
        healthError={healthError}
        authStatus={authStatus}
        loggingOut={loggingOut}
        onLogout={() => void handleLogout()}
        activeView={selectedMeetingId === null ? "home" : "meeting"}
        meetingCount={meetings.length}
        drawerOpen={drawerOpen}
        drawerOpener={drawerOpener}
        modalSuspended={pendingDelete !== null}
        onOpenDrawer={(trigger) => {
          setDrawerOpener(trigger ?? null);
          setDrawerOpen(true);
        }}
        onCloseDrawer={() => setDrawerOpen(false)}
        onNewMeeting={handleNewMeeting}
        drawerContent={
          <HistoryRail
            meetings={meetings}
            loading={meetingsLoading}
            loadError={meetingsError}
            selectedMeetingId={selectedMeetingId}
            searchQuery={searchQuery}
            demoReadOnly={demoReadOnly}
            onSearchChange={setSearchQuery}
            onSelectMeeting={(id) => void openMeeting(id)}
            onRequestDelete={(meeting) => setPendingDelete(meeting)}
            onRetryLoad={() => void refreshMeetings()}
          />
        }
      >
        {mainContent}
      </AppShell>

      <ConfirmDialog
        open={pendingDelete !== null}
        title="Delete meeting?"
        description={
          pendingDelete
            ? `Remove "${pendingDelete.title}" and its transcript from the server database. This cannot be undone.`
            : ""
        }
        confirmLabel="Delete meeting"
        busy={deleting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setPendingDelete(null)}
      />
    </>
  );
}

export default App;
