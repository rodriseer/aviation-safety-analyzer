/**
 * The top of a problem's page: what NASA calls it, what SkyLens calls it,
 * what it means, and which of NASA's sub-labels it covers.
 *
 * A server component. It is only text, so nothing here needs to reach the
 * browser as JavaScript. It shares ProblemPanel's stylesheet because these
 * were one component until the charts needed to sit between its parts.
 */

import type { Problem } from "@/lib/problems";

import styles from "./ProblemPanel.module.css";

/** Sub-labels are joined with a middot: several contain their own commas. */
const SUB_LABEL_SEPARATOR = " · ";

export default function ProblemIntro({ problem }: { problem: Problem }) {
  return (
    <>
      <div className={styles.nasaLabel}>NASA label: {problem.nasaLabel}</div>
      <h1 className={styles.panelName}>{problem.plainName}</h1>
      <p className={styles.means}>{problem.means}</p>

      {problem.subLabels.length > 0 && (
        <p className={styles.includes}>
          <span className={styles.includesLabel}>Includes:</span>{" "}
          {problem.subLabels.join(SUB_LABEL_SEPARATOR)}
        </p>
      )}
    </>
  );
}
