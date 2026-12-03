# UI & Visual Design Plan (Phase R0)

## 1. Product Purpose & Tone
- **Subject:** Meeting notes that people can trust.
- **Audience:** Students and small teams who record or paste a meeting and need verified decisions and action items quickly.
- **Primary Job:** Move from a recording or transcript to verified action items, and immediately inspect **why** each item exists.
- **Memorable Element — The Evidence Trail:** Selecting any decision or action item highlights the exact supporting sentence inside the transcript beside it and scrolls straight to that offset, making the anti-hallucination architecture directly observable.
- **Mood:** Calm, precise, trustworthy, restrained.

---

## 2. Pass 1 — Initial Design System

### Color Palette (6 Named Hex Values)
| Token | Name | Hex | Role |
| :--- | :--- | :--- | :--- |
| `--color-canvas` | Mineral Mist | `#F5F7FA` | Outer application background and sidebar surface |
| `--color-sheet` | Crisp Paper | `#FFFFFF` | Document workspace, transcript pane, and input surfaces |
| `--color-ink` | Deep Slate | `#111827` | Primary prose, headings, and interactive labels (16.5:1 on `#FFFFFF`) |
| `--color-cobalt` | Archive Cobalt | `#1D4ED8` | Primary actions, keyboard focus rings, and active evidence-trail marker (6.7:1 on `#FFFFFF`) |
| `--color-spruce` | Verified Spruce | `#15803D` | `"Quote found in the transcript"` status text & icon (5.1:1 on `#FFFFFF`) |
| `--color-ochre` | Caution Ochre | `#B45309` | `"Check this one"` status text & icon (5.0:1 on `#FFFFFF`) |

Derived non-hex CSS values (using `rgba(17, 24, 39, ...)` and `rgba(29, 78, 216, ...)`):
- Secondary text: `rgba(17, 24, 39, 0.72)` (~8.5:1 contrast on `#FFFFFF`, exceeds WCAG AA 4.5:1)
- Quiet structural dividers: `rgba(17, 24, 39, 0.12)`
- Active evidence highlight wash: `rgba(29, 78, 216, 0.12)` with a `3px solid #1D4ED8` left/underline anchor

### Typography (2 Distinct Self-Hosted `@fontsource` Faces)
1. **Main UI & Reading Face — `IBM Plex Sans` (`@fontsource/ibm-plex-sans`, weights 400, 500, 600):**
   - *Why:* Designed for technical precision and long-form screen legibility with tall x-height, clear `I`/`l`/`1` disambiguation, and native `tabular-nums` for spoken timestamps (`01:24`) and action-item counts. Used for all summaries, action items, forms, buttons, and transcript text.
2. **Heading & Record Title Face — `Bitter` (`@fontsource/bitter`, weights 500, 600, 700):**
   - *Why:* A sturdy, low-contrast slab-serif built specifically for digital reading rather than print display. Used exclusively for meeting titles and primary view headings (`h1`, `h2`) so each saved meeting reads like a reliable archival record.

### Type Scale
| Role | Font | Size / Line-Height | Weight |
| :--- | :--- | :--- | :--- |
| Page / Meeting Title (`h1`) | Bitter | `1.75rem` (28px) / `1.25` | 600 |
| Section Heading (`h2`) | Bitter | `1.25rem` (20px) / `1.3` | 600 |
| Subsection / Pane Label (`h3`) | IBM Plex Sans | `0.9375rem` (15px) / `1.4` | 600 |
| Body / Transcript Line | IBM Plex Sans | `0.9375rem` (15px) / `1.6` | 400 |
| Controls / Table Cells | IBM Plex Sans | `0.875rem` (14px) / `1.45` | 500 / 400 |
| Badges / Timestamps | IBM Plex Sans (`tabular-nums`) | `0.8125rem` (13px) / `1.35` | 500 |

### Pass 1 Wireframes

#### Desktop (`>= 1024px`)
```text
+------------------+-------------------------------------------------------+
| History Rail     | Top Bar: [New meeting]      [Missing key / Offline]   |
| (260px)          +---------------------------+---------------------------+
|                  | Meeting Header + Export (Markdown | PDF | JSON)       |
| [Search titles]  +---------------------------+---------------------------+
|                  | Results Ledger            | Transcript Pane           |
| > Quick Sync     | - Summary & Key points    | [00:01] Okay team.        |
|   Dec 3 · audio  | - Decisions               | [00:02] Quick sync, [[we  |
|   Sprint Plan    |   [Select -> highlight]   |  decide to launch...]]    |
|   Dec 2 · pasted | - Action Items            | [00:07] Rahul, please...  |
|                  |   Filter: All|Unassigned| |                           |
|                  |   Needs checking          |                           |
|                  |   + Add / Edit / Undo     |                           |
+------------------+---------------------------+---------------------------+
```

