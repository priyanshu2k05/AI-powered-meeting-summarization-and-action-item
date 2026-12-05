import { useEffect, useRef, useState } from "react";
import { getExportUrl } from "../api/client";
import type {
  ActionItemEditInput,
  EvidenceSpan,
  MeetingDetailResponse,
} from "../types/api";
import { formatDateTime } from "../utils/format";
import { ActionItemsSection } from "./ActionItemsSection";
import { StatusBadge } from "./StatusBadge";
import { TranscriptPane } from "./TranscriptPane";
import "./MeetingWorkspace.css";

interface MeetingWorkspaceProps {
  meeting: MeetingDetailResponse;
  demoReadOnly?: boolean;
  onReplaceActionItems: (items: ActionItemEditInput[]) => Promise<void>;
}

interface ActiveEvidenceState {
  key: string;
  span: EvidenceSpan;
  label: string;
}

export function MeetingWorkspace({
  meeting,
  demoReadOnly = false,
  onReplaceActionItems,
}: MeetingWorkspaceProps) {
  const [activeEvidence, setActiveEvidence] =
    useState<ActiveEvidenceState | null>(null);
  const [highlightSeq, setHighlightSeq] = useState(0);
  const [mobileTab, setMobileTab] = useState<"results" | "transcript">(
    "results"
  );
  const [exportMenuOpen, setExportMenuOpen] = useState(false);

  const lastEvidenceTriggerRef = useRef<HTMLElement | null>(null);
  const exportWrapRef = useRef<HTMLDivElement | null>(null);
  const exportBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    setActiveEvidence(null);
    setMobileTab("results");
    setExportMenuOpen(false);
    lastEvidenceTriggerRef.current = null;
  }, [meeting.id]);

  useEffect(() => {
    if (!exportMenuOpen) {
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (
        exportWrapRef.current &&
        !exportWrapRef.current.contains(event.target as Node)
      ) {
        setExportMenuOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setExportMenuOpen(false);
        exportBtnRef.current?.focus();
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [exportMenuOpen]);

  const { analysis, transcript } = meeting;
  const totalExtracted =
    analysis.decisions.length + analysis.action_items.length;
  const needsCheckTotal =
    analysis.grounding_stats.decisions_ungrounded +
    analysis.grounding_stats.action_items_ungrounded +
    analysis.grounding_stats.owners_cleared;

  const handleShowEvidence = (
    key: string,
    span: EvidenceSpan,
    label: string,
    triggerEl?: HTMLElement | null
  ) => {
    const isDesktop = window.innerWidth >= 960;
    if (isDesktop && activeEvidence?.key === key) {
      setActiveEvidence(null);
      return;
    }

    lastEvidenceTriggerRef.current = triggerEl ?? null;
    setActiveEvidence({ key, span, label });
    setHighlightSeq((seq) => seq + 1);
    if (!isDesktop) {
      setMobileTab("transcript");
    }
  };

  const handleBackToItem = () => {
    setMobileTab("results");
    const target = lastEvidenceTriggerRef.current;
    if (target) {
      window.requestAnimationFrame(() => {
        target.focus();
        target.scrollIntoView({ block: "center" });
      });
    }
  };

  return (
    <article className="meeting-workspace" aria-labelledby="workspace-heading">
      <header className="meeting-workspace__header">
        <div className="meeting-workspace__title-block">
          <h1 id="workspace-heading" className="meeting-workspace__title">
            {meeting.title}
          </h1>
          <p className="meeting-workspace__meta tabular">
            {formatDateTime(meeting.created_at)} · {meeting.source_name} (
            {meeting.source_type})
          </p>
        </div>

        <div className="meeting-workspace__actions">
          {totalExtracted > 0 && (
            <StatusBadge
              tone={needsCheckTotal === 0 ? "verified" : "caution"}
              label={
                needsCheckTotal === 0
                  ? `${
                      analysis.grounding_stats.decisions_grounded +
                      analysis.grounding_stats.action_items_grounded
                    } quotes verified`
                  : `${needsCheckTotal} item${
                      needsCheckTotal === 1 ? "" : "s"
                    } to check`
              }
            />
          )}

          <div className="export-menu" ref={exportWrapRef}>
            <button
              ref={exportBtnRef}
              type="button"
              className="btn"
              aria-expanded={exportMenuOpen}
              aria-haspopup="menu"
              aria-controls="export-menu-list"
              onClick={() => setExportMenuOpen((prev) => !prev)}
            >
              <span>Export</span>
              <svg
                width="14"
                height="14"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M4 6L8 10L12 6"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            {exportMenuOpen && (
              <div
                id="export-menu-list"
                role="menu"
                className="export-menu__dropdown"
                aria-label="Export meeting notes"
              >
                <a
                  role="menuitem"
                  href={getExportUrl(meeting.id, "md")}
                  download
                  className="export-menu__item"
                  onClick={() => setExportMenuOpen(false)}
                >
                  Markdown (.md)
                </a>
                <a
                  role="menuitem"
                  href={getExportUrl(meeting.id, "pdf")}
                  download
                  className="export-menu__item"
                  onClick={() => setExportMenuOpen(false)}
                >
                  PDF report (.pdf)
                </a>
                <a
                  role="menuitem"
                  href={getExportUrl(meeting.id, "json")}
                  download
                  className="export-menu__item"
                  onClick={() => setExportMenuOpen(false)}
                >
                  Structured JSON (.json)
                </a>
              </div>
            )}
          </div>
        </div>
      </header>

      <div
        className="mobile-pane-tabs"
        role="tablist"
        aria-label="Meeting view sections"
      >
        <button
          type="button"
          role="tab"
          aria-selected={mobileTab === "results"}
          className="mobile-pane-tab"
          onClick={() => setMobileTab("results")}
        >
          Results
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mobileTab === "transcript"}
          className="mobile-pane-tab"
          onClick={() => setMobileTab("transcript")}
        >
          Transcript
        </button>
      </div>

      <div className="meeting-workspace__panes">
        <section
          className={`meeting-workspace__results ${
            mobileTab === "transcript" ? "pane-hidden-mobile" : ""
          }`}
          aria-label="Meeting results"
        >
          <div className="ledger-section">
            <h2>Summary</h2>
            <p className="summary-prose">{analysis.summary}</p>
          </div>

          <div className="ledger-section">
            <h2>Key Points</h2>
            {analysis.key_points.length > 0 ? (
              <ul className="plain-bullet-list">
                {analysis.key_points.map((point, idx) => (
                  <li key={idx}>{point}</li>
                ))}
              </ul>
            ) : (
              <p className="muted-copy">None recorded.</p>
            )}
          </div>

          <div className="ledger-section">
            <h2>Decisions</h2>
            {analysis.decisions.length > 0 ? (
              <ul className="ledger-list">
                {analysis.decisions.map((decision, idx) => {
                  const key = `decision-${idx}`;
                  const isActive = activeEvidence?.key === key;
                  return (
                    <li
                      key={`${idx}-${decision.text}`}
                      className={`ledger-row ${
                        isActive ? "ledger-row--active" : ""
                      }`}
                    >
                      <p className="decision-text">{decision.text}</p>
                      <p className="decision-quote">
                        &ldquo;{decision.evidence_quote}&rdquo;
                      </p>
                      <div className="decision-footer">
                        <StatusBadge
                          tone={decision.grounded ? "verified" : "caution"}
                          label={
                            decision.grounded
                              ? "Quote found in the transcript"
                              : "Needs checking"
                          }
                        />
                        {decision.evidence_span ? (
                          <button
                            type="button"
                            className="btn btn-evidence"
                            aria-pressed={isActive}
                            onClick={(e) =>
                              handleShowEvidence(
                                key,
                                decision.evidence_span!,
                                decision.text,
                                e.currentTarget
                              )
                            }
                          >
                            Show in transcript
                          </button>
                        ) : (
                          <span className="evidence-unavailable">
                            Couldn&apos;t locate the quote
                          </span>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="muted-copy">No decisions recorded.</p>
            )}
          </div>

          <div className="ledger-section">
            <ActionItemsSection
              key={meeting.id}
              items={analysis.action_items}
              demoReadOnly={demoReadOnly}
              activeEvidenceKey={activeEvidence?.key ?? null}
              onShowEvidence={handleShowEvidence}
              onReplaceItems={onReplaceActionItems}
            />
          </div>

          <div className="ledger-section">
            <h2>Open Questions</h2>
            {analysis.open_questions.length > 0 ? (
              <ul className="plain-bullet-list">
                {analysis.open_questions.map((question, idx) => (
                  <li key={idx}>{question}</li>
                ))}
              </ul>
            ) : (
              <p className="muted-copy">None.</p>
            )}
          </div>

          <div className="ledger-section">
            <h2>Next Meeting</h2>
            <p className={analysis.next_meeting ? "" : "muted-copy"}>
              {analysis.next_meeting ?? "Not mentioned."}
            </p>
          </div>
        </section>

        <div
          className={`meeting-workspace__transcript-col ${
            mobileTab === "results" ? "pane-hidden-mobile" : ""
          }`}
        >
          <TranscriptPane
            key={meeting.id}
            segments={transcript.segments}
            activeSpan={activeEvidence?.span ?? null}
            activeLabel={activeEvidence?.label ?? null}
            highlightSeq={highlightSeq}
            showMobileBackButton={activeEvidence !== null}
            onBackToItem={handleBackToItem}
          />
        </div>
      </div>
    </article>
  );
}
