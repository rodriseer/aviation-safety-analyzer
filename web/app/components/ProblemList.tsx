/**
 * The 14 problems on the home page: a ruled list, one row per problem,
 * each row a link to that problem's own page.
 *
 * A server component. The rows are links and the sparklines are plain SVG,
 * so the home page sends the browser no problem data at all.
 */

import Link from "next/link";

import type { ProblemSummary } from "@/lib/problems";

import Sparkline from "./Sparkline";
import styles from "./ProblemList.module.css";

function formatShare(value: number): string {
  return value.toFixed(1);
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
        A report can describe more than one problem. Open one to see what it
        means, how common it is, whether it really changed, and what would
        help.
      </p>

      <ul className={styles.list}>
        {problems.map((problem) => (
          <li key={problem.slug} className={styles.row}>
            <Link href={`/problems/${problem.slug}`} className={styles.link}>
              <span className={styles.name}>{problem.plainName}</span>

              <span className={styles.figures}>
                <Sparkline
                  monthly={problem.monthly}
                  plainName={problem.plainName}
                />
                <span className={styles.shares}>
                  {formatShare(problem.share24)}% &rarr;{" "}
                  {formatShare(problem.share25)}%
                </span>
                <span className={styles.tagSlot}>
                  {problem.significant && (
                    <span className={`${styles.tag} ${styles.tagGrew}`}>
                      Grew
                    </span>
                  )}
                  {problem.codingSensitive && (
                    <span className={styles.tag}>Not compared</span>
                  )}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
