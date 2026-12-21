/**
 * The 14 problems on the home page: a table, one row per problem, each row a
 * link to that problem's own page.
 *
 * A table rather than a list, because it has column headings and five columns
 * of figures: a screen reader should read "Wrong speed, 2025, 3.8%, Real
 * change?, Yes, up", not a stray row of headings. The row stays clickable all
 * the same — the link on the name is stretched over the whole row in CSS, so
 * there is still one link per row and no JavaScript.
 *
 * A server component: the home page sends the browser no problem data.
 */

import Link from "next/link";

import type { ProblemSummary } from "@/lib/problems";

import styles from "./ProblemList.module.css";

/** Every bar is drawn against this, so the rows can be compared by eye. */
const SCALE_MAX = 60;

/**
 * The one family that is shown but not compared. README.md: its share keeps
 * drifting with NASA's tagging, so a year-on-year test would measure the
 * tagging rather than the flying.
 */
const NOT_COMPARED_MARK = "*";

/** The problem whose rise has a section of its own further down the page. */
const TRACED_TO_SLIDES = "problems-inside-the-aircraft";

function formatShare(value: number): string {
  return value.toFixed(1);
}

/** Red for a real change, grey for the one not compared, ink for the rest. */
function toneFor(problem: ProblemSummary): string {
  if (problem.significant) return styles.barRed;
  if (problem.codingSensitive) return styles.barGrey;
  return styles.barInk;
}

/** The verdict in words, so it is never colour alone. */
function verdictFor(problem: ProblemSummary) {
  if (problem.codingSensitive) {
    return <span className={styles.quiet}>Not compared {NOT_COMPARED_MARK}</span>;
  }
  if (!problem.significant) return <span className={styles.quiet}>No</span>;

  const direction = problem.share25 > problem.share24 ? "up" : "down";
  return <span className={styles.changed}>Yes, {direction}</span>;
}

export default function ProblemList({
  problems,
}: {
  problems: ProblemSummary[];
}) {
  return (
    <section id="problems" className={`pageWidth ${styles.section}`}>
      <h2 className={styles.heading}>The {problems.length} kinds of problems</h2>
      <p className={styles.standfirst}>
        Each row is the share of reports that describe this problem, January to
        September of each year. A report can describe more than one problem, so
        the shares add up to more than 100%. Real change? says whether the
        difference between the two years is too big to be chance.
      </p>

      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Problem</th>
            <th scope="col" className={styles.number}>
              2024
            </th>
            <th scope="col" className={styles.number}>
              2025
            </th>
            <th scope="col" className={styles.barHead}>
              Share of reports in 2025
            </th>
            <th scope="col">Real change?</th>
          </tr>
        </thead>
        <tbody>
          {problems.map((problem) => (
            <tr key={problem.slug} className={styles.row}>
              <th scope="row" className={styles.nameCell}>
                <Link
                  href={`/problems/${problem.slug}`}
                  className={styles.link}
                >
                  {problem.plainName}
                </Link>
                {problem.slug === TRACED_TO_SLIDES && (
                  // Sits above the stretched row link, so it can be clicked.
                  <a href="#slides" className={styles.aside}>
                    Mostly escape slides. See why
                  </a>
                )}
              </th>

              <td className={styles.number} data-label="2024">
                {formatShare(problem.share24)}%
              </td>
              <td className={styles.number} data-label="2025">
                {formatShare(problem.share25)}%
              </td>

              <td className={styles.barCell} data-label="Share in 2025">
                <span className={styles.track} aria-hidden="true">
                  <span
                    className={`${styles.bar} ${toneFor(problem)}`}
                    style={{ width: `${(problem.share25 / SCALE_MAX) * 100}%` }}
                  />
                </span>
              </td>

              <td className={styles.verdict} data-label="Real change?">
                {verdictFor(problem)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className={styles.footnote}>
        {NOT_COMPARED_MARK} Shown but not compared: this family&rsquo;s share
        keeps drifting with changes in NASA&rsquo;s tagging, so a difference
        between the two years would measure the tagging rather than the flying.
      </p>
    </section>
  );
}
