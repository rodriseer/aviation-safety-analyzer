/** The navigation bar across the top of the dark header. */

import { REPOSITORY_URL } from "@/lib/site";

import styles from "./SiteNav.module.css";

export default function SiteNav({ familyCount }: { familyCount: number }) {
  return (
    <nav aria-label="Main" className={styles.nav}>
      <a href="#top" className={styles.wordmark}>
        SkyLens
      </a>
      <div className={styles.links}>
        <a href="#problems">The {familyCount} problems</a>
        <a href="#slides">Escape slides</a>
        <a href="#ai">How the AI is checked</a>
        <a href="#method">Method</a>
        <a href={REPOSITORY_URL}>GitHub</a>
      </div>
    </nav>
  );
}
