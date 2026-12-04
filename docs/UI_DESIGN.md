# UI & Visual Design Plan (Phase R6 — Editorial Sage Redesign)

*(Supersedes the Phase R0 neutral Mineral Mist / Cobalt / Bitter design per the user's Phase R6 visual direction brief; recorded in `DECISIONS.md` as `D-019`.)*

## 1. Product Purpose & Tone
- **Subject:** Meeting notes that people can trust.
- **Audience:** Students and small teams who record or paste a meeting and need verified decisions and action items quickly.
- **Primary Job:** Move from a recording or transcript to verified action items and inspect **why** each item exists via its supporting quote.
- **Memorable Element — The Evidence Trail:** Both the hero's layered SVG transcript card and the meeting workspace connect every extracted item back to the exact sentence in the transcript.
- **Mood:** Editorial, calm, warm sage-ivory, generous breathing room, pill-forward shapes.

---

## 2. Color System (13 Named Hex Tokens)

`#E5E8CE` (Pale Sage Ivory) and `#789575` (Muted Forest Sage) are used **verbatim**. Because `#789575` on `#E5E8CE` is `2.64:1`, `#789575` is strictly restricted to `aria-hidden` giant backdrop display typography, decorative badge circle outlines, decorative dividers, and soft illustration accents—never for essential text, essential icons, or sole UI borders.

| Token | Name | Hex | Role |
| :--- | :--- | :--- | :--- |
| `--color-canvas` | Pale Sage Ivory | `#E5E8CE` | Page background & canvas |
| `--color-surface` | Soft Meadow Ivory | `#F4F6E8` | Raised intake panel, results ledger, drawer, and dialog surfaces |
| `--color-sage-tint` | Mist Sage Tint | `#D6DEC4` | Muted sage-tinted Transcript pane surface |
| `--color-sage` | Muted Forest Sage | `#789575` | Giant decorative hero display text, badge circles, decorative hairlines |
| `--color-ink` | Deep Forest Ink | `#1A2B1D` | Primary text, headings, dark pill CTA fills, `:focus-visible` ring |
| `--color-ink-secondary` | Pine Slate | `#3B4D3D` | Secondary copy, timestamps, and metadata |
| `--color-border-ui` | Moss Border | `#556854` | Input borders, outlined pill borders, and drop-zone dashed border |
| `--color-verified` | Canopy Green | `#1D5E2A` | `"Quote found in the transcript"` pill text & icon |
| `--color-verified-tint` | Spring Leaf Tint | `#DCE7D1` | Verified pill background |
| `--color-amber` | Harvest Amber | `#8A4500` | `"Check this one"` pill text & icon, validation alerts |
| `--color-amber-tint` | Warm Amber Wash | `#F5E2B2` | Evidence highlight `<mark>` background, active row wash, caution pill bg |
| `--color-neutral` | Pebble Slate | `#434E44` | `"Unassigned"` / `"Edited by you"` neutral pill text & icon |
| `--color-neutral-tint` | Lichen Mist | `#E1E5D3` | Neutral pill & disabled control surface |

### Measured WCAG 2.1 Contrast Ratios (`scripts/check_contrast.py`)
Every foreground/background and UI-border pair is verified programmatically via `.\.venv\Scripts\python.exe scripts/check_contrast.py`:

| Pair | Category | Ratio | Required | Status |
| :--- | :--- | ---: | ---: | :--- |
| `#1A2B1D` on `#E5E8CE` (Hero & page prose) | Normal text | `11.91:1` | `4.5:1` | PASS |
| `#1A2B1D` on `#F4F6E8` (Panels, headings, inputs) | Normal text | `13.64:1` | `4.5:1` | PASS |
| `#1A2B1D` on `#D6DEC4` (Transcript pane prose) | Normal text | `10.73:1` | `4.5:1` | PASS |
| `#1A2B1D` on `#F5E2B2` (Highlighted `<mark>` evidence) | Normal text | `11.66:1` | `4.5:1` | PASS |
| `#F4F6E8` on `#1A2B1D` (Dark pill CTA text) | Normal text | `13.64:1` | `4.5:1` | PASS |
| `#E5E8CE` on `#1A2B1D` (Dark pill alt text) | Normal text | `11.91:1` | `4.5:1` | PASS |
| `#3B4D3D` on `#E5E8CE` (Secondary labels on canvas) | Normal text | `7.24:1` | `4.5:1` | PASS |
| `#3B4D3D` on `#F4F6E8` (Secondary labels on panels) | Normal text | `8.29:1` | `4.5:1` | PASS |
| `#3B4D3D` on `#D6DEC4` (Transcript timestamps) | Normal text | `6.53:1` | `4.5:1` | PASS |
| `#1D5E2A` on `#DCE7D1` (Verified status pill) | Normal text | `6.10:1` | `4.5:1` | PASS |
| `#1D5E2A` on `#F4F6E8` (Saved inline feedback) | Normal text | `7.14:1` | `4.5:1` | PASS |
| `#8A4500` on `#F5E2B2` (Caution pill & icon) | Normal text | `5.59:1` | `4.5:1` | PASS |
| `#8A4500` on `#F4F6E8` (Form errors & alerts) | Normal text | `6.55:1` | `4.5:1` | PASS |
| `#434E44` on `#E1E5D3` (Neutral status pill) | Normal text | `6.78:1` | `4.5:1` | PASS |
| `#556854` on `#E5E8CE` (Outlined pills on canvas) | UI border | `4.80:1` | `3.0:1` | PASS |
| `#556854` on `#F4F6E8` (Input/button borders) | UI border | `5.49:1` | `3.0:1` | PASS |
| `#556854` on `#D6DEC4` (Transcript dividers) | UI border | `4.32:1` | `3.0:1` | PASS |
| `#1A2B1D` on `#E5E8CE` (`:focus-visible` ring) | Focus ring | `11.91:1` | `3.0:1` | PASS |
| `#1A2B1D` on `#F4F6E8` (`:focus-visible` ring) | Focus ring | `13.64:1` | `3.0:1` | PASS |
| `#789575` on `#E5E8CE` (`aria-hidden` giant display) | Decorative only | `2.64:1` | `1.0:1` | PASS |

---

## 3. Typography (Self-Hosted `@fontsource`)
1. **Condensed Display Face — `Anton` (`@fontsource/anton`, weight `400`):**
   - Used **only** for the `aria-hidden` giant stacked hero backdrop (`"CLEARER"` / `"MEETINGS"`, scaled with `clamp(3.2rem, 10vw, 7.25rem)`) and moderate-size meeting titles (`h1` inside the Meeting workspace, `clamp(1.65rem, 2.8vw, 2.35rem)`). Never used for long prose.
2. **UI & Reading Face — `IBM Plex Sans` (`@fontsource/ibm-plex-sans`, weights `400`, `500`, `600`):**
   - Used for all readable headings, paragraphs (`max-width: 72ch`, under 80 characters), controls, pills, and transcript text with `tabular-nums` on timestamps and counts.

---

## 4. Layout Architecture & Shape Hierarchy

### Top Bar & Slide-Over History Drawer
- **No permanent sidebar.** Full-width editorial canvas with a centered `max-width: 1200px` top bar:
  - Left: 4-dot geometric SVG mark + `"Meeting Notes"` wordmark button (returns to Home).
  - Center: `"New note"` and `"History (N)"` nav items (`aria-expanded` / `aria-controls`).
  - Right: Outlined pill status indicator (`Ready` | `API key missing` | `Server unreachable`).
- Clicking `"History"` (or mobile `"Menu"`) opens a slide-over drawer (`role="dialog"`, `aria-modal="true"`) with full keyboard focus trap, `Escape`-to-close, focus restoration to the opener, title/source search, and native `<dialog>` delete confirmation.

### Home / New Note View
- **Desktop (`>= 1024px`) 3-Column Hero:**
  - Left: Single uppercase eyebrow `"MEETING NOTES YOU CAN TRUST"` with horizontal rule, readable `<h1>` `"Notes you can check"`, concise paragraph, and dark pill CTA `"Start a new note"` focusing the intake panel.
  - Center: Giant `aria-hidden` `#789575` stacked `"CLEARER"` / `"MEETINGS"` layered behind an original stylized SVG Transcript & Evidence Card highlighting one quote in Warm Amber (`#F5E2B2`).
  - Right: Vertical list of 3 circular outlined badges (`#789575` rings, `#1A2B1D` inline SVG icons) with short labels: `"Verified quotes"`, `"Clear owners"`, `"Edit anything"`.
- **Mobile (`360px`):** Stacks cleanly (left copy + CTA -> scaled giant backdrop + SVG card -> horizontal 3-badge row) with zero horizontal scroll.
- **Intake Panel + Recent Notes:** Large-radius (`28px`) `#F4F6E8` panel below the hero with pill mode tabs (`ArrowLeft`/`ArrowRight` navigation), accessible styled drag-and-drop zone (keeping real keyboard/SR `<input type="file">`), selected-file chip with Remove button, privacy line, live 3-stage tracker, dark pill submit CTA, plus a compact `"Recent notes"` list underneath.

### Meeting View
- Moderate-size `Anton` meeting `<h1>`, verification summary badge, and an outlined pill `"Export"` menu (`Markdown`, `PDF`, `JSON`).
- Desktop asymmetric split (`55fr 45fr`): `#F4F6E8` Results Ledger separated by quiet `1px` dividers + `#D6DEC4` Mist Sage Tint sticky Transcript Pane; active evidence highlighted in `#F5E2B2` Warm Amber Wash with `#1A2B1D` ink.
- Semantic status badges (`Verified`, `Needs checking`, `Unassigned`, `Edited by you`) always pair an icon with readable text.
- Mobile (`< 960px`): pill `Results | Transcript` switcher + `"Show in transcript"` jump & `"Back to item"` focus return.
- Single orchestrated hero entrance animation on initial load; `@media (prefers-reduced-motion: reduce)` honored globally.
