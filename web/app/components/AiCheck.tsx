"use client";

import type { AiCheck as AiCheckData, GradedIdea } from "@/lib/site-data";
import type { IdeaSource } from "@/lib/problems";

// site-data reads files, so a client component takes its formatting from
// chart-tools instead. Both write a number the same way.
import { formatCount, formatShare } from "./charts/chart-tools";

import styles from "./AiCheck.module.css";
import useInView from "./useInView";

/**
 * The two places an idea can come from, in the order the page reads them:
 * the reporter's own words first, because those are the reliable ones.
 */
const SOURCES: { key: IdeaSource; name: string }[] = [
  { key: "reporter", name: "From the reporter" },
  { key: "similar report", name: "From similar reports" },
];

/** "claude-opus-5-5" -> "Claude Opus". The run is recorded by model id. */
function modelName(id: string): string {
  const family = id.split("-")[1] ?? id;
  return `Claude ${family.charAt(0).toUpperCase()}${family.slice(1)}`;
}

/**
 * One dot per idea. They all start filled, and the hidden ones fade to
 * hollow grey when the section scrolls into view, so a reader watches the
 * ideas being filtered out instead of being handed the result.
 */
function Dots({ ideas }: { ideas: GradedIdea[] }) {
  return (
    <div className={styles.dots} aria-hidden="true">
      {ideas.map((idea, index) => (
        <span
          key={index}
          className={styles.dot}
          data-filter-dot={idea.shown ? "shown" : "hidden"}
          // A short stagger, so the group empties out rather than blinking.
          style={{ transitionDelay: `${Math.min(index * 4, 900)}ms` }}
        />
      ))}
    </div>
  );
}

export default function AiCheck({ check }: { check: AiCheckData }) {
  const { ref, inView } = useInView<HTMLDivElement>();

  const shown = check.ideas.filter((idea) => idea.shown).length;
  const totals = Object.values(check.totals_by_source);
  const fixes = totals.reduce((sum, total) => sum + total.fixes, 0);
  const causes = totals.reduce((sum, total) => sum + total.causes, 0);

  const writer = modelName(check.models.writing);
  const judge = modelName(check.models.judging);

  return (
    <section id="ai" className={`pageWidth ${styles.section}`}>
      <h2 className={styles.heading}>How the AI is checked</h2>
      <p className={styles.standfirst}>
        An AI wrote {formatCount(check.ideas.length)} prevention ideas for{" "}
        {check.reports} reports, a second AI graded every one, and this site
        shows only the {formatCount(shown)} it judged both supported and
        relevant.
      </p>

      <h3 className={styles.subheading}>How it works</h3>
      <ol className={styles.steps}>
        <li>
          For each report, a search finds the 5 earlier reports that use the
          most similar words — <strong>TF-IDF</strong>, which scores a word
          higher when it is common in one report and rare across all the
          others.
        </li>
        <li>
          {writer} reads the report and those 5, and writes prevention ideas.
          Every idea has to cite the reports it came from.
        </li>
        <li>
          Code then rejects any idea that cites a report it was never given, so
          an idea cannot be built on something the model made up.
        </li>
        <li>
          {judge} grades each idea on three questions, kept apart and asked
          separately: <strong>supported</strong>, does the cited report really
          say this; <strong>relevant</strong>, does it fit this report&rsquo;s
          problem; <strong>actionable</strong>, does it say what to do, not just
          what went wrong.
        </li>
      </ol>

      <h3 className={styles.subheading}>Every idea, graded</h3>
      <div className={styles.groups} ref={ref} data-revealed={inView ? "true" : "false"}>
        {SOURCES.map(({ key, name }) => {
          const total = check.totals_by_source[key];
          const ideas = check.ideas.filter((idea) => idea.source === key);
          const share = (total.shown / total.ideas) * 100;
          return (
            <div className={styles.group} key={key}>
              <h4 className={styles.groupName}>{name}</h4>
              <Dots ideas={ideas} />
              <p className={styles.groupCount}>
                {total.shown} of {total.ideas} shown ({formatShare(share)}%)
              </p>
            </div>
          );
        })}
      </div>
      <p className={styles.legend}>
        One dot per idea. A filled dot is an idea the site shows; a hollow one
        was graded out.
      </p>

      <p className={styles.why}>
        Ideas from similar reports fail more often because the search matches
        words, not kinds of failure. One idea about rushed mechanics was
        retrieved for a different hazard only because both reports said
        &ldquo;crew chief&rdquo;. Checking citations cannot catch that: the idea
        cites a real report that really was in the prompt, and simply describes
        a different kind of event.
      </p>

      <h3 className={styles.subheading}>Does a bigger model help?</h3>
      <ul className={styles.models}>
        {check.model_comparison.models.map((run) => (
          <li className={styles.model} key={run.dataset}>
            <span className={styles.modelName}>{modelName(run.model)}</span>
            <span className={styles.modelFigures}>
              {run.strict_passes} of {run.ideas} ideas passed (
              {formatShare(run.rate)}%)
            </span>
          </li>
        ))}
      </ul>
      <p className={styles.note}>
        Both models were given the same {check.model_comparison.reports}{" "}
        reports, and an idea passed on the same rule the site uses: supported
        and relevant. The pass rates came out about the same, so there is no
        sign in these {check.model_comparison.reports} reports that the bigger
        model is more accurate. It wrote more ideas, so it found almost twice
        as many usable ones.
      </p>

      <h3 className={styles.subheading}>What this check can&rsquo;t tell you</h3>
      <ul className={styles.caveats}>
        <li>The grader is an AI too, marking another AI&rsquo;s work.</li>
        <li>
          Ten ideas were labelled by a separate Claude session and reviewed by
          the author before the judge ran, which is weak evidence: most of
          those labels were &ldquo;yes&rdquo;, so a grader that answered
          &ldquo;yes&rdquo; to everything would have scored 80%, 90% and 90% on
          the same rows. It catches a badly miscalibrated grader, and nothing
          finer.
        </li>
        <li>
          Every answer here was generated once, graded, and stored. The site
          never calls an AI while you read it.
        </li>
      </ul>

      <p className={styles.note}>
        Of the {formatCount(shown)} ideas shown, {fixes} say what to do and{" "}
        {causes} name a cause without one. The problem pages keep the two
        apart, under &ldquo;What would help&rdquo; and &ldquo;Why it
        happened&rdquo;.
      </p>
    </section>
  );
}
