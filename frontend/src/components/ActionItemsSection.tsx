import { useState, type FormEvent } from "react";
import type {
  ActionItemEditInput,
  ActionItemResponse,
  EvidenceSpan,
  PriorityLevel,
} from "../types/api";
import { canEditOrAddActionItem } from "../utils/auth";
import {
  filterActionItems,
  needsVerification,
  toReplacementPayload,
  type ActionItemFilter,
} from "../utils/evidence";
import { StatusBadge } from "./StatusBadge";
import "./ActionItemsSection.css";

interface ActionItemsSectionProps {
  items: ActionItemResponse[];
  demoReadOnly?: boolean;
  activeEvidenceKey: string | null;
  onShowEvidence: (
    key: string,
    span: EvidenceSpan,
    label: string,
    triggerEl?: HTMLElement | null
  ) => void;
  onReplaceItems: (items: ActionItemEditInput[]) => Promise<void>;
}

const PRIORITY_LABELS: Record<PriorityLevel, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  not_stated: "Not stated",
};

interface EditDraft {
  task: string;
  owner: string;
  deadlineText: string;
  priority: PriorityLevel;
}

function emptyDraft(): EditDraft {
  return {
    task: "",
    owner: "",
    deadlineText: "",
    priority: "not_stated",
  };
}

