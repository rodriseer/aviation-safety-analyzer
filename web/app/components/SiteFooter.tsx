/**
 * The footer. DESIGN.md requires the independence notice on every page.
 */

import { AUTHOR, INDEPENDENCE_NOTICE, REPOSITORY_URL } from "@/lib/site";

import styles from "./SiteFooter.module.css";

type Props = {
  /** e.g. "January to September". */
  studyMonths: string;
  /** e.g. "2023–2025". */
  studyYears: string;
};

export default function SiteFooter({ studyMonths, studyYears }: Props) {
  return (
    <footer className={`onDark ${styles.footer}`}>
      <div className={`pageWidth ${styles.inner}`}>
        <span>
          {INDEPENDENCE_NOTICE} Data from NASA ASRS, {studyMonths}{" "}
          {studyYears}. Diagrams: FAA handbooks (U.S. government works).
        </span>
        <span>
          {AUTHOR} &middot;{" "}
          <a href={REPOSITORY_URL} className={styles.link}>
            Code and data on GitHub
          </a>
        </span>
      </div>
    </footer>
  );
}
