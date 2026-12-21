/** The navigation bar across the top of the dark header. */

import { REPOSITORY_URL } from "@/lib/site";

import Logo from "./Logo";

import styles from "./SiteNav.module.css";

/**
 * The navigation points at sections of the home page. Away from home those
 * anchors do not exist, so `away` turns them into links back to it.
 */
export default function SiteNav({
  familyCount,
  away = false,
}: {
  familyCount: number;
  away?: boolean;
}) {
  const section = (anchor: string) => (away ? `/${anchor}` : anchor);

  return (
    <nav aria-label="Main" className={styles.nav}>
      <a href={away ? "/" : "#top"} className={styles.wordmark}>
        <Logo className={styles.logo} />
        <span>SkyLens</span>
      </a>
      <div className={styles.links}>
        <a href={section("#problems")}>The {familyCount} problems</a>
        <a href={section("#slides")}>Escape slides</a>
        <a href={section("#ai")}>How the AI is checked</a>
        <a href={section("#method")}>Method</a>
        <a href={REPOSITORY_URL}>GitHub</a>
      </div>
    </nav>
  );
}
