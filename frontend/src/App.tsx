import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiClientError,
  createAudioJob,
  createPastedTextJob,
  createTranscriptFileJob,
  deleteMeeting,
  getHealth,
  getJobStatus,
  getMeetingDetail,
  listMeetings,
  replaceActionItems,
} from "./api/client";
import { AppShell } from "./components/AppShell";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { HeroSection } from "./components/HeroSection";
import { HistoryRail } from "./components/HistoryRail";
import { IntakeSheet, type IntakeSubmission } from "./components/IntakeSheet";
import { MeetingWorkspace } from "./components/MeetingWorkspace";
import { RecentNotes } from "./components/RecentNotes";
import type {
  ActionItemEditInput,
  HealthResponse,
  JobStatusResponse,
  MeetingDetailResponse,
  MeetingSummaryRow,
} from "./types/api";

function getUserErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiClientError) {
    return error.message;
  }
  return fallback;
}

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [meetings, setMeetings] = useState<MeetingSummaryRow[]>([]);
  const [meetingsLoading, setMeetingsLoading] = useState(true);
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

  const refreshMeetings = useCallback(async (signal?: AbortSignal) => {
    setMeetingsLoading(true);
    try {
      const rows = await listMeetings(signal);
      setMeetings(rows);
      setMeetingsError(null);
    } catch (error: unknown) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setMeetingsError(
        getUserErrorMessage(error, "Could not load saved meetings.")
      );
    } finally {
      setMeetingsLoading(false);
    }
  }, []);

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
        setSelectedMeeting(null);
        setMeetingError(
          getUserErrorMessage(error, "Could not load this meeting.")
        );
      } finally {
        setMeetingLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    const controller = new AbortController();

    getHealth(controller.signal)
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
          "Could not reach the local API server. Start FastAPI on 127.0.0.1:8000 to process or open meetings."
        );
      });

    void refreshMeetings(controller.signal);

    return () => controller.abort();
  }, [refreshMeetings]);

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
  }, [activeJob, openMeeting, refreshMeetings]);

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
    const updated = await replaceActionItems(selectedMeeting.id, nextItems);
    setSelectedMeeting(updated);
    setMeetings((prev) =>
      prev.map((row) =>
        row.id === updated.id
          ? { ...row, updated_at: updated.updated_at, title: updated.title }
          : row
      )
    );
  };

  let mainContent;
  if (selectedMeetingId === null) {
    mainContent = (
      <>
        <HeroSection onStartNewNote={handleFocusIntake} />

        <IntakeSheet
          health={health}
          healthError={healthError}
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
        onReplaceActionItems={handleReplaceActionItems}
      />
    );
  }

  return (
    <>
      <AppShell
        health={health}
        healthError={healthError}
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
            ? `Remove "${pendingDelete.title}" and its transcript from your local database. This cannot be undone.`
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
