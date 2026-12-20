import type { Method as MethodData, SiteSummary } from "@/lib/site-data";
import { formatCount, formatStudyMonths } from "@/lib/site-data";
import { REPOSITORY_URL } from "@/lib/site";

import styles from "./Method.module.css";

/** A file in the repository, linked on GitHub at the branch the site is built from. */
function repoLink(path: string): string {
  return `${REPOSITORY_URL}/blob/main/${path}`;
}

/** 0.0035714 -> "0.0036". The corrected bar is small enough to need four places. */
function formatThreshold(value: number): string {
  return value.toFixed(4);
}

/** 3.31 -> "3.3". A figure written as "about" should not carry two decimals. */
function roughly(value: number): string {
  return value.toFixed(1);
}

/** 0.6771879 -> "67.7". The classifier's scores are stored as fractions. */
function formatPercent(value: number): string {
  return (value * 100).toFixed(1);
}

/** One labelled part of the method. */
function Part({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className={styles.part}>
      <h3 className={styles.partLabel}>{label}</h3>
      <div className={styles.partBody}>{children}</div>
    </div>
  );
}

export default function Method({ summary }: { summary: SiteSummary }) {
  const method: MethodData = summary.method;
  const { labels_per_report: labels, testing } = method;
  const years = summary.study_window.compared_years;
  const classifier = summary.classifier;

  const perYear = new Map(
    labels.by_year.map((entry) => [entry.year, entry.labels]),
  );

  return (
    <section id="method" className={`pageWidth ${styles.section}`}>
      <h2 className={styles.heading}>Method</h2>

      <div className={styles.parts}>
        <Part label="Where the data comes from">
          <p>
            NASA&rsquo;s Aviation Safety Reporting System: voluntary,
            confidential reports written by pilots, controllers, mechanics and
            cabin crew. This site uses{" "}
            {formatCount(summary.total_reports)} of them, covering{" "}
            {formatStudyMonths(summary)} of each year, exported from{" "}
            {method.source.name}.
          </p>
        </Part>

        <Part label={`Why only ${years[0]} against ${years[1]}`}>
          <p>
            NASA changed how many labels it puts on a report partway through{" "}
            {labels.by_year[0].year}, from about {roughly(labels.before)} per
            report to about {roughly(labels.after)}. Including that year would
            mix a change in
            labelling with a change in aviation. The two years compared here
            were labelled the same way: {perYear.get(years[0])} and{" "}
            {perYear.get(years[1])} labels per report.
          </p>
        </Part>

        <Part label="How a change is tested">
          <p>
            Each problem&rsquo;s share in one year is compared with its share
            in the other using a two-proportion test, and every share is given
            a {testing.confidence_level}% range rather than a single number.
            Testing {testing.tests} problems at once makes a lucky result
            likely, so each one has to clear a bar {testing.tests} times
            stricter than usual: {formatThreshold(testing.threshold)} instead
            of {testing.significance_level}.
          </p>
        </Part>

        <Part label="How NASA&rsquo;s labels were grouped">
          <p>
            NASA uses hundreds of labels. Each is mapped to one of the groups
            this site shows, in a file you can read:
          </p>
          <ul className={styles.mappings}>
            {method.groupings.map((grouping) => (
              <li key={grouping.file}>
                {grouping.count} {grouping.name} —{" "}
                <a href={repoLink(grouping.file)} target="_blank" rel="noreferrer">
                  {grouping.file}
                </a>
              </li>
            ))}
          </ul>
        </Part>

        <Part label="The text classifier">
          <p>
            Trained on {classifier.training_year} reports, it read{" "}
            {formatCount(classifier.testing_reports)} reports from{" "}
            {classifier.testing_year} and guessed the right problem type{" "}
            {formatPercent(classifier.accuracy)}% of the time, against{" "}
            {formatPercent(classifier.baseline_accuracy)}% for always guessing
            the most common one.
          </p>
        </Part>

        <Part label="What this cannot tell you">
          <p>
            Reporting is voluntary, so a rise can mean more events or simply
            more reporting, and nothing here separates the two.
          </p>
          <p>
            NASA also chooses which reports enter the database —{" "}
            <a
              href="https://asip.faa.gov/explore/asrs/info/business-rules"
              target="_blank"
              rel="noreferrer"
            >
              fewer than 20%
            </a>{" "}
            of those submitted. These counts describe what was reported, not
            what happened.
          </p>
        </Part>

        <Part label="Built with">
          <p>
            Python, pandas, PostgreSQL, statsmodels and scikit-learn for the
            data and the statistics; the Claude API for the summaries and
            prevention ideas; Next.js for this site.{" "}
            <a href={REPOSITORY_URL} target="_blank" rel="noreferrer">
              The code is on GitHub
            </a>
            , and{" "}
            <a href={repoLink("README.md")} target="_blank" rel="noreferrer">
              the README
            </a>{" "}
            explains how to run it.
          </p>
        </Part>
      </div>
    </section>
  );
}
