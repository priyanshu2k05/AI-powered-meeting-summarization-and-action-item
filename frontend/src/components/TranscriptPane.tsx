import { useEffect, useRef } from "react";
import type { EvidenceSpan, TranscriptSegment } from "../types/api";
import { sliceSegmentsWithSpan } from "../utils/evidence";
import { formatSegmentTimestamp } from "../utils/format";
import "./TranscriptPane.css";

interface TranscriptPaneProps {
  segments: TranscriptSegment[];
  activeSpan: EvidenceSpan | null;
  activeLabel: string | null;
  highlightSeq: number;
  showMobileBackButton?: boolean;
  onBackToItem?: () => void;
}

export function TranscriptPane({
  segments,
  activeSpan,
  activeLabel,
  highlightSeq,
  showMobileBackButton = false,
  onBackToItem,
}: TranscriptPaneProps) {
  const markRef = useRef<HTMLElement | null>(null);
  const lines = sliceSegmentsWithSpan(segments, activeSpan);

  useEffect(() => {
    if (!activeSpan || !markRef.current) {
      return;
    }
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    markRef.current.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "center",
    });
  }, [activeSpan, highlightSeq]);

  let assignedFirstMark = false;

  return (
    <section
      className="transcript-pane"
      aria-label="Meeting transcript"
    >
      <div className="transcript-pane__header">
        <div>
          <h3>Transcript</h3>
          <p className="transcript-pane__count tabular">
            {segments.length} segments
          </p>
        </div>

        {showMobileBackButton && onBackToItem && (
          <button
            type="button"
            className="btn transcript-pane__back-btn"
            onClick={onBackToItem}
          >
            Back to item
          </button>
        )}
      </div>

      {activeSpan && activeLabel && (
        <div className="transcript-pane__active-note" role="status">
          Highlighting evidence for: <strong>{activeLabel}</strong>
        </div>
      )}

      <div className="transcript-pane__body">
        {lines.map((line) => {
          const ts = formatSegmentTimestamp(line.start);
          return (
            <p
              key={line.index}
              className={`transcript-line ${
                line.hasHighlight ? "transcript-line--matched" : ""
              }`}
            >
              {ts && <span className="transcript-line__ts tabular">{ts}</span>}
              {line.speaker && (
                <span className="transcript-line__speaker">{line.speaker}: </span>
              )}
              <span>
                {line.parts.map((part, partIdx) => {
                  if (!part.highlighted) {
                    return <span key={partIdx}>{part.text}</span>;
                  }
                  const shouldAttachRef = !assignedFirstMark;
                  if (shouldAttachRef) {
                    assignedFirstMark = true;
                  }
                  return (
                    <mark
                      key={partIdx}
                      ref={shouldAttachRef ? markRef : undefined}
                      className="evidence-mark"
                    >
                      {part.text}
                    </mark>
                  );
                })}
              </span>
            </p>
          );
        })}
      </div>
    </section>
  );
}