#### Mobile (`360px`)
```text
+----------------------------------+
| [Menu]  Meeting Notes  [+ New]   |
+----------------------------------+
| Meeting Title                    |
| Date · Source   [Export menu v]  |
+----------------------------------+
| [ Results ]  [ Transcript ]      |
+----------------------------------+
| Summary                          |
| Decisions (tap -> jumps to quote)|
| Action Items                     |
|  - Task, Owner/Unassigned,       |
|    Deadline, Priority            |
|    [Quote found in transcript]   |
|  - Edit / Delete / Add           |
+----------------------------------+
```

### Alignment & Layout Guidance
- Use an `8px` spacing scale (`8, 12, 16, 24, 32px`), left-aligned prose (`max-width: 68ch` on single-column intake/summary), and `tabular-nums` for all timestamps and numeric counts.
- Prefer continuous structured document panes separated by quiet whitespace and `1px` dividers instead of wrapping every sub-item in identical rounded shadowed cards.
- Every interactive control has a minimum `44px x 44px` hit target, visible `:focus-visible` `2px` cobalt outline, and explicit `<label>`.

### Core Design Principles
1. **Evidence before assertion:** Decisions and action items stay visibly linked to the transcript sentence that produced them.
2. **Quiet structure over box clutter:** Let clean typography, alignment, and whitespace organize the page; save color and emphasis strictly for verification status and the active evidence link.
3. **Plain, honest copy:** Use everyday sentence-case phrases (`"Quote found in the transcript"`, `"Check this one"`, `"Save changes"` -> `"Changes saved"`), never technical jargon or fake progress percentages.
4. **Reversible human control:** Support inline editing, native `<dialog>` delete confirmation, undo toasts for action-item deletion, and optimistic rollback if saving fails.
5. **Offline-first local reliability:** Self-hosted `@fontsource` fonts, zero external requests from the browser, and clean empty/error/missing-key states.

---

## 3. Pass 2 — Critique & Revisions

### Critique of Pass 1
1. **Generic split layout risk on New Meeting vs Meeting View:** Pass 1 implies a single shell, which could accidentally keep the two-pane split visible during New Meeting intake or chop Decisions/Action Items into repetitive bordered cards inside the left pane.
2. **Evidence trail discoverability on desktop & mobile:** Relying on implicit row clicks without an explicit control makes keyboard navigation and mobile jumping awkward. If a mobile user taps an action item on the Results tab, switching tabs silently without scrolling or showing why is disorienting.
3. **Color restraint on verification states:** Applying tinted backgrounds across entire action-item rows or buttons would visually compete with the highlighted sentence in the Transcript pane, diluting the single memorable element.

### Revisions Applied for Implementation
1. **Dedicated view modes:**
   - **New Meeting view** uses a calm, centered single-column intake sheet (`max-width: 680px`) with one adaptive mode switcher (`Upload audio` | `Upload transcript` | `Paste text`), pre-upload browser validation, plain-language privacy line, and a clear stage tracker during processing.
   - **Meeting View** opens the asymmetric desktop two-pane workspace (`55%` Results Ledger / `45%` pinned Transcript Pane) only when viewing a completed meeting, using clean horizontal dividers between list rows instead of individual cards.
2. **Explicit Evidence Trail controls & mobile sheet/tab jump:**
   - Each decision and action item includes a clear `"Show in transcript"` toggle button (`aria-pressed="true|false"`), plus keyboard Enter/Space activation.
   - When `evidence_span` is `null`, the control clearly reads `"Couldn't locate the quote"` without highlighting.
   - On mobile (`< 960px`), tapping `"Show in transcript"` switches smoothly to the Transcript tab (or opens a lightweight bottom evidence drawer) and scrolls directly to the highlighted sentence, with a `"Back to item"` button to return.
3. **Strict color discipline:**
   - All table/list rows stay clean `#FFFFFF` at rest; `--spruce` and `--ochre` appear only inside compact status badges paired with an icon and plain text.
   - `--cobalt` wash (`rgba(29, 78, 216, 0.12)`) is reserved for the active item and its exact highlighted `evidence_span` slice in the transcript so the eye goes straight to the proof.
   - Motion is limited to one clean reveal when processing transitions into the Meeting View and subtle state transitions on expand/save/undo, all wrapped in `@media (prefers-reduced-motion: reduce)`.
