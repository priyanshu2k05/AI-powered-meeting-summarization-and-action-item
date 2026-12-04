import type { MeetingDetailResponse } from "../types/api";
import { formatDateTime, formatSegmentTimestamp } from "../utils/format";

interface MeetingPreviewShellProps {
  meeting: MeetingDetailResponse;
}

export function MeetingPreviewShell({ meeting }: MeetingPreviewShellProps) {
  const { analysis, transcript } = meeting;

  return (
    <article className="meeting-shell" aria-labelledby="workspace-heading">
      <header className="meeting-shell__header">
        <div>
          <h1 id="workspace-heading">{meeting.title}</h1>
          <p className="meeting-shell__meta tabular">
            {formatDateTime(meeting.created_at)} · {meeting.source_name} (
            {meeting.source_type})
          </p>
        </div>
        <span className="status-badge status-badge--verified tabular">
          {analysis.grounding_stats.decisions_grounded +
            analysis.grounding_stats.action_items_grounded}{" "}
          grounded items
        </span>
      </header>

      <div className="meeting-shell__panes">
        <section
          className="meeting-shell__results"
          aria-label="Meeting results summary"
        >
          <div className="meeting-shell__section">
            <h2>Summary</h2>
            <p>{analysis.summary}</p>
          </div>

          <div className="meeting-shell__section">
            <h2>Extracted Overview</h2>
            <p className="muted-copy tabular">
              {analysis.decisions.length} decisions ·{" "}
              {analysis.action_items.length} action items ·{" "}
              {analysis.open_questions.length} open questions
            </p>
            <p className="muted-copy">
              Interactive Decisions, inline Action Item editing, Evidence Trail
              highlighting, and Markdown / PDF / JSON exports arrive in Phase
              R4.
            </p>
          </div>
        </section>

        <section
          className="meeting-shell__transcript"
          aria-label="Transcript pane"
        >
          <h3>Transcript ({transcript.segments.length} segments)</h3>
          <div className="transcript-lines">
            {transcript.segments.map((seg, idx) => {
              const ts = formatSegmentTimestamp(seg.start);
              return (
                <p key={idx} className="muted-copy">
                  {ts && <span className="tabular">[{ts}] </span>}
                  {seg.speaker && <strong>{seg.speaker}: </strong>}
                  {seg.text}
                </p>
              );
            })}
          </div>
        </section>
      </div>
    </article>
  );
}
