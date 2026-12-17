"use client";

/**
 * The shell every problem chart sits in: heading, the drawing, a tooltip,
 * and a caption that says in words what the drawing says in marks.
 *
 * The tooltip is placed here rather than in each chart because all three
 * place it the same way: anchored to the mark the reader is pointing at or
 * has tabbed to, nudged so it cannot run off the left or right edge.
 */

import styles from "./ChartFrame.module.css";

export type TooltipAnchor = {
  /** Where the mark sits inside the drawing, 0 to 100 across and down. */
  x: number;
  y: number;
  lines: string[];
};

export function ChartTooltip({ anchor }: { anchor: TooltipAnchor | null }) {
  if (!anchor) return null;

  // Keeping the anchor between 8% and 92% stops a tooltip near an edge from
  // being cut off by the chart's own box.
  const left = Math.min(92, Math.max(8, anchor.x));

  return (
    <div
      className={styles.tooltip}
      style={{ left: `${left}%`, top: `${anchor.y}%` }}
      // The buttons underneath carry the same words in their accessible
      // names, so a screen reader has already read this out.
      aria-hidden="true"
    >
      {anchor.lines.map((line, index) => (
        <span
          key={line}
          className={index === 0 ? styles.tooltipTitle : styles.tooltipLine}
        >
          {line}
        </span>
      ))}
    </div>
  );
}

export default function ChartFrame({
  heading,
  caption,
  note,
  children,
}: {
  heading: string;
  /** The chart's text alternative: what it shows, in one sentence. */
  caption: string;
  /** Anything further the reader needs, such as uncounted reports. */
  note?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={styles.chart}>
      <h2 className={styles.heading}>{heading}</h2>
      <div className={styles.plot}>{children}</div>
      <p className={styles.caption}>{caption}</p>
      {note && <p className={styles.note}>{note}</p>}
    </section>
  );
}
