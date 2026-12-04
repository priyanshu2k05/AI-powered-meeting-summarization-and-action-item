import { useRef, useState, type FormEvent } from "react";
import type { HealthResponse, JobStage, JobStatusResponse } from "../types/api";
import { formatFileSize } from "../utils/format";
import {
  SUPPORTED_AUDIO_EXTENSIONS,
  validateAudioFile,
  validateTranscriptFile,
} from "../utils/validation";
import "./IntakeSheet.css";

export type IntakeMode = "audio" | "transcript" | "pasted";

export type IntakeSubmission =
  | { kind: "audio"; file: File }
  | { kind: "transcript"; file: File }
  | { kind: "pasted"; text: string; sourceName: string };

interface IntakeSheetProps {
  health: HealthResponse | null;
  healthError: string | null;
  activeJob: JobStatusResponse | null;
  submitting: boolean;
  submitError: string | null;
  onClearError: () => void;
  onSubmit: (submission: IntakeSubmission) => void;
}

const PROCESSING_STAGES: JobStage[] = ["Transcribing", "Analyzing", "Saving"];

function getPreviewLines(content: string): {
  excerpt: string;
  lineCount: number;
  charCount: number;
} {
  const lines = content.split(/\r?\n/);
  const excerpt = lines.slice(0, 8).join("\n");
  return {
    excerpt,
    lineCount: lines.length,
    charCount: content.length,
  };
}

