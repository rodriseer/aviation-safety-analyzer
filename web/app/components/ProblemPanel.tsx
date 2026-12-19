"use client";

/**
 * The two parts of a problem's page that need the browser: the measures at
 * the top, and the ideas at the bottom.
 *
 * They are separate exports rather than one panel because the three charts
 * and the "often reported with" list sit between them. The page decides the
 * order; this file only knows how each part looks.
 *
 * Each receives one problem, never all 14.
 */

import { useState } from "react";

import type { Idea, Problem, ProblemReport } from "@/lib/problems";

import styles from "./ProblemPanel.module.css";

/** How many ideas a list shows before the reader asks for the rest. */
const IDEAS_SHOWN = 5;

type Tone = "amber" | "grey" | "ink";

/**
 * Amber means the change beat chance; grey means SkyLens is not counting
 * this one; ink is everything else. The same tone drives the grid and the
 * 2025 range bar, so a reader meets one colour per problem.
 */
function toneFor(problem: Problem): Tone {
  if (problem.significant) return "amber";
  if (problem.codingSensitive) return "grey";
  return "ink";
}

function formatShare(value: number): string {
  return value.toFixed(1);
}

function formatRange([low, high]: [number, number]): string {
  return `${formatShare(low)}–${formatShare(high)}%`;
}

/* ------------------------------------------------------------------ */
/* How common is it: 100 squares, one per report in a hundred.         */
/* ------------------------------------------------------------------ */

function ShareGrid({ problem }: { problem: Problem }) {
  const [year, setYear] = useState<2024 | 2025>(2025);
  const share = year === 2024 ? problem.share24 : problem.share25;
  const filled = Math.round(share);
  const tone = toneFor(problem);

  return (
    <div>
      <h2 className={styles.subheading}>How common is it?</h2>

      <div role="group" aria-label="Year" className={styles.yearToggle}>
        {([2024, 2025] as const).map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={year === option}
            onClick={() => setYear(option)}
            className={styles.yearButton}
          >
            {option}
          </button>
        ))}
      </div>

      {/* The sentence below carries the same information, so the grid is
          decoration as far as a screen reader is concerned. */}
      <div aria-hidden="true" className={styles.grid}>
        {Array.from({ length: 100 }, (_, index) => (
          <span
            key={index}
            className={`${styles.cell} ${
              index < filled ? styles[`cell_${tone}`] : ""
            }`}
            style={{ transitionDelay: `${index * 5}ms` }}
          />
        ))}
      </div>

      <p className={styles.gridSentence}>
        About {Math.round(problem.share25)} in every 100 reports in 2025 (
        {formatShare(problem.share25)}%), compared with about{" "}
        {Math.round(problem.share24)} in 2024 ({formatShare(problem.share24)}%).
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Real change, or chance: the two 95% ranges on one scale.            */
/* ------------------------------------------------------------------ */

