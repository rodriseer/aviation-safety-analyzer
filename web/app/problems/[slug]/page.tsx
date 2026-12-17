/**
 * One problem's page, built for each of the 14 slugs in families.json.
 *
 * generateStaticParams gives the build the whole list, so the static export
 * writes 14 HTML files and the site still needs no server. dynamicParams is
 * false, so a slug that is not one of the 14 is a 404 at build time rather
 * than a page that renders empty.
 */

import { notFound } from "next/navigation";
import Link from "next/link";

import ProblemPanel from "../../components/ProblemPanel";
import Reveal from "../../components/Reveal";
import SiteFooter from "../../components/SiteFooter";
import SiteNav from "../../components/SiteNav";
import { getProblem, getProblemSlugs } from "@/lib/problems";
import {
  formatStudyMonths,
  formatStudyYears,
  getFamilies,
  getSiteSummary,
} from "@/lib/site-data";

import styles from "./page.module.css";

export const dynamicParams = false;

export function generateStaticParams() {
  return getProblemSlugs().map((slug) => ({ slug }));
}

/**
 * Next.js hands a route's params to the page as a promise, so both the page
 * and its metadata have to await them before reading the slug. Reading
 * params.slug directly gives undefined, and every page renders empty.
 */
type PageProps = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: PageProps) {
  const { slug } = await params;
  const found = getProblem(slug);
  if (!found) return {};
  return {
    title: `${found.problem.plainName} — SkyLens`,
    description: found.problem.means,
  };
}

export default async function ProblemPage({ params }: PageProps) {
  const { slug } = await params;
  const found = getProblem(slug);
  if (!found) notFound();

  const { problem, previous, next } = found;
  const summary = getSiteSummary();
  const familyCount = getFamilies().length;

  return (
    <div id="top">
      <header className={`onDark ${styles.masthead}`}>
        <div className="pageWidth">
          <SiteNav familyCount={familyCount} away />
        </div>
      </header>

      <main className={`pageWidth ${styles.main}`}>
        <Link href="/#problems" className={styles.back}>
          &larr; All {familyCount} problems
        </Link>

        <ProblemPanel problem={problem} />

        {problem.oftenWith.length > 0 && (
          <Reveal as="section">
            <div className={styles.oftenWith}>
              <h2 className={styles.oftenWithHeading}>Often reported with</h2>
              <p className={styles.oftenWithNote}>
                Of the reports that name {problem.plainName.toLowerCase()},
                this share also name:
              </p>
              <ul className={styles.related}>
                {problem.oftenWith.map((other) => (
                  <li key={other.slug} className={styles.relatedRow}>
                    <Link
                      href={`/problems/${other.slug}`}
                      className={styles.relatedLink}
                    >
                      <span>{other.plainName}</span>
                      <span className={styles.relatedShare}>
                        {other.share.toFixed(1)}%
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          </Reveal>
        )}

        <nav aria-label="Other problems" className={styles.nearby}>
          {previous ? (
            <Link href={`/problems/${previous.slug}`} className={styles.step}>
              <span className={styles.stepLabel}>Previous</span>
              <span>{previous.plainName}</span>
            </Link>
          ) : (
            <span />
          )}
          {next && (
            <Link
              href={`/problems/${next.slug}`}
              className={`${styles.step} ${styles.stepNext}`}
            >
              <span className={styles.stepLabel}>Next</span>
              <span>{next.plainName}</span>
            </Link>
          )}
        </nav>
      </main>

      <SiteFooter
        studyMonths={formatStudyMonths(summary)}
        studyYears={formatStudyYears(summary)}
      />
    </div>
  );
}
