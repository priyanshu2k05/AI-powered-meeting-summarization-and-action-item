import type { MeetingSummaryRow } from "../types/api";
import { formatShortDate } from "../utils/format";
import { getRecentMeetings } from "../utils/uiHelpers";
import "./RecentNotes.css";

interface RecentNotesProps {
  meetings: MeetingSummaryRow[];
  loading: boolean;
  onSelectMeeting: (meetingId: number) => void;
  onOpenHistory: (trigger?: HTMLElement | null) => void;
}

export function RecentNotes({
  meetings,
  loading,
  onSelectMeeting,
  onOpenHistory,
}: RecentNotesProps) {
  const recent = getRecentMeetings(meetings, 4);

  return (
    <section className="recent-notes" aria-labelledby="recent-notes-heading">
      <div className="recent-notes__header">
        <div>
          <h2 id="recent-notes-heading">Recent notes</h2>
          <p className="recent-notes__subtitle">
            Reopen a processed meeting directly from your local archive.
          </p>
        </div>
        {meetings.length > 0 && (
          <button
            type="button"
            className="btn tabular"
            onClick={(e) => onOpenHistory(e.currentTarget)}
          >
            View all ({meetings.length})
          </button>
        )}
      </div>

      {loading && meetings.length === 0 ? (
        <p className="recent-notes__empty" role="status">
          Loading recent notes...
        </p>
      ) : recent.length === 0 ? (
        <p className="recent-notes__empty">
          No saved notes yet. Once you process a recording or transcript above,
          it will appear here.
        </p>
      ) : (
        <ul className="recent-notes__list">
          {recent.map((meeting) => (
            <li key={meeting.id} className="recent-note-row">
              <div className="recent-note-row__info">
                <span className="recent-note-row__title">{meeting.title}</span>
                <span className="recent-note-row__meta tabular">
                  {formatShortDate(meeting.created_at)} · {meeting.source_type}{" "}
                  · {meeting.source_name}
                </span>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => onSelectMeeting(meeting.id)}
              >
                Open
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
