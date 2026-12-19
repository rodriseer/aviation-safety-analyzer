"use client";

/**
 * The ten aircraft parts on the home page, ranked by how often reporters
 * named them in 2025.
 *
 * Each row is a button that opens the panel beside it. The two bars on a
 * row are the 95% Wilson ranges for 2024 and 2025 on one shared scale, so
 * a reader can see at a glance whether the two years overlap: where they
 * do, the change could be chance.
 *
 * Only a part whose change beat chance is amber, which is the one thing
 * amber means on this site. Every other row stays ink and grey. Nine of
 * the ten parts fell slightly, but only because they share one pool with
 * doors, so no row carries a change figure: a minus sign beside each would
 * read as nine improvements.
 */

import { useMemo, useState } from "react";

import type { Aircraft, AircraftPart } from "@/lib/aircraft";

import RangeBarPair from "../charts/RangeBarPair";
import type { RangeBar } from "../charts/RangeBarPair";
import useInView from "../useInView";
import AircraftPanel from "./AircraftPanel";
import styles from "./PartsRanking.module.css";

/** The part that is always last, whatever its share: it is a leftovers bin. */
const LEFTOVERS = "Other or unknown";

const EARLIER_YEAR = 2024;
const LATER_YEAR = 2025;

/**
 * The top of the shared scale. Every bar is drawn against it, so the rows
 * can be compared by eye. The largest part, engines, reaches about 28%.
 */
const SCALE_MAX = 30;

function formatShare(value: number): string {
  return value.toFixed(1);
}

function shareIn(part: AircraftPart, year: number): number {
  return part.years.find((entry) => entry.year === year)?.share ?? 0;
}

function rangeIn(part: AircraftPart, year: number): [number, number] {
  return part.years.find((entry) => entry.year === year)?.range ?? [0, 0];
}

export default function PartsRanking({ aircraft }: { aircraft: Aircraft }) {
  const { ref, inView } = useInView<HTMLDivElement>();
  const [selected, setSelected] = useState<string | null>(null);

  // Busiest part first, with the leftovers bin held at the bottom.
  const ranked = useMemo(() => {
    return [...aircraft.parts].sort((a, b) => {
      if (a.name === LEFTOVERS) return 1;
      if (b.name === LEFTOVERS) return -1;
      return shareIn(b, LATER_YEAR) - shareIn(a, LATER_YEAR);
    });
  }, [aircraft.parts]);

  const selectedPart: AircraftPart | null =
    aircraft.parts.find((part) => part.slug === selected) ?? null;

  return (
    <section id="aircraft" className={`pageWidth ${styles.section}`}>
      <div className={styles.head}>
        <h2 className={styles.heading}>Which part of the aircraft</h2>
        <p className={styles.standfirst}>
          Reporters name the part involved on about four reports in ten. Each
          row shows how often a part came up in 2024 and 2025. Where the two
          ranges overlap, the change could be chance.
        </p>
      </div>

      <div className={styles.layout}>
        <div ref={ref} data-revealed={inView ? "true" : "false"}>
          <p className={styles.legend}>
            <span className={styles.key}>
              <span aria-hidden="true" className={`${styles.swatch} ${styles.swatchEarlier}`} />
              2024 range
            </span>
            <span className={styles.key}>
              <span aria-hidden="true" className={`${styles.swatch} ${styles.swatchLater}`} />
              2025 range
            </span>
            <span className={styles.keyNote}>
              share of reports that named a part
            </span>
          </p>

          <ul className={styles.list}>
            {ranked.map((part) => {
              const on = part.slug === selected;
              const changed = part.significant;
              const later = shareIn(part, LATER_YEAR);
              const earlier = shareIn(part, EARLIER_YEAR);

              const bars: RangeBar[] = [
                {
                  year: EARLIER_YEAR,
                  range: rangeIn(part, EARLIER_YEAR),
                  measured: earlier,
                  tone: "earlier",
                },
                {
                  year: LATER_YEAR,
                  range: rangeIn(part, LATER_YEAR),
                  measured: later,
                  tone: changed ? "changed" : "later",
                },
              ];

              return (
                <li key={part.slug}>
                  <button
                    type="button"
                    className={`${styles.row} ${on ? styles.rowOn : ""}`}
                    aria-pressed={on}
                    aria-label={`${part.name}. ${formatShare(
                      later,
                    )}% of ${LATER_YEAR} reports that named a part, against ${formatShare(
                      earlier,
                    )}% in ${EARLIER_YEAR}.`}
                    onClick={() => setSelected(on ? null : part.slug)}
                  >
                    <span className={styles.name}>
                      <span className={changed ? styles.nameChanged : ""}>
                        {part.name}
                      </span>
                      {part.name === LEFTOVERS && (
                        <span className={styles.rowNote}>
                          mostly the value &ldquo;Unknown&rdquo;, and drone
                          parts
                        </span>
                      )}
                    </span>

                    {/* The wrapper is the grid cell; the bars fill it.
                        The row places it by hand on a phone. */}
                    <span className={styles.rowBars}>
                      <RangeBarPair bars={bars} scaleMax={SCALE_MAX} />
                    </span>

                    <span
                      className={`${styles.share} ${
                        changed ? styles.shareChanged : ""
                      }`}
                    >
                      {formatShare(later)}%
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>

        <AircraftPanel part={selectedPart} threshold={aircraft.threshold} />
      </div>

      <p className={styles.note}>{aircraft.note}</p>
      <p className={styles.note}>
        The ten parts share one pool, so when doors grew the rest took a
        smaller slice of it and their shares slipped a little. None of those
        falls is bigger than chance, and none of them means a part got better.
      </p>
    </section>
  );
}
