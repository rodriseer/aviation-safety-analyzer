"use client";

/**
 * What one aircraft part's reports say, opened from the drawing.
 *
 * It carries aria-live, so a reader who picks a part with the keyboard is
 * told what opened rather than having to go looking for it.
 */

import Link from "next/link";

import type { AircraftPart } from "@/lib/aircraft";

import styles from "./ExplodedAircraft.module.css";

function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

function formatShare(value: number): string {
  return value.toFixed(1);
}

/**
 * The same three cases the problem pages use.
 *
 * The middle case differs: a problem can be coding-sensitive, which an
 * aircraft part cannot be. Here it covers a part whose two ranges miss each
 * other but whose test did not clear the corrected threshold, which is the
 * same warning in a different dress: visible, but not proven.
 */
function verdictFor(part: AircraftPart, threshold: number): string {
  const [earlier, later] = part.years;
  const overlap =
    earlier.range[0] <= later.range[1] && later.range[0] <= earlier.range[1];

  if (part.significant) {
    const direction = part.changePoints > 0 ? "rise" : "fall";
    return `The ${later.year} range sits clear of ${earlier.year}’s, so this ${direction} is too big to be chance.`;
  }
  if (!overlap) {
    return `The two ranges don’t overlap, but with ten parts tested the bar is p below ${threshold.toFixed(3)}, and this doesn’t clear it. SkyLens doesn’t count it as a finding.`;
  }
  return "The two ranges overlap, so this change could just be chance.";
}

export default function AircraftPanel({
  part,
  threshold,
}: {
  part: AircraftPart | null;
  threshold: number;
}) {
  return (
    <div className={styles.panel} aria-live="polite">
      {!part ? (
        <p className={styles.panelEmpty}>
          Pick a part of the aircraft to see what its reports say.
        </p>
      ) : (
        <>
          <h3 className={styles.panelName}>{part.name}</h3>

          <ul className={styles.panelYears}>
            {part.years.map((year) => (
              <li key={year.year}>
                <span className={styles.panelYearLabel}>{year.year}</span>
                <span>
                  {formatCount(year.reports)} of{" "}
                  {formatCount(year.namedAPart)} reports that named a part (
                  {formatShare(year.share)}%)
                </span>
              </li>
            ))}
          </ul>

          <p
            className={`${styles.panelVerdict} ${
              part.significant ? styles.panelVerdictChanged : ""
            }`}
          >
            {verdictFor(part, threshold)}
          </p>

          <h4 className={styles.panelHeading}>What reporters called it</h4>
          {part.years.map((year) => (
            <p key={year.year} className={styles.panelValues}>
              <span className={styles.panelYearLabel}>{year.year}</span>
              {year.topValues.length === 0
                ? "No reports."
                : year.topValues
                    .map((value) => `${value.value} (${value.reports})`)
                    .join(" · ")}
            </p>
          ))}

          {part.problems.length > 0 && (
            <>
              <h4 className={styles.panelHeading}>
                What goes wrong with it
              </h4>
              <ul className={styles.panelProblems}>
                {part.problems.map((problem) => (
                  <li key={problem.slug}>
                    <Link href={`/problems/${problem.slug}`}>
                      {problem.plainName}
                    </Link>
                    <span className={styles.panelProblemShare}>
                      {formatShare(problem.share)}% of its reports
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}

          {part.examples.length > 0 && (
            <>
              <h4 className={styles.panelHeading}>Two reports</h4>
              <ul className={styles.panelExamples}>
                {part.examples.map((example) => (
                  <li key={example.acn}>
                    <p className={styles.panelSynopsis}>{example.synopsis}</p>
                    <p className={styles.panelSource}>
                      NASA synopsis &middot; ACN {example.acn}
                    </p>
                  </li>
                ))}
              </ul>
            </>
          )}

          {/* The FAA figures come next; the slot is marked so it reads as
              unfinished rather than as something a reader has missed. */}
          <div className={styles.panelSlot}>
            <span className={styles.panelSlotLabel}>Diagram to come</span>
            <p className={styles.panelSlotText}>
              An FAA drawing of this part will sit here.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
