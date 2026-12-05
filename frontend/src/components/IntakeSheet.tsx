import { useRef, useState, type DragEvent, type FormEvent } from "react";
import type { HealthResponse, JobStage, JobStatusResponse } from "../types/api";
import { formatFileSize } from "../utils/format";
import { getIntakeWriteControls } from "../utils/auth";
import { extractDroppedFile } from "../utils/uiHelpers";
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
  demoReadOnly?: boolean;
  deployedMode?: boolean;
  activeJob: JobStatusResponse | null;
  submitting: boolean;
  submitError: string | null;
  sectionRef?: React.RefObject<HTMLElement | null>;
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
  demoReadOnly = false,
  deployedMode = false,
  activeJob,
  submitting,
  submitError,
  sectionRef,
  onClearError,
  onSubmit,
}: IntakeSheetProps) {
  const [mode, setMode] = useState<IntakeMode>("audio");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [audioValidationError, setAudioValidationError] = useState<
    string | null
  >(null);
  const [audioDragOver, setAudioDragOver] = useState(false);

  const [transcriptFile, setTranscriptFile] = useState<File | null>(null);
  const [transcriptValidationError, setTranscriptValidationError] = useState<
    string | null
  >(null);
  const [transcriptPreview, setTranscriptPreview] = useState<{
    excerpt: string;
    lineCount: number;
    charCount: number;
  } | null>(null);
  const [transcriptDragOver, setTranscriptDragOver] = useState(false);

  const [pastedText, setPastedText] = useState("");
  const [pastedLabel, setPastedLabel] = useState("");

  const audioInputRef = useRef<HTMLInputElement | null>(null);
  const transcriptInputRef = useRef<HTMLInputElement | null>(null);

  const maxAudioMb = health?.max_audio_mb ?? 15;
  const isJobActive =
    submitting ||
    (activeJob !== null &&
      (activeJob.status === "queued" || activeJob.status === "running"));
  const canCallApi =
    !demoReadOnly && !healthError && Boolean(health?.api_key_configured);

  const switchMode = (nextMode: IntakeMode) => {
    setMode(nextMode);
    onClearError();
  };

  const handleAudioChange = (file: File | null) => {
    onClearError();
    setAudioFile(file);
    if (!file) {
      setAudioValidationError(null);
      if (audioInputRef.current) {
        audioInputRef.current.value = "";
      }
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
      if (transcriptInputRef.current) {
        transcriptInputRef.current.value = "";
      }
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

  const handleAudioDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setAudioDragOver(false);
    if (inputsDisabled) {
      return;
    }
    const dropped = extractDroppedFile(event.dataTransfer.files);
    if (dropped) {
      handleAudioChange(dropped);
    }
  };

  const handleTranscriptDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setTranscriptDragOver(false);
    if (inputsDisabled) {
      return;
    }
    const dropped = extractDroppedFile(event.dataTransfer.files);
    if (dropped) {
      void handleTranscriptChange(dropped);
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

  const { inputsDisabled, submitDisabled } = getIntakeWriteControls({
    demoReadOnly,
    healthError,
    apiKeyConfigured: Boolean(health?.api_key_configured),
    isJobActive,
    isReadyToSubmit,
  });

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
    <section
      ref={sectionRef}
      id="intake-panel"
      tabIndex={-1}
      className="intake-sheet"
      aria-labelledby="intake-heading"
    >
      <div className="intake-sheet__head">
        <h2 id="intake-heading">Start a meeting note</h2>
        <p className="intake-sheet__lead">
          Choose an audio file, subtitle transcript, or pasted conversation to
          generate verified notes.
        </p>
      </div>

      <div
        className="intake-mode-tabs"
        role="tablist"
        aria-label="Meeting input method"
        onKeyDown={(event) => {
          if (isJobActive) {
            return;
          }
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
            <div
              className={`drop-zone-wrap ${
                audioDragOver ? "drop-zone-wrap--active" : ""
              } ${inputsDisabled ? "drop-zone-wrap--disabled" : ""}`}
              onDragEnter={(e) => {
                e.preventDefault();
                if (!inputsDisabled) setAudioDragOver(true);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                if (!inputsDisabled) setAudioDragOver(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setAudioDragOver(false);
              }}
              onDrop={handleAudioDrop}
            >
              <input
                ref={audioInputRef}
                id="audio-file-input"
                type="file"
                className="sr-only drop-zone__native-input"
                accept={`${SUPPORTED_AUDIO_EXTENSIONS.join(",")},audio/*`}
                disabled={inputsDisabled}
                onChange={(event) =>
                  handleAudioChange(event.target.files?.[0] ?? null)
                }
              />
              <label htmlFor="audio-file-input" className="drop-zone">
                <span className="drop-zone__icon" aria-hidden="true">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                    <path
                      d="M12 15V4M12 4L7.5 8.5M12 4L16.5 8.5"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                    <path
                      d="M4 15.5V17C4 18.7 5.3 20 7 20H17C18.7 20 20 18.7 20 17V15.5"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
                <span className="drop-zone__title">
                  Drop a recording here, or choose an audio file
                </span>
                <span className="drop-zone__hint tabular">
                  WAV, MP3, MPEG, M4A, OGG, FLAC, AAC, OPUS, WEBM · up to{" "}
                  {maxAudioMb} MB
                </span>
              </label>
            </div>

            {audioFile && (
              <div className="file-chip">
                <div className="file-chip__info">
                  <span className="file-chip__name">{audioFile.name}</span>
                  <span className="file-chip__size tabular">
                    {formatFileSize(audioFile.size)}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn btn-sm-pill"
                  disabled={inputsDisabled}
                  aria-label={`Remove ${audioFile.name}`}
                  onClick={() => handleAudioChange(null)}
                >
                  Remove file
                </button>
              </div>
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
            <div
              className={`drop-zone-wrap ${
                transcriptDragOver ? "drop-zone-wrap--active" : ""
              } ${inputsDisabled ? "drop-zone-wrap--disabled" : ""}`}
              onDragEnter={(e) => {
                e.preventDefault();
                if (!inputsDisabled) setTranscriptDragOver(true);
              }}
              onDragOver={(e) => {
                e.preventDefault();
                if (!inputsDisabled) setTranscriptDragOver(true);
              }}
              onDragLeave={(e) => {
                e.preventDefault();
                setTranscriptDragOver(false);
              }}
              onDrop={handleTranscriptDrop}
            >
              <input
                ref={transcriptInputRef}
                id="transcript-file-input"
                type="file"
                className="sr-only drop-zone__native-input"
                accept=".txt,.vtt,.srt,text/plain,text/vtt"
                disabled={inputsDisabled}
                onChange={(event) =>
                  void handleTranscriptChange(event.target.files?.[0] ?? null)
                }
              />
              <label htmlFor="transcript-file-input" className="drop-zone">
                <span className="drop-zone__icon" aria-hidden="true">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
                    <path
                      d="M7 4H14L19 9V19C19 19.6 18.6 20 18 20H7C6.4 20 6 19.6 6 19V5C6 4.4 6.4 4 7 4Z"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinejoin="round"
                    />
                    <path
                      d="M9.5 13H15.5M9.5 16.5H13.5"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
                <span className="drop-zone__title">
                  Drop a transcript here, or browse files
                </span>
                <span className="drop-zone__hint">
                  Supports .txt, .vtt, and .srt subtitles with instant local
                  preview
                </span>
              </label>
            </div>

            {transcriptFile && (
              <div className="file-chip">
                <div className="file-chip__info">
                  <span className="file-chip__name">{transcriptFile.name}</span>
                  <span className="file-chip__size tabular">
                    {formatFileSize(transcriptFile.size)}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn btn-sm-pill"
                  disabled={inputsDisabled}
                  aria-label={`Remove ${transcriptFile.name}`}
                  onClick={() => void handleTranscriptChange(null)}
                >
                  Remove file
                </button>
              </div>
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
                disabled={inputsDisabled}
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
                disabled={inputsDisabled}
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
            disabled={submitDisabled}
          >
            {isJobActive
              ? "Processing..."
              : mode === "audio"
                ? "Transcribe & summarize"
                : "Analyze transcript"}
          </button>

          {!canCallApi && (
            <p className="intake-disabled-note">
              {demoReadOnly
                ? "Read-only demo mode is enabled; creating new meetings is disabled."
                : healthError
                  ? "Start the local API server to process new meetings."
                  : deployedMode
                    ? "GEMINI_API_KEY is not configured on the server to process new meetings."
                    : "Add GEMINI_API_KEY in your .env file and restart the server to process new meetings."}
            </p>
          )}
        </div>

        <p className="intake-sheet__privacy">
          {deployedMode
            ? "Temporary server storage only (cleared on spin-down or restart). Uploaded audio and transcripts are sent to Google's Gemini API (free-tier terms may allow review of inputs); do not upload confidential recordings."
            : "Audio and transcript text are sent to Google's Gemini API for processing; saved notes remain in your local SQLite database."}
        </p>
      </form>
    </section>
  );
}
