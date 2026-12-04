"""Compute WCAG 2.1 contrast ratios for the Phase R6 color palette."""

from __future__ import annotations

PALETTE: dict[str, str] = {
    "Pale Sage Ivory (canvas)": "#E5E8CE",
    "Soft Meadow Ivory (surface)": "#F4F6E8",
    "Mist Sage Tint (transcript)": "#D6DEC4",
    "Muted Forest Sage (display/accent)": "#789575",
    "Deep Forest Ink (ink/CTA)": "#1A2B1D",
    "Pine Slate (secondary ink)": "#3B4D3D",
    "Moss Border (UI border)": "#556854",
    "Canopy Green (verified fg)": "#1D5E2A",
    "Spring Leaf Tint (verified bg)": "#DCE7D1",
    "Harvest Amber (caution fg)": "#8A4500",
    "Warm Amber Wash (evidence/caution bg)": "#F5E2B2",
    "Pebble Slate (neutral fg)": "#434E44",
    "Lichen Mist (neutral bg)": "#E1E5D3",
}

# (foreground_key, background_key, category, min_ratio, note)
PAIRS: list[tuple[str, str, str, float, str]] = [
    ("Deep Forest Ink (ink/CTA)", "Pale Sage Ivory (canvas)", "Normal text", 4.5, "Hero & page text on canvas"),
    ("Deep Forest Ink (ink/CTA)", "Soft Meadow Ivory (surface)", "Normal text", 4.5, "Body, headings & inputs on panels"),
    ("Deep Forest Ink (ink/CTA)", "Mist Sage Tint (transcript)", "Normal text", 4.5, "Transcript text on muted sage tint"),
    ("Deep Forest Ink (ink/CTA)", "Warm Amber Wash (evidence/caution bg)", "Normal text", 4.5, "Highlighted evidence quote text"),
    ("Soft Meadow Ivory (surface)", "Deep Forest Ink (ink/CTA)", "Normal text", 4.5, "Dark pill primary CTA button text"),
    ("Pale Sage Ivory (canvas)", "Deep Forest Ink (ink/CTA)", "Normal text", 4.5, "Alternative pill text on dark ink"),
    ("Pine Slate (secondary ink)", "Pale Sage Ivory (canvas)", "Normal text", 4.5, "Muted labels & metadata on canvas"),
    ("Pine Slate (secondary ink)", "Soft Meadow Ivory (surface)", "Normal text", 4.5, "Secondary labels on panels"),
    ("Pine Slate (secondary ink)", "Mist Sage Tint (transcript)", "Normal text", 4.5, "Timestamps on transcript pane"),
    ("Canopy Green (verified fg)", "Spring Leaf Tint (verified bg)", "Normal text", 4.5, "Verified badge text & icon"),
    ("Canopy Green (verified fg)", "Soft Meadow Ivory (surface)", "Normal text", 4.5, "Verified inline feedback"),
    ("Harvest Amber (caution fg)", "Warm Amber Wash (evidence/caution bg)", "Normal text", 4.5, "Needs-checking badge text & icon"),
    ("Harvest Amber (caution fg)", "Soft Meadow Ivory (surface)", "Normal text", 4.5, "Form validation & alert text"),
    ("Pebble Slate (neutral fg)", "Lichen Mist (neutral bg)", "Normal text", 4.5, "Unassigned / edited-by-you pill"),
    ("Moss Border (UI border)", "Pale Sage Ivory (canvas)", "UI border", 3.0, "Outlined pills & dividers on canvas"),
    ("Moss Border (UI border)", "Soft Meadow Ivory (surface)", "UI border", 3.0, "Input & button borders on panels"),
    ("Moss Border (UI border)", "Mist Sage Tint (transcript)", "UI border", 3.0, "Dividers inside transcript pane"),
    ("Deep Forest Ink (ink/CTA)", "Pale Sage Ivory (canvas)", "Focus ring", 3.0, ":focus-visible outline on canvas"),
    ("Deep Forest Ink (ink/CTA)", "Soft Meadow Ivory (surface)", "Focus ring", 3.0, ":focus-visible outline on panels"),
    ("Muted Forest Sage (display/accent)", "Pale Sage Ivory (canvas)", "Decorative only", 1.0, "aria-hidden giant hero backdrop"),
]


def _linearize(channel_8bit: int) -> float:
    srgb = channel_8bit / 255.0
    if srgb <= 0.04045:
        return srgb / 12.92
    return ((srgb + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise ValueError(f"Expected 6-digit hex color, got: {hex_color}")
    r = _linearize(int(cleaned[0:2], 16))
    g = _linearize(int(cleaned[2:4], 16))
    b = _linearize(int(cleaned[4:6], 16))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = relative_luminance(fg_hex)
    l2 = relative_luminance(bg_hex)
    bright, dark = max(l1, l2), min(l1, l2)
    return (bright + 0.05) / (dark + 0.05)


def main() -> int:
    failures = 0
    print(f"{'Pair':<44} | {'Category':<15} | {'Ratio':>6} | {'Min':>5} | Status")
    print("-" * 92)
    for fg_name, bg_name, category, min_ratio, note in PAIRS:
        fg_hex = PALETTE[fg_name]
        bg_hex = PALETTE[bg_name]
        ratio = contrast_ratio(fg_hex, bg_hex)
        passed = ratio >= min_ratio
        if not passed:
            failures += 1
        status = "PASS" if passed else "FAIL"
        pair_label = f"{fg_hex} on {bg_hex} ({note})"
        if len(pair_label) > 44:
            pair_label = f"{fg_hex} on {bg_hex}"
        print(f"{pair_label:<44} | {category:<15} | {ratio:>5.2f}:1 | {min_ratio:>4.1f} | {status}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
