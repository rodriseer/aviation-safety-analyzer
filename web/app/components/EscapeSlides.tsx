"use client";

/**
 * The escape slide finding: the one topic behind the rise in cabin reports.
 *
 * Three claims, in order. What an escape slide event is, so the numbers mean
 * something. That the rise shows up three separate ways. And what the five
 * reports read for it say would help.
 *
 * Every number here comes from web/data/escape_slides.json, which
 * src/export_site_data.py writes and refuses to write if the counts stop
 * matching the README.
 */

import type { Idea } from "@/lib/problems";
import type { EscapeSlides as SlideData, SlideIdea } from "@/lib/site-data";

import { IdeaRows } from "./ProblemPanel";
import MonthChart from "./charts/MonthChart";
import RangeBarPair from "./charts/RangeBarPair";
import type { RangeBar } from "./charts/RangeBarPair";
import { EARLIER_YEAR, LATER_YEAR, niceMax } from "./charts/chart-tools";
import styles from "./EscapeSlides.module.css";

function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

/**
 * One decimal, like the rest of the site — but two when a share is under 1%,
 * because the escape slide share in 2024 was 0.12% and "0.1%" throws away
 * the thing worth seeing.
 */
function formatShare(value: number, decimals = 1): string {
  return value.toFixed(decimals);
}

/** The decimals a pair of shares needs, so both ends of a row match. */
function decimalsFor(...values: number[]): number {
  return values.some((value) => value < 1) ? 2 : 1;
}

/** The export writes an idea with its own key names; the shared row wants these. */
function asIdea(idea: SlideIdea): Idea {
  return { text: idea.idea, source: idea.source, acns: idea.cited_acns };
}

/** "2025-06" -> "June 2025", the way the problem pages write a date. */
function monthLabel(incidentDate: string): string {
  const [year, month] = incidentDate.split("-");
  const names = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  return `${names[Number(month) - 1]} ${year}`;
}

