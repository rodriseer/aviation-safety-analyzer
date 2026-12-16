/**
 * The rows of the alert display, worked out from the data.
 *
 * The display is sorted the way a cockpit alert screen sorts messages:
 * amber needs attention, white is for information. Which problems appear in
 * amber is not a list someone typed. It is whichever families the
 * two-proportion test flagged, so if the analysis is rerun and a different
 * family passes, this display changes with it.
 */

import type { EscapeSlides, Family } from "./site-data";
import { formatShare } from "./site-data";

export type AlertTone = "attention" | "information";

export type AlertRow = {
  label: string;
  value: string;
  tone: AlertTone;
  /** Where the row links to, or null for a row that is only a summary. */
  href: string | null;
  /** True when a dividing rule is drawn above this row. */
  startsNewGroup?: boolean;
};

/**
 * Short names for the alert screen only.
 *
 * The full plain names are written for body text ("Rules or procedures not
 * followed"), and are too long for one line of an instrument readout. These
 * are the shorter wordings from the approved mockup, keyed by NASA's own
 * label because that is the stable value in the data. A family without an
 * entry falls back to its full plain name rather than disappearing.
 *
 * Only the wording lives here. Every number and every amber row is decided
 * by the data.
 */
const SHORT_LABELS: Record<string, string> = {
  "Deviation / Discrepancy - Procedural": "Rules not followed",
  "Flight Deck / Cabin / Aircraft Event": "Cabin problems",
};

function shortLabel(family: Family): string {
  return SHORT_LABELS[family.family] ?? family.plain_name;
}

/** "5.7 → 8.2%", the wording DESIGN.md sets for a change. */
function shareChange(family: Family): string {
  return `${formatShare(family.share_2024)} → ${formatShare(
    family.share_2025,
  )}%`;
}

/** How many times more often escape slides were mentioned, e.g. "×14". */
function slideMultiple(slides: EscapeSlides): string | null {
  const [earlier, later] = slides.years;
  if (!earlier || !later || earlier.share <= 0) return null;
  return `×${Math.round(later.share / earlier.share)}`;
}

export function buildAlertRows(
  families: Family[],
  slides: EscapeSlides,
): AlertRow[] {
  const rows: AlertRow[] = [];

  // The sharpest rise in the data, and the only one found by reading
  // narratives rather than counting NASA's tags.
  const multiple = slideMultiple(slides);
  if (multiple) {
    rows.push({
      label: "Escape slide reports",
      value: multiple,
      tone: "attention",
      href: "#slides",
    });
  }

  // The families whose change beat chance, biggest move first.
  const changed = families
    .filter((family) => family.significant)
    .sort((a, b) => Math.abs(b.change_points) - Math.abs(a.change_points));

  for (const family of changed) {
    rows.push({
      label: shortLabel(family),
      value: shareChange(family),
      tone: "attention",
      href: "#problems",
    });
  }

  // Below the rule: information, not alerts.
  const codingSensitive = families.filter((family) => family.coding_sensitive);

  codingSensitive.forEach((family, index) => {
    rows.push({
      label: shortLabel(family),
      value: "Labels changed",
      tone: "information",
      href: "#method",
      startsNewGroup: index === 0,
    });
  });

  const steady =
    families.length - changed.length - codingSensitive.length;

  if (steady > 0) {
    rows.push({
      label: `${steady} other ${steady === 1 ? "problem" : "problems"}`,
      value: "No real change",
      tone: "information",
      href: null,
      startsNewGroup: codingSensitive.length === 0,
    });
  }

  return rows;
}