export function IntakeSheet({
  health,
  healthError,
  activeJob,
  submitting,
  submitError,
  onClearError,
  onSubmit,
}: IntakeSheetProps) {
  const [mode, setMode] = useState<IntakeMode>("audio");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioValidationError, setAudioValidationError] = useState<
    string | null
  >(null);

  const [transcriptFile, setTranscriptFile] = useState<File | null>(null);
  const [transcriptValidationError, setTranscriptValidationError] = useState<
    string | null
  >(null);
  const [transcriptPreview, setTranscriptPreview] = useState<{
    excerpt: string;
    lineCount: number;
    charCount: number;
  } | null>(null);

  const [pastedText, setPastedText] = useState("");
  const [pastedLabel, setPastedLabel] = useState("");

  const audioInputRef = useRef<HTMLInputElement | null>(null);
  const transcriptInputRef = useRef<HTMLInputElement | null>(null);

  const maxAudioMb = health?.max_audio_mb ?? 15;
  const isJobActive =
    submitting ||
    (activeJob !== null &&
      (activeJob.status === "queued" || activeJob.status === "running"));
  const canCallApi = !healthError && Boolean(health?.api_key_configured);

  const switchMode = (nextMode: IntakeMode) => {
    setMode(nextMode);
    onClearError();
  };

  const handleAudioChange = (file: File | null) => {
    onClearError();
    setAudioFile(file);
    if (!file) {
      setAudioValidationError(null);
      return;
    }
    setAudioValidationError(validateAudioFile(file, maxAudioMb));
  };

  const handleTranscriptChange = async (file: File | null) => {
    onClearError();
    setTranscriptFile(file);
    setTranscriptPreview(null);
    if (!file) {
      setTranscriptValidationError(null);
      return;
    }
    const err = validateTranscriptFile(file);
    if (err) {
      setTranscriptValidationError(err);
      return;
    }
    try {
      const text = await file.text();
      if (!text.trim()) {
        setTranscriptValidationError(
          "Selected transcript file contains no readable text."
        );
        return;
      }
      setTranscriptValidationError(null);
      setTranscriptPreview(getPreviewLines(text));
    } catch {
      setTranscriptValidationError("Could not read selected file as UTF-8 text.");
    }
  };

  let isReadyToSubmit = false;
  if (mode === "audio") {
    isReadyToSubmit = audioFile !== null && audioValidationError === null;
  } else if (mode === "transcript") {
    isReadyToSubmit =
      transcriptFile !== null && transcriptValidationError === null;
  } else {
    isReadyToSubmit = pastedText.trim().length > 0;
  }

  const handleFormSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!canCallApi || isJobActive || !isReadyToSubmit) {
      return;
    }
    if (mode === "audio" && audioFile) {
      onSubmit({ kind: "audio", file: audioFile });
    } else if (mode === "transcript" && transcriptFile) {
      onSubmit({ kind: "transcript", file: transcriptFile });
    } else if (mode === "pasted" && pastedText.trim()) {
      onSubmit({
        kind: "pasted",
        text: pastedText,
        sourceName: pastedLabel.trim() || "pasted_transcript",
      });
    }
  };

  const activeStageIndex = activeJob?.stage
    ? PROCESSING_STAGES.indexOf(activeJob.stage)
    : -1;

  return (
    <section className="intake-sheet" aria-labelledby="intake-heading">
      <div>
        <h1 id="intake-heading">New meeting note</h1>
        <p className="intake-sheet__lead">
          Upload an audio recording or transcript to extract verified decisions,
          action items, owners, and supporting quotes.
        </p>
      </div>

      <div
        className="intake-mode-tabs"
        role="tablist"
        aria-label="Meeting input method"
        onKeyDown={(event) => {
          if (isJobActive) return;
          const order: IntakeMode[] = ["audio", "transcript", "pasted"];
          const currentIdx = order.indexOf(mode);
          let nextIdx = -1;
          if (event.key === "ArrowRight") {
            nextIdx = (currentIdx + 1) % order.length;
          } else if (event.key === "ArrowLeft") {
            nextIdx = (currentIdx - 1 + order.length) % order.length;
          }
          if (nextIdx >= 0) {
            event.preventDefault();
            switchMode(order[nextIdx]);
            const tabs =
              event.currentTarget.querySelectorAll<HTMLButtonElement>(
                '[role="tab"]'
              );
            tabs[nextIdx]?.focus();
          }
        }}
      >
        <button
          type="button"
          role="tab"
          aria-selected={mode === "audio"}
          className="intake-mode-tab"
          disabled={isJobActive}
          onClick={() => switchMode("audio")}
        >
          Upload audio
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "transcript"}
          className="intake-mode-tab"
          disabled={isJobActive}
          onClick={() => switchMode("transcript")}
        >
          Upload transcript
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === "pasted"}
          className="intake-mode-tab"
          disabled={isJobActive}
          onClick={() => switchMode("pasted")}
        >
          Paste text
        </button>
      </div>

      <form className="intake-form" onSubmit={handleFormSubmit} noValidate>
        {mode === "audio" && (
          <div className="intake-field">
            <label htmlFor="audio-file-input" className="intake-label">
              Audio file (up to {maxAudioMb} MB)
            </label>
            <input
              ref={audioInputRef}
              id="audio-file-input"
              type="file"
              className="intake-file-input"
              accept={`${SUPPORTED_AUDIO_EXTENSIONS.join(",")},audio/*`}
              disabled={isJobActive}
              onChange={(event) =>
                handleAudioChange(event.target.files?.[0] ?? null)
              }
            />
            {audioFile && (
              <p className="intake-file-meta tabular">
                Selected: <strong>{audioFile.name}</strong> (
                {formatFileSize(audioFile.size)})
              </p>
            )}
            {audioValidationError && (
              <p className="intake-field-error" role="alert">
                {audioValidationError}
              </p>
            )}
          </div>
        )}

        {mode === "transcript" && (
          <div className="intake-field">
            <label htmlFor="transcript-file-input" className="intake-label">
              Transcript or subtitle file (.txt, .vtt, .srt)
            </label>
            <input
              ref={transcriptInputRef}
              id="transcript-file-input"
              type="file"
              className="intake-file-input"
              accept=".txt,.vtt,.srt,text/plain,text/vtt"
              disabled={isJobActive}
              onChange={(event) =>
                void handleTranscriptChange(event.target.files?.[0] ?? null)
              }
            />
            {transcriptFile && (
              <p className="intake-file-meta tabular">
                Selected: <strong>{transcriptFile.name}</strong> (
                {formatFileSize(transcriptFile.size)})
              </p>
            )}
            {transcriptValidationError && (
              <p className="intake-field-error" role="alert">
                {transcriptValidationError}
              </p>
            )}
            {transcriptPreview && (
              <div className="intake-preview">
                <p className="intake-preview__meta tabular">
                  Local preview: {transcriptPreview.lineCount} lines,{" "}
                  {transcriptPreview.charCount.toLocaleString()} characters
                </p>
                <pre className="intake-preview__box">
                  {transcriptPreview.excerpt}
                </pre>
              </div>
            )}
          </div>
        )}

        {mode === "pasted" && (
          <>
            <div className="intake-field">
              <label htmlFor="pasted-source-name" className="intake-label">
                Note label (optional)
              </label>
              <input
                id="pasted-source-name"
                type="text"
                className="intake-text-input"
                placeholder="e.g., Weekly sprint sync"
                value={pastedLabel}
                disabled={isJobActive}
                onChange={(event) => {
                  onClearError();
                  setPastedLabel(event.target.value);
                }}
              />
            </div>

            <div className="intake-field">
              <div className="intake-label-row">
                <label htmlFor="pasted-transcript" className="intake-label">
                  Meeting transcript
                </label>
                <span className="intake-char-count tabular">
                  {pastedText.trim().length.toLocaleString()} chars
                </span>
              </div>
              <textarea
                id="pasted-transcript"
                rows={8}
                className="intake-textarea"
                placeholder="Priya: Let's launch the beta on July 10.&#10;Rahul: I'll fix the login bug by Wednesday."
                value={pastedText}
                disabled={isJobActive}
                onChange={(event) => {
                  onClearError();
                  setPastedText(event.target.value);
                }}
              />
            </div>
          </>
        )}

        {submitError && (
          <div className="intake-error-banner" role="alert">
            <span>{submitError}</span>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={onClearError}
            >
              Dismiss
            </button>
          </div>
        )}

        {isJobActive && (
          <div className="job-tracker" role="status" aria-live="polite">
            <p className="job-tracker__title">
              {submitting
                ? "Starting processing job..."
                : activeJob?.stage
                  ? `${activeJob.stage}...`
                  : "Queued for processing..."}
            </p>
            <ol className="job-stages">
              {PROCESSING_STAGES.map((stage, idx) => {
                const isDone =
                  activeStageIndex > idx && activeJob?.status === "running";
                const isCurrent = activeStageIndex === idx;
                return (
                  <li
                    key={stage}
                    className={`job-stage ${
                      isCurrent
                        ? "job-stage--active"
                        : isDone
                          ? "job-stage--done"
                          : ""
                    }`}
                  >
                    <span className="job-stage__dot" aria-hidden="true" />
                    <span>{stage}</span>
                  </li>
                );
              })}
            </ol>
          </div>
        )}

        <div className="intake-actions">
          <button
            type="submit"
            className="btn btn-primary"
            disabled={!canCallApi || isJobActive || !isReadyToSubmit}
          >
            {isJobActive
              ? "Processing..."
              : mode === "audio"
                ? "Transcribe & summarize"
                : "Analyze transcript"}
          </button>

          {!canCallApi && (
            <p className="intake-disabled-note">
              {healthError
                ? "Start the local API server to process new meetings."
                : "Add GEMINI_API_KEY in your .env file and restart the server to process new meetings."}
            </p>
          )}
        </div>

        <p className="intake-sheet__privacy">
          Audio and transcript text are sent to Google&apos;s Gemini API for
          processing; saved notes remain in your local SQLite database.
        </p>
      </form>
    </section>
  );
}
