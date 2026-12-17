/**
 * What each page knows about the 14 problems.
 *
 * families.json carries far more than any one page shows: every report's
 * ideas, p values, confidence bounds, phase and reporter breakdowns. These
 * functions hand back only the fields a page displays, so that is all that
 * crosses to the browser.
 *
 * The home page gets summaries with no reports and no ideas. A problem page
 * gets one problem. Neither ever receives the other 13 problems' reports.
 */

import type { Family } from "./site-data";
import { getFamilies } from "./site-data";

export type IdeaSource = "reporter" | "similar report";

export type Idea = {
  text: string;
  source: IdeaSource;
  /** The reports this idea was drawn from. Most cite one; some cite three. */
  acns: number[];
};

export type ProblemReport = {
  acn: number;
  /** Already written out, e.g. "February 2025". */
  date: string;
  summary: string;
  causes: Idea[];
  fixes: Idea[];
  /** How many of this report's ideas the judge did not let through. */
  hidden: number;
};

/** One month's share, for the sparkline on the home page. */
export type MonthShare = { year: number; month: number; share: number };

/** Another problem often named in the same report. */
export type RelatedProblem = {
  slug: string;
  plainName: string;
  /** Of the reports carrying this problem, the share that also carry that one. */
  share: number;
  reports: number;
};

/** What the home page's ruled list shows for one problem. */
export type ProblemSummary = {
  slug: string;
  plainName: string;
  share24: number;
  share25: number;
  significant: boolean;
  codingSensitive: boolean;
  monthly: MonthShare[];
};

/** Everything a single problem's own page shows. */
export type Problem = ProblemSummary & {
  nasaLabel: string;
  means: string;
  subLabels: string[];
  /** The 95% Wilson interval for each year, as [low, high]. */
  ci24: [number, number];
  ci25: [number, number];
  note: string | null;
  oftenWith: RelatedProblem[];
  reports: ProblemReport[];
};

/** A problem page's neighbours, for the links at the bottom. */
export type ProblemNeighbours = {
  problem: Problem;
  previous: { slug: string; plainName: string } | null;
  next: { slug: string; plainName: string } | null;
};

/**
 * The two notes from the approved mockup.
 *
 * They are written here rather than in the data because they are editorial:
 * they say what reading the reports showed, which no column records. Keyed
 * by NASA's label because that is the stable value in families.json.
 *
 * The mockup's wording also carried figures that web/data does not contain,
 * and those clauses are left out rather than retyped from the README.
 */
const NOTES: Record<string, string> = {
  "Flight Deck / Cabin / Aircraft Event":
    "The whole rise sits in NASA’s “Other / Unknown” cabin label. " +
    "Reading those reports showed one topic: escape slides.",
  "Deviation - Speed":
    "More of these happened near the ground — takeoff, climb and final " +
    "approach — and fewer in cruise, though those groups are too small " +
    "to test on their own.",
};

/* ------------------------------------------------------------------ */
/* The shapes families.json actually holds.                            */
/* ------------------------------------------------------------------ */

type RawIdea = { idea: string; source: string; cited_acns: number[] };

type RawReport = {
  acn: number;
  incident_date: string;
  summary: string;
  fixes?: RawIdea[];
  causes?: RawIdea[];
  hidden: number;
};

type RawRelated = {
  family: string;
  plain_name: string;
  slug: string;
  reports: number;
  share: number;
};

type RawFamily = Family & {
  slug: string;
  sub_labels: string[];
  ci_low_2024: number;
  ci_high_2024: number;
  ci_low_2025: number;
  ci_high_2025: number;
  monthly: { year: number; month: number; share: number }[];
  often_with: RawRelated[];
  reports: RawReport[];
};

/** "2025-02" -> "February 2025". */
function formatIncidentDate(value: string): string {
  const [year, month] = value.split("-").map(Number);
  const name = new Date(Date.UTC(2000, month - 1, 1)).toLocaleString("en-US", {
    month: "long",
    timeZone: "UTC",
  });
  return `${name} ${year}`;
}

/** The reporter's own words come first: the judge found them far more reliable. */
function toIdeas(raw: RawIdea[] | undefined): Idea[] {
  return (raw ?? [])
    .map((item) => ({
      text: item.idea,
      source: item.source as IdeaSource,
      acns: item.cited_acns,
    }))
    .sort((a, b) => {
      if (a.source === b.source) return 0;
      return a.source === "reporter" ? -1 : 1;
    });
}

/**
 * Every family, biggest 2025 share first. That is the order the approved
 * mockup lists them in, and the order the previous and next links follow.
 */
function orderedFamilies(): RawFamily[] {
  return (getFamilies() as RawFamily[])
    .slice()
    .sort((a, b) => b.share_2025 - a.share_2025);
}

function toSummary(family: RawFamily): ProblemSummary {
  return {
    slug: family.slug,
    plainName: family.plain_name,
    share24: family.share_2024,
    share25: family.share_2025,
    significant: family.significant,
    codingSensitive: family.coding_sensitive,
    monthly: family.monthly.map((month) => ({
      year: month.year,
      month: month.month,
      share: month.share,
    })),
  };
}

/** The home page's list: no reports, no ideas, no confidence bounds. */
export function getProblemSummaries(): ProblemSummary[] {
  return orderedFamilies().map(toSummary);
}

/** Every slug, for generateStaticParams. */
export function getProblemSlugs(): string[] {
  return orderedFamilies().map((family) => family.slug);
}

/** One problem and its neighbours, or null if the slug is not one of the 14. */
export function getProblem(slug: string): ProblemNeighbours | null {
  const families = orderedFamilies();
  const index = families.findIndex((family) => family.slug === slug);
  if (index === -1) return null;

  const family = families[index];
  const previous = families[index - 1];
  const next = families[index + 1];

  return {
    problem: {
      ...toSummary(family),
      nasaLabel: family.family,
      means: family.means,
      subLabels: family.sub_labels,
      ci24: [family.ci_low_2024, family.ci_high_2024],
      ci25: [family.ci_low_2025, family.ci_high_2025],
      note: NOTES[family.family] ?? null,
      oftenWith: family.often_with.map((other) => ({
        slug: other.slug,
        plainName: other.plain_name,
        share: other.share,
        reports: other.reports,
      })),
      reports: family.reports.map((report) => ({
        acn: report.acn,
        date: formatIncidentDate(report.incident_date),
        summary: report.summary,
        causes: toIdeas(report.causes),
        fixes: toIdeas(report.fixes),
        hidden: report.hidden,
      })),
    },
    previous: previous
      ? { slug: previous.slug, plainName: previous.plain_name }
      : null,
    next: next ? { slug: next.slug, plainName: next.plain_name } : null,
  };
}