function RangeBars({ problem }: { problem: Problem }) {
  const tone = toneFor(problem);

  // Both years share one scale, or the bars could not be compared by eye.
  // A quarter of the span is added at each end so a bar never touches the
  // edge of its track.
  const low = Math.min(problem.ci24[0], problem.ci25[0]);
  const high = Math.max(problem.ci24[1], problem.ci25[1]);
  const padding = (high - low) * 0.25;
  const start = low - padding;
  const span = high + padding - start;

  const position = (value: number) => `${((value - start) / span) * 100}%`;
  const width = (from: number, to: number) => `${((to - from) / span) * 100}%`;

  const verdict = problem.significant
    ? "The 2025 range sits clearly above 2024’s, so this rise is too big to be chance."
    : problem.codingSensitive
      ? "The ranges don’t overlap, but NASA changed how it labels reports in mid-2023 and this problem is the most affected. So SkyLens doesn’t count this change as a finding."
      : "The two ranges overlap, so this change could just be chance.";

  const bars = [
    { year: 2024, range: problem.ci24, measured: problem.share24, tone: "grey" },
    { year: 2025, range: problem.ci25, measured: problem.share25, tone },
  ] as const;

  return (
    <div>
      <h2 className={styles.subheading}>Real change, or chance?</h2>

      <div className={styles.bars}>
        {bars.map((bar) => (
          <div key={bar.year}>
            <div className={styles.barLabel}>
              <span>{bar.year}</span>
              <span>{formatRange(bar.range)}</span>
            </div>
            <div
              className={styles.barTrack}
              /* The exact numbers on hover, as DESIGN.md's motion section
                 allows. The range beside the year says the same thing, so
                 this adds nothing a reader could otherwise miss. */
              title={`${bar.year}: measured ${formatShare(
                bar.measured,
              )}%, true share most likely ${formatRange(bar.range)}`}
            >
              <div
                className={`${styles.barFill} ${styles[`bar_${bar.tone}`]}`}
                style={{
                  left: position(bar.range[0]),
                  width: width(bar.range[0], bar.range[1]),
                }}
              />
              <div
                className={styles.barTick}
                style={{ left: position(bar.measured) }}
              />
            </div>
          </div>
        ))}
      </div>

      <p className={styles.verdict}>{verdict}</p>
      <p className={styles.barNote}>
        Each bar shows where the true share most likely sits (a 95% range).
        The black tick is the measured share.
      </p>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* The ideas, and the reports they came from.                          */
/* ------------------------------------------------------------------ */

/**
 * One graded idea: who it came from, what it says, and the reports behind
 * it. The escape slide section shows the same rows, so this is exported
 * rather than copied: a fix reads the same wherever it appears.
 */
export function IdeaRow({ idea }: { idea: Idea }) {
  return (
    <li className={styles.idea}>
      <span
        className={`${styles.ideaSource} ${
          idea.source === "reporter" ? styles.fromReporter : ""
        }`}
      >
        {idea.source === "reporter" ? "Reporter" : "Similar report"}
      </span>
      <span className={styles.ideaText}>
        {idea.text}{" "}
        <span className={styles.acn}>ACN {idea.acns.join(", ")}</span>
      </span>
    </li>
  );
}

/** The <ul> those rows sit in, so both places get the same spacing. */
export function IdeaRows({ ideas }: { ideas: Idea[] }) {
  return (
    <ul className={styles.ideas}>
      {ideas.map((idea, index) => (
        <IdeaRow key={`${idea.acns.join("-")}-${index}`} idea={idea} />
      ))}
    </ul>
  );
}

function IdeaList({
  heading,
  ideas,
  emptyText,
}: {
  heading: string;
  ideas: Idea[];
  emptyText: string;
}) {
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? ideas : ideas.slice(0, IDEAS_SHOWN);
  const remaining = ideas.length - shown.length;

  return (
    <div className={styles.ideaBlock}>
      <h2 className={styles.subheading}>{heading}</h2>

      {ideas.length === 0 ? (
        <p className={styles.quiet}>{emptyText}</p>
      ) : (
        <>
          <IdeaRows ideas={shown} />

          {remaining > 0 && (
            <button
              type="button"
              className={styles.showAll}
              onClick={() => setShowAll(true)}
            >
              Show all {ideas.length}
            </button>
          )}
        </>
      )}
    </div>
  );
}

function ReportDetails({ report }: { report: ProblemReport }) {
  const ideaCount = report.causes.length + report.fixes.length;

  return (
    <details className={styles.report}>
      <summary className={styles.reportSummary}>
        ACN {report.acn} &middot; {report.date}
      </summary>
      <p className={styles.reportText}>{report.summary}</p>
      {ideaCount === 0 && (
        <p className={styles.quiet}>
          No idea written for this report passed the judge&rsquo;s checks, so
          none is shown.
        </p>
      )}
    </details>
  );
}

/* ------------------------------------------------------------------ */
/* The two parts.                                                      */
/* ------------------------------------------------------------------ */

/** How common is it, did it really change, and the note if there is one. */
export function ProblemMeasures({ problem }: { problem: Problem }) {
  return (
    <>
      <div className={styles.measures}>
        <ShareGrid problem={problem} />
        <RangeBars problem={problem} />
      </div>

      {problem.note && <p className={styles.note}>{problem.note}</p>}
    </>
  );
}

/** Why it happened, what would help, and the reports both were drawn from. */
export function ProblemIdeas({ problem }: { problem: Problem }) {
  const causes = problem.reports.flatMap((report) => report.causes);
  const fixes = problem.reports.flatMap((report) => report.fixes);
  const hidden = problem.reports.reduce(
    (total, report) => total + report.hidden,
    0,
  );

  return (
    <div className={styles.ideaSection}>
      <IdeaList
        heading="Why it happened"
        ideas={causes}
        emptyText={"No cause written for these reports passed the judge’s checks."}
      />
      <IdeaList
        heading="What would help"
        ideas={fixes}
        emptyText={"No fix written for these reports passed the judge’s checks."}
      />

      <p className={styles.quiet}>
        A second model checked every idea and hid {hidden} of them as
        unsupported, irrelevant or not actionable.
      </p>

      <h2 className={`${styles.subheading} ${styles.reportsHeading}`}>
        The {problem.reports.length} reports read for this problem
      </h2>
      <div className={styles.reports}>
        {problem.reports.map((report) => (
          <ReportDetails key={report.acn} report={report} />
        ))}
      </div>
    </div>
  );
}
