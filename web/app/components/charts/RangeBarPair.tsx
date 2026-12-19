"use client";

/**
 * Two 95% ranges on one shared scale: an earlier year above, a later year
 * below, each with a tick at the share actually measured.
 *
 * The parts list and the escape slide section both draw these, so they live
 * here once. Where the two ranges overlap, the change could be chance; where
 * they sit clear of each other, it is bigger than chance.
 *
 * The bars grow from nothing the first time they scroll into view, using the
 * [data-draw-bar] and [data-draw-point] rules in globals.css. Those rules
 * already carry the reduced-motion and <noscript> fallbacks, so nothing here
 * has to repeat them.
 */

import styles from "./RangeBarPair.module.css";

export type RangeBar = {
  year: number;
  /** The 95% Wilson interval, as [low, high] percentages. */
  range: [number, number];
  /** The share actually measured, where the tick goes. */
  measured: number;
  /** "earlier", "later", or "changed" for a rise bigger than chance. */
  tone: "earlier" | "later" | "changed";
};

const TONE = {
  earlier: styles.barEarlier,
  later: styles.barLater,
  changed: styles.barChanged,
};

function formatShare(value: number): string {
  return value.toFixed(1);
}

export default function RangeBarPair({
  bars,
  scaleMax,
}: {
  bars: RangeBar[];
  /** The top of the scale every bar is drawn against. */
  scaleMax: number;
}) {
  const onScale = (value: number) => `${(value / scaleMax) * 100}%`;

  return (
    /* Whatever draws these carries the same figures in words, so the bars
       are decoration as far as a screen reader is concerned. */
    <span aria-hidden="true" className={styles.bars}>
      {bars.map((bar) => (
        <span
          key={bar.year}
          className={styles.track}
          title={`${bar.year}: measured ${formatShare(
            bar.measured,
          )}%, true share most likely ${formatShare(
            bar.range[0],
          )}–${formatShare(bar.range[1])}%`}
        >
          <span
            data-draw-bar=""
            className={`${styles.bar} ${TONE[bar.tone]}`}
            style={{
              left: onScale(bar.range[0]),
              width: onScale(bar.range[1] - bar.range[0]),
            }}
          />
          <span
            data-draw-point=""
            className={styles.tick}
            style={{ left: onScale(bar.measured) }}
          />
        </span>
      ))}
    </span>
  );
}