export function ActionItemsSection({
  items,
  demoReadOnly = false,
  activeEvidenceKey,
  onShowEvidence,
  onReplaceItems,
}: ActionItemsSectionProps) {
  const [filter, setFilter] = useState<ActionItemFilter>("all");
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<EditDraft>(emptyDraft());
  const [addingNew, setAddingNew] = useState(false);
  const [newDraft, setNewDraft] = useState<EditDraft>(emptyDraft());

  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [undoSnapshot, setUndoSnapshot] = useState<{
    task: string;
    owner: string | null;
    deadline_text: string | null;
    priority: PriorityLevel;
    index: number;
  } | null>(null);

  const visibleRows = filterActionItems(items, filter);
  const unassignedCount = items.filter((i) => i.owner === null).length;
  const needsCheckCount = items.filter((i) => needsVerification(i)).length;

  const startEditing = (index: number, item: ActionItemResponse) => {
    setSaveError(null);
    setSaveMessage(null);
    setAddingNew(false);
    setEditingIndex(index);
    setEditDraft({
      task: item.task,
      owner: item.owner ?? "",
      deadlineText: item.deadline_text ?? "",
      priority: item.priority,
    });
  };

  const handleSaveEdit = async (event: FormEvent, index: number) => {
    event.preventDefault();
    const cleanTask = editDraft.task.trim();
    if (!cleanTask) {
      setSaveError("Task cannot be empty.");
      return;
    }

    const nextPayload = toReplacementPayload(items);
    nextPayload[index] = {
      source_index: index,
      task: cleanTask,
      owner: editDraft.owner.trim() || null,
      deadline_text: editDraft.deadlineText.trim() || null,
      priority: editDraft.priority,
    };

    setSaving(true);
    setSaveError(null);
    try {
      await onReplaceItems(nextPayload);
      setEditingIndex(null);
      setSaveMessage("Changes saved.");
      setUndoSnapshot(null);
    } catch (error: unknown) {
      setSaveError(
        error instanceof Error ? error.message : "Could not save changes."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteRow = async (index: number, item: ActionItemResponse) => {
    const nextPayload = toReplacementPayload(items).filter(
      (_, i) => i !== index
    );

    setSaving(true);
    setSaveError(null);
    setSaveMessage(null);
    try {
      await onReplaceItems(nextPayload);
      if (editingIndex === index) {
        setEditingIndex(null);
      }
      setUndoSnapshot({
        task: item.task,
        owner: item.owner,
        deadline_text: item.deadline_text,
        priority: item.priority,
        index,
      });
    } catch (error: unknown) {
      setSaveError(
        error instanceof Error ? error.message : "Could not delete action item."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleUndoDelete = async () => {
    if (!undoSnapshot) {
      return;
    }
    const base = toReplacementPayload(items);
    const restored: ActionItemEditInput = {
      source_index: null,
      task: undoSnapshot.task,
      owner: undoSnapshot.owner,
      deadline_text: undoSnapshot.deadline_text,
      priority: undoSnapshot.priority,
    };
    const insertAt = Math.min(undoSnapshot.index, base.length);
    const nextPayload = [
      ...base.slice(0, insertAt),
      restored,
      ...base.slice(insertAt),
    ];

    setSaving(true);
    setSaveError(null);
    try {
      await onReplaceItems(nextPayload);
      setUndoSnapshot(null);
      setSaveMessage("Action item restored.");
    } catch (error: unknown) {
      setSaveError(
        error instanceof Error ? error.message : "Could not restore item."
      );
    } finally {
      setSaving(false);
    }
  };

  const handleAddSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const cleanTask = newDraft.task.trim();
    if (!cleanTask) {
      setSaveError("Task cannot be empty.");
      return;
    }

    const nextPayload: ActionItemEditInput[] = [
      ...toReplacementPayload(items),
      {
        source_index: null,
        task: cleanTask,
        owner: newDraft.owner.trim() || null,
        deadline_text: newDraft.deadlineText.trim() || null,
        priority: newDraft.priority,
      },
    ];

    setSaving(true);
    setSaveError(null);
    try {
      await onReplaceItems(nextPayload);
      setAddingNew(false);
      setNewDraft(emptyDraft());
      setSaveMessage("Action item added.");
      setUndoSnapshot(null);
    } catch (error: unknown) {
      setSaveError(
        error instanceof Error ? error.message : "Could not add action item."
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="action-items-section">
      <div className="action-items-header">
        <h2>Action Items</h2>
        {canEditOrAddActionItem(demoReadOnly) && (
          <button
            type="button"
            className="btn"
            disabled={saving || addingNew}
            onClick={() => {
              setEditingIndex(null);
              setSaveError(null);
              setSaveMessage(null);
              setNewDraft(emptyDraft());
              setAddingNew(true);
            }}
          >
            + Add action item
          </button>
        )}
      </div>

      <div
        className="action-filters"
        role="group"
        aria-label="Filter action items"
      >
        <button
          type="button"
          className="action-filter-btn tabular"
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
        >
          All ({items.length})
        </button>
        <button
          type="button"
          className="action-filter-btn tabular"
          aria-pressed={filter === "unassigned"}
          onClick={() => setFilter("unassigned")}
        >
          Unassigned ({unassignedCount})
        </button>
        <button
          type="button"
          className="action-filter-btn tabular"
          aria-pressed={filter === "needs_checking"}
          onClick={() => setFilter("needs_checking")}
        >
          Needs checking ({needsCheckCount})
        </button>
      </div>

      {saveError && (
        <div className="inline-feedback inline-feedback--error" role="alert">
          {saveError}
        </div>
      )}

      {saveMessage && (
        <div className="inline-feedback inline-feedback--ok" role="status">
          {saveMessage}
        </div>
      )}

      {undoSnapshot && (
        <div className="undo-banner" role="status">
          <span>Removed &ldquo;{undoSnapshot.task}&rdquo;.</span>
          <div className="undo-banner__actions">
            <button
              type="button"
              className="btn"
              disabled={saving}
              onClick={() => void handleUndoDelete()}
            >
              Undo
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={saving}
              onClick={() => setUndoSnapshot(null)}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {addingNew && (
        <form
          className="action-edit-form"
          onSubmit={(e) => void handleAddSubmit(e)}
          noValidate
        >
          <h3>New action item</h3>
          <div className="action-edit-grid">
            <div className="action-edit-field action-edit-field--full">
              <label htmlFor="new-item-task">Task</label>
              <input
                id="new-item-task"
                type="text"
                value={newDraft.task}
                disabled={saving}
                onChange={(e) =>
                  setNewDraft((d) => ({ ...d, task: e.target.value }))
                }
              />
            </div>

            <div className="action-edit-field">
              <label htmlFor="new-item-owner">Owner (blank = Unassigned)</label>
              <input
                id="new-item-owner"
                type="text"
                value={newDraft.owner}
                disabled={saving}
                onChange={(e) =>
                  setNewDraft((d) => ({ ...d, owner: e.target.value }))
                }
              />
            </div>

            <div className="action-edit-field">
              <label htmlFor="new-item-deadline">Deadline text</label>
              <input
                id="new-item-deadline"
                type="text"
                value={newDraft.deadlineText}
                disabled={saving}
                onChange={(e) =>
                  setNewDraft((d) => ({ ...d, deadlineText: e.target.value }))
                }
              />
            </div>

            <div className="action-edit-field">
              <label htmlFor="new-item-priority">Priority</label>
              <select
                id="new-item-priority"
                value={newDraft.priority}
                disabled={saving}
                onChange={(e) =>
                  setNewDraft((d) => ({
                    ...d,
                    priority: e.target.value as PriorityLevel,
                  }))
                }
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
                <option value="not_stated">Not stated</option>
              </select>
            </div>
          </div>

          <div className="action-edit-buttons">
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : "Add item"}
            </button>
            <button
              type="button"
              className="btn"
              disabled={saving}
              onClick={() => setAddingNew(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {visibleRows.length === 0 ? (
        <p className="muted-copy">
          {items.length === 0
            ? "No action items recorded."
            : "No action items match this filter."}
        </p>
      ) : (
        <ul className="ledger-list">
          {visibleRows.map(({ item, originalIndex }) => {
            const evidenceKey = `action-${originalIndex}`;
            const isActiveEvidence = activeEvidenceKey === evidenceKey;
            const isEditing = editingIndex === originalIndex;
            const isVerified = !needsVerification(item);

            return (
              <li
                key={`${originalIndex}-${item.task}`}
                className={`ledger-row ${
                  isActiveEvidence ? "ledger-row--active" : ""
                }`}
              >
                {isEditing ? (
                  <form
                    className="action-edit-form"
                    onSubmit={(e) => void handleSaveEdit(e, originalIndex)}
                    noValidate
                  >
                    <div className="action-edit-grid">
                      <div className="action-edit-field action-edit-field--full">
                        <label htmlFor={`edit-task-${originalIndex}`}>Task</label>
                        <input
                          id={`edit-task-${originalIndex}`}
                          type="text"
                          value={editDraft.task}
                          disabled={saving}
                          onChange={(e) =>
                            setEditDraft((d) => ({
                              ...d,
                              task: e.target.value,
                            }))
                          }
                        />
                      </div>

                      <div className="action-edit-field">
                        <label htmlFor={`edit-owner-${originalIndex}`}>
                          Owner (blank = Unassigned)
                        </label>
                        <input
                          id={`edit-owner-${originalIndex}`}
                          type="text"
                          value={editDraft.owner}
                          disabled={saving}
                          onChange={(e) =>
                            setEditDraft((d) => ({
                              ...d,
                              owner: e.target.value,
                            }))
                          }
                        />
                      </div>

                      <div className="action-edit-field">
                        <label htmlFor={`edit-deadline-${originalIndex}`}>
                          Deadline text
                        </label>
                        <input
                          id={`edit-deadline-${originalIndex}`}
                          type="text"
                          value={editDraft.deadlineText}
                          disabled={saving}
                          onChange={(e) =>
                            setEditDraft((d) => ({
                              ...d,
                              deadlineText: e.target.value,
                            }))
                          }
                        />
                      </div>

                      <div className="action-edit-field">
                        <label htmlFor={`edit-priority-${originalIndex}`}>
                          Priority
                        </label>
                        <select
                          id={`edit-priority-${originalIndex}`}
                          value={editDraft.priority}
                          disabled={saving}
                          onChange={(e) =>
                            setEditDraft((d) => ({
                              ...d,
                              priority: e.target.value as PriorityLevel,
                            }))
                          }
                        >
                          <option value="high">High</option>
                          <option value="medium">Medium</option>
                          <option value="low">Low</option>
                          <option value="not_stated">Not stated</option>
                        </select>
                      </div>
                    </div>

                    <div className="action-edit-buttons">
                      <button
                        type="submit"
                        className="btn btn-primary"
                        disabled={saving}
                      >
                        {saving ? "Saving..." : "Save changes"}
                      </button>
                      <button
                        type="button"
                        className="btn"
                        disabled={saving}
                        onClick={() => setEditingIndex(null)}
                      >
                        Cancel
                      </button>
                    </div>
                  </form>
                ) : (
                  <div className="action-row-content">
                    <div className="action-row-main">
                      <p className="action-row-task">{item.task}</p>
                      <dl className="action-row-meta">
                        <div>
                          <dt>Owner</dt>
                          <dd>
                            {item.owner ?? "Unassigned"}
                            {item.owner_cleared && (
                              <span className="action-row-note">
                                {" "}
                                (name not in transcript)
                              </span>
                            )}
                          </dd>
                        </div>
                        <div>
                          <dt>Deadline</dt>
                          <dd>{item.deadline_text ?? "Not stated"}</dd>
                        </div>
                        <div>
                          <dt>Priority</dt>
                          <dd>{PRIORITY_LABELS[item.priority]}</dd>
                        </div>
                      </dl>
                    </div>

                    <div className="action-row-footer">
                      <div className="action-row-badges">
                        <StatusBadge
                          tone={isVerified ? "verified" : "caution"}
                          label={
                            isVerified
                              ? "Quote found in the transcript"
                              : "Needs checking"
                          }
                        />
                        {item.owner === null && (
                          <StatusBadge tone="neutral" label="Unassigned" />
                        )}
                        {item.user_edited && (
                          <StatusBadge tone="neutral" label="Edited by you" />
                        )}
                      </div>

                      <div className="action-row-controls">
                        {item.evidence_span ? (
                          <button
                            type="button"
                            className="btn btn-evidence"
                            aria-pressed={isActiveEvidence}
                            onClick={(e) =>
                              onShowEvidence(
                                evidenceKey,
                                item.evidence_span!,
                                item.task,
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

                        {canEditOrAddActionItem(demoReadOnly) && (
                          <>
                            <button
                              type="button"
                              className="btn"
                              disabled={saving}
                              onClick={() => startEditing(originalIndex, item)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn btn-ghost"
                              disabled={saving}
                              aria-label={`Remove ${item.task}`}
                              onClick={() =>
                                void handleDeleteRow(originalIndex, item)
                              }
                            >
                              Remove
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
