"use client";

/**
 * Month by month: January to September, 2024 against 2025.
 *
 * 2024 is a grey line with hollow points and 2025 a filled line, amber only
 * when a test said the change beat chance. The lines draw themselves the
 * first time the chart scrolls into view.
 *
 * Only the two lines are SVG. Every label, point and hit area is ordinary
 * HTML placed by percentage over the same box, because an SVG that stretches
 * to its container stretches its text with it: at 1200px wide a 13px label
 * renders at 24px, and under preserveAspectRatio="none" it is squashed
 * sideways as well. Text in HTML stays the size DESIGN.md asks for at every
 * width.
 *
 * The reader points at a month, not at a point: nine hit areas rather than
 * eighteen, so the tooltip answers "what happened in March" and a keyboard
 * reaches every month in nine steps.
 */

import { useState } from "react";

import type { MonthShare } from "@/lib/problems";

import ChartFrame, { ChartTooltip } from "./ChartFrame";
import type { TooltipAnchor } from "./ChartFrame";
import {
  EARLIER_YEAR,
  LATER_YEAR,
  MONTHS,
  countOf,
  formatShare,
  monthName,
  niceMax,
  shortMonthName,
} from "./chart-tools";
import frame from "./ChartFrame.module.css";
import styles from "./MonthChart.module.css";

type Point = { month: number; share: number; reports: number; all: number };

function pointsFor(monthly: MonthShare[], year: number): Point[] {
  return MONTHS.map((month) => {
    const found = monthly.find(
      (entry) => entry.year === year && entry.month === month,
    );
    return {
      month,
      share: found?.share ?? 0,
      reports: found?.reports ?? 0,
      all: found?.allReports ?? 0,
    };
  });
}

/** Where a month sits across the plot, 0 at January and 100 at September. */
function acrossPercent(month: number): number {
  return ((month - 1) / (MONTHS.length - 1)) * 100;
}

/**
 * When a month's points appear: as the sweep reaches them.
 *
 * The sweep takes 800ms to cross the plot, so a month a third of the way
 * across waits a third of that.
 */
function pointDelay(month: number): number {
  return Math.round((acrossPercent(month) / 100) * 800);
}

export default function MonthChart({
  monthly,
  plainName,
  significant,
}: {
  monthly: MonthShare[];
  plainName: string;
  significant: boolean;
}) {
  const [active, setActive] = useState<number | null>(null);

  const earlier = pointsFor(monthly, EARLIER_YEAR);
  const later = pointsFor(monthly, LATER_YEAR);
  const top = niceMax([...earlier, ...later].map((point) => point.share));

  /** Where a share sits down the plot, 0 at the top of the scale. */
  const downPercent = (share: number) => (1 - share / top) * 100;

  // The SVG uses the same 0-100 box as the HTML, so a point and its label
  // land on the same spot however wide the chart is drawn.
  const path = (points: Point[]) =>
    points
      .map(
        (point, index) =>
          `${index === 0 ? "M" : "L"}${acrossPercent(point.month)} ${downPercent(point.share)}`,
      )
      .join(" ");

  const higher = MONTHS.filter(
    (month) => later[month - 1].share > earlier[month - 1].share,
  ).length;

  const linesFor = (month: number) => {
    const a = earlier[month - 1];
    const b = later[month - 1];
    return [
      monthName(month),
      `${LATER_YEAR}: ${formatShare(b.share)}% (${countOf(b.reports, b.all)})`,
      `${EARLIER_YEAR}: ${formatShare(a.share)}% (${countOf(a.reports, a.all)})`,
    ];
  };

  const anchor: TooltipAnchor | null =
    active === null
      ? null
      : {
          x: acrossPercent(active),
          // Against whichever year sits higher that month, so the tooltip
          // never covers the marks it is describing.
          y: Math.min(
            downPercent(earlier[active - 1].share),
            downPercent(later[active - 1].share),
          ),
          lines: linesFor(active),
        };

  const ticks = [top, top / 2, 0];

  const lineClass = significant ? styles.lineAmber : styles.lineLater;
  const laterPointClass = significant ? styles.pointAmber : styles.pointLater;

  return (
    <ChartFrame
      heading="Month by month"
      caption={`Each month’s share of that month’s reports, January to September. ${plainName} was higher in ${higher} of the ${MONTHS.length} months of ${LATER_YEAR} than in the same month of ${EARLIER_YEAR}. Point at a month for its figures.`}
    >
      <p className={styles.legend}>
        <span className={`${styles.keyMark} ${styles.pointEarlier}`} />
        {EARLIER_YEAR}
        <span className={`${styles.keyMark} ${laterPointClass}`} />
        {LATER_YEAR}
      </p>

      <div className={styles.canvas}>
        <div className={styles.plot}>
          {ticks.map((value) => (
            <div
              key={value}
              className={styles.tick}
              style={{ top: `${downPercent(value)}%` }}
            >
              <span className={styles.tickText}>{formatShare(value)}%</span>
              <span
                className={value === 0 ? styles.axisRule : styles.gridRule}
              />
            </div>
          ))}

          {active !== null && (
            <span
              className={styles.activeRule}
              style={{ left: `${acrossPercent(active)}%` }}
            />
          )}

          {/* Geometry only. The box is 100 x 100 and stretches to fill the
              plot, which is fine for a line but would distort text. */}
          <svg
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className={styles.svg}
            data-draw-sweep=""
            aria-hidden="true"
          >
            <path d={path(earlier)} className={styles.lineEarlier} />
            <path d={path(later)} className={lineClass} />
          </svg>

          {earlier.map((point) => (
            <span
              key={`a${point.month}`}
              data-draw-point=""
              className={`${styles.point} ${styles.pointEarlier} ${
                active === point.month ? styles.pointOn : ""
              }`}
              style={{
                left: `${acrossPercent(point.month)}%`,
                top: `${downPercent(point.share)}%`,
                transitionDelay: `${pointDelay(point.month)}ms`,
              }}
            />
          ))}
          {later.map((point) => (
            <span
              key={`b${point.month}`}
              data-draw-point=""
              className={`${styles.point} ${laterPointClass} ${
                active === point.month ? styles.pointOn : ""
              }`}
              style={{
                left: `${acrossPercent(point.month)}%`,
                top: `${downPercent(point.share)}%`,
                transitionDelay: `${pointDelay(point.month)}ms`,
              }}
            />
          ))}

          {/* One real button per month. A button is focusable and announced
              on its own, which a <g tabindex> inside an SVG is not. */}
          {MONTHS.map((month) => (
            <button
              key={month}
              type="button"
              className={`${frame.hit} ${styles.hit}`}
              style={{
                left: `${acrossPercent(month)}%`,
                width: `${100 / (MONTHS.length - 1)}%`,
              }}
              aria-label={linesFor(month).join(". ")}
              onMouseEnter={() => setActive(month)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(month)}
              onBlur={() => setActive(null)}
              onClick={() => setActive(month)}
            />
          ))}

          <ChartTooltip anchor={anchor} />
        </div>

        <div className={styles.monthRow}>
          {MONTHS.map((month) => (
            <span
              key={month}
              className={styles.monthText}
              style={{ left: `${acrossPercent(month)}%` }}
            >
              {shortMonthName(month)}
            </span>
          ))}
        </div>
      </div>
    </ChartFrame>
  );
}
