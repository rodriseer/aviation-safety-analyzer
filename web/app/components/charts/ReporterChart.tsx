"use client";

/**
 * Who reported it: one bar per role for 2025, each with a thin marker at
 * that role's share across every report.
 *
 * The marker is the point of the chart. A bar on its own says cabin crew
 * sent 30% of these reports, which means nothing until you know they send
 * 3% of all reports. The gap between the bar and the marker is the finding.
 *
 * The scale is a fixed 0 to 100, not the largest bar, so two problems can be
 * put side by side and compared.
 */

import { useState } from "react";

import type { Breakdown } from "@/lib/problems";

import ChartFrame, { ChartTooltip } from "./ChartFrame";
import type { TooltipAnchor } from "./ChartFrame";
import {
  EARLIER_YEAR,
  LATER_YEAR,
  countOf,
  formatShare,
  groupOf,
  notRecordedNote,
  yearOf,
} from "./chart-tools";
import frame from "./ChartFrame.module.css";
import styles from "./ReporterChart.module.css";

/** A role has to differ from the overall rate by this much to be called out. */
const NOTABLE_TIMES = 2;

export default function ReporterChart({
  reporterRoles,
  overall,
  plainName,
}: {
  reporterRoles: Breakdown;
  /** The same roles across every report, for the markers. */
  overall: Breakdown;
  plainName: string;
}) {
  const [active, setActive] = useState<string | null>(null);

  const earlier = yearOf(reporterRoles.years, EARLIER_YEAR);
  const later = yearOf(reporterRoles.years, LATER_YEAR);
  const overallLater = yearOf(overall.years, LATER_YEAR);

  const rows = reporterRoles.order.map((name) => ({
    name,
    a: groupOf(earlier, name),
    b: groupOf(later, name),
    all: groupOf(overallLater, name),
  }));

  const linesFor = (row: (typeof rows)[number]) => [
    row.name,
    `${LATER_YEAR}: ${countOf(row.b.reports, row.b.counted)} (${formatShare(row.b.share)}%)`,
    `${EARLIER_YEAR}: ${countOf(row.a.reports, row.a.counted)} (${formatShare(row.a.share)}%)`,
    `All reports in ${LATER_YEAR}: ${formatShare(row.all.share)}%`,
  ];

  // The role furthest above its usual rate: what the chart is here to show.
  const standout = rows
    .filter((row) => row.all.share > 0 && row.b.reports > 0)
    .map((row) => ({ ...row, times: row.b.share / row.all.share }))
    .sort((one, other) => other.times - one.times)[0];

  const standoutSentence =
    standout && standout.times >= NOTABLE_TIMES
      ? ` ${standout.name} sent ${formatShare(standout.b.share)}% of them, against ${formatShare(standout.all.share)}% of all reports.`
      : " No role is far from its usual share of reports.";

  const activeRow = rows.find((row) => row.name === active);
  const activeIndex = rows.findIndex((row) => row.name === active);

  const anchor: TooltipAnchor | null = activeRow
    ? {
        x: Math.max(12, activeRow.b.share),
        // Each row is an equal slice of the list's height; sit above it.
        y: (activeIndex / rows.length) * 100,
        lines: linesFor(activeRow),
      }
    : null;

  return (
    <ChartFrame
      heading="Who reported it"
      caption={`The roles that sent ${plainName.toLowerCase()} reports in ${LATER_YEAR}, against how often each role reports anything.${standoutSentence}`}
      note={notRecordedNote(reporterRoles.years, "the reporter’s role")}
    >
      <p className={styles.legend}>
        <span className={styles.keyBar} aria-hidden="true" />
        This problem in {LATER_YEAR}
        <span className={styles.keyMarker} aria-hidden="true" />
        All reports in {LATER_YEAR}
      </p>

      <div className={styles.canvas}>
        <ul className={styles.rows}>
          {rows.map((row) => (
            <li key={row.name} className={styles.row}>
              <button
                type="button"
                className={`${styles.rowButton} ${
                  active === row.name ? styles.rowOn : ""
                }`}
                aria-label={linesFor(row).join(". ")}
                onMouseEnter={() => setActive(row.name)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(row.name)}
                onBlur={() => setActive(null)}
                onClick={() => setActive(row.name)}
              >
                <span className={styles.name}>{row.name}</span>

                <span className={styles.track} aria-hidden="true">
                  <span
                    className={styles.bar}
                    data-draw-bar=""
                    style={{ width: `${row.b.share}%` }}
                  />
                  {/* The thin marker: this role's share of every report. */}
                  <span
                    className={styles.marker}
                    style={{ left: `${row.all.share}%` }}
                  />
                </span>

                <span className={styles.share}>
                  {formatShare(row.b.share)}%
                </span>
              </button>
            </li>
          ))}
        </ul>

        <ChartTooltip anchor={anchor} />
      </div>
    </ChartFrame>
  );
}