export default function EscapeSlides({ slides }: { slides: SlideData }) {
  const earlier = slides.years.find((year) => year.year === EARLIER_YEAR);
  const later = slides.years.find((year) => year.year === LATER_YEAR);
  if (!earlier || !later) return null;

  // MonthChart compares the same nine months of the two years. It wants a
  // problem's count and its denominator; here the count is the mentions and
  // the denominator is every report that month.
  const monthly = slides.months
    .filter((month) => month.share !== null)
    .map((month) => ({
      year: month.year,
      month: month.month,
      share: month.share ?? 0,
      reports: month.mentions,
      allReports: month.reports,
    }));

  // One scale for all three rows, so no row is flattered by its own.
  const scaleMax = niceMax(
    slides.measures.flatMap((measure) =>
      measure.years.map((year) => year.ci_high),
    ),
  );

  const hidden = slides.reports.reduce((total, r) => total + r.hidden, 0);

  return (
    <section id="slides" className={`pageWidth ${styles.section}`}>
      <h2 className={styles.heading}>The escape slides</h2>
      <p className={styles.why}>
        Of the 14 problem types, only two really changed. One of them, problems
        inside the aircraft, traces back mostly to a single cause: escape
        slides going off by accident.
      </p>
      <p className={styles.standfirst}>
        Reports mentioning escape slides went from {earlier.mentions} of{" "}
        {formatCount(earlier.reports)} in {EARLIER_YEAR} (
        {formatShare(earlier.share, 2)}%) to {later.mentions} of{" "}
        {formatCount(later.reports)} in {LATER_YEAR} (
        {formatShare(later.share, 2)}%), starting in February {LATER_YEAR}.
      </p>

      <h3 className={styles.subheading}>What happens</h3>
      <ol className={styles.steps}>
        <li>
          Before flight, each door is <strong>armed</strong>: its escape slide
          is connected to the floor by a girt bar, the metal bar that hooks the
          slide to the doorway, so that opening the door inflates the slide on
          its own.
        </li>
        <li>
          Before that door is opened on the ground, somebody has to{" "}
          <strong>disarm</strong> it, which unhooks the girt bar.
        </li>
        <li>
          Open an armed door and the slide fires: it inflates into the jet
          bridge or onto the apron, and the aircraft is not going anywhere
          until it is repacked.
        </li>
      </ol>

      <MonthChart
        monthly={monthly}
        plainName="The escape slide share"
        significant={slides.measures[0].significant}
      />
      <p className={styles.chartNote}>
        Nothing much happens until February {LATER_YEAR}, the first month with
        more than one mention, and March is the peak at 3.1% of that month’s
        reports.
      </p>

      {/* page.tsx wraps this section in <Reveal>, which sets data-revealed
          once it scrolls into view. That is what starts the bars growing and
          the chart drawing, so nothing here watches the scroll itself. */}
      <h3 className={styles.subheading}>Three ways to see it</h3>
      <ul className={styles.measures}>
          {slides.measures.map((measure) => {
            const from = measure.years[0];
            const to = measure.years[1];
            const places = decimalsFor(from.share, to.share);
            const bars: RangeBar[] = [
              {
                year: from.year,
                range: [from.ci_low, from.ci_high],
                measured: from.share,
                tone: "earlier",
              },
              {
                year: to.year,
                range: [to.ci_low, to.ci_high],
                measured: to.share,
                tone: measure.significant ? "changed" : "later",
              },
            ];

            return (
              <li key={measure.key} className={styles.measure}>
                <div className={styles.measureName}>
                  {measure.part_slug ? (
                    <a href="#aircraft">{measure.name}</a>
                  ) : (
                    measure.name
                  )}
                  <span className={styles.measureWhat}>
                    {measure.key === "narratives"
                      ? `narratives mentioning ${slides.phrases
                          .map((phrase) => `“${phrase}”`)
                          .join(", ")}`
                      : measure.key === "other_unknown"
                        ? "cabin reports labelled “Other / Unknown”"
                        : "the Doors and escape slides row of the parts list"}
                  </span>
                </div>

                <span className={styles.measureBars}>
                  <RangeBarPair bars={bars} scaleMax={scaleMax} />
                </span>

                <p className={styles.measureFigures}>
                  <span>
                    {from.year}: {formatCount(from.reports)} of{" "}
                    {formatCount(from.of_reports)} (
                    {formatShare(from.share, places)}%)
                  </span>
                  <span className={styles.measureArrow}>→</span>
                  <span>
                    {to.year}: {formatCount(to.reports)} of{" "}
                    {formatCount(to.of_reports)} ({formatShare(to.share, places)}%)
                  </span>
                  <span className={styles.measureOf}>{measure.what_of}</span>
                </p>
              </li>
            );
        })}
      </ul>

      <p className={styles.note}>
        NASA’s analysts add both labels after reading the same reports, so
        these are three measurements of the same reports, not three
        independent sources. Each one was recorded separately, though, and all
        three moved together.
      </p>

      <h3 className={styles.subheading}>What reporters say would help</h3>
      <ul className={styles.reports}>
        {slides.reports.map((report) => (
          <li key={report.acn} className={styles.report}>
            <p className={styles.reportSummary}>{report.summary}</p>
            <p className={styles.reportSource}>
              ACN {report.acn} &middot; {monthLabel(report.incident_date)}
            </p>
            {report.fixes.length > 0 && (
              <IdeaRows ideas={report.fixes.map(asIdea)} />
            )}
          </li>
        ))}
      </ul>
      <p className={styles.note}>
        A second model checked every idea and hid {hidden} of them as
        unsupported, irrelevant or not actionable.
      </p>

      <p className={styles.note}>
        ASRS data can’t tell more events from more reporting. A rise can also
        mean more people chose to report a topic, or NASA chose to enter more
        of those reports into its database.
      </p>
    </section>
  );
}
