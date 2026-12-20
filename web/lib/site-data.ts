/**
 * The only place the website reads data.
 *
 * Every file here is read from web/data/, which src/export_site_data.py
 * writes from the analysis results. Nothing is computed from the reports
 * themselves, so a number on the site cannot drift away from a number in
 * results/.
 *
 * These functions use the file system, so they only run while the site is
 * being built. That is on purpose: the finished site is plain HTML and has
 * no server to call.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";

import type { IdeaSource } from "./problems";

/** One of the 14 anomaly families, as families.json stores it. */
export type Family = {
  /** NASA's own label, e.g. "Deviation / Discrepancy - Procedural". */
  family: string;
  /** The plain English name shown to readers first. */
  plain_name: string;
  means: string;
  /** Percent of 2024 reports that mentioned this family. */
  share_2024: number;
  /** Percent of 2025 reports that mentioned this family. */
  share_2025: number;
  /** share_2025 minus share_2024, in percentage points. */
  change_points: number;
  p_value: number;
  /** True when the change beat chance after the Bonferroni correction. */
  significant: boolean;
  /** True when NASA's tagging change makes this family untrustworthy to compare. */
  coding_sensitive: boolean;
};

/** One year of the escape slide keyword count. */
export type SlideYear = {
  year: number;
  /** Every report in that year. */
  reports: number;
  /** How many of them mentioned an escape slide phrase. */
  mentions: number;
  /** mentions as a percent of reports. */
  share: number;
};

/** One month of the keyword count. A month outside the export has no share. */
export type SlideMonth = {
  year: number;
  month: number;
  /** Every report that month. */
  reports: number;
  /** How many of them mentioned an escape slide phrase. */
  mentions: number;
  share: number | null;
};

/** One year of one of the three ways the rise was measured. */
export type MeasureYear = {
  year: number;
  reports: number;
  /** What the share is out of: all reports, or reports that named a part. */
  of_reports: number;
  share: number;
  /** The 95% Wilson interval. */
  ci_low: number;
  ci_high: number;
};

/**
 * The same rise, counted a different way. All three are built in
 * src/export_site_data.py from counts another script already made, and the
 * export fails if they stop matching the README.
 */
export type SlideMeasure = {
  key: string;
  name: string;
  what_of: string;
  years: MeasureYear[];
  p_value: number;
  significant: boolean;
  /** Only the part measurement has one: the row it matches in the parts list. */
  part_slug?: string;
};

/**
 * One graded idea, written by a model and let through by the judge. The
 * problem pages carry the same thing under different key names, so this is
 * mapped onto their Idea shape before it reaches the shared list.
 */
export type SlideIdea = {
  idea: string;
  source: IdeaSource;
  cited_acns: number[];
};

/** One of the five reports read for the escape slide finding. */
export type SlideReport = {
  acn: number;
  incident_date: string;
  summary: string;
  fixes: SlideIdea[];
  causes: SlideIdea[];
  /** Ideas the judge hid as unsupported, irrelevant or not actionable. */
  hidden: number;
};

export type EscapeSlides = {
  phrases: string[];
  months: SlideMonth[];
  years: SlideYear[];
  measures: SlideMeasure[];
  reports: SlideReport[];
};

/* ---------------------------------------------------------------------- */
/* How the AI is checked, from ai_check.json.                              */
/* ---------------------------------------------------------------------- */

/** The judge answers each question separately, and may answer "partly". */
export type Verdict = "yes" | "partly" | "no";

/** One prevention idea, with the three verdicts it was given. */
export type GradedIdea = {
  family: string;
  source: IdeaSource;
  supported: Verdict;
  relevant: Verdict;
  actionable: Verdict;
  /** Whether the site shows it: supported and relevant both "yes". */
  shown: boolean;
};

/** The tally for one of the two places an idea can come from. */
export type IdeaTotals = {
  ideas: number;
  shown: number;
  fixes: number;
  causes: number;
  hidden: number;
};

/** One model's score on the ten reports both models were given. */
export type ModelRun = {
  dataset: string;
  model: string;
  ideas: number;
  strict_passes: number;
  rate: number;
};

export type AiCheck = {
  /** How many reports the ideas were written for. */
  reports: number;
  ideas: GradedIdea[];
  totals_by_source: Record<IdeaSource, IdeaTotals>;
  models: { writing: string; judging: string };
  model_comparison: {
    reports: number;
    rule: string;
    models: ModelRun[];
  };
};

/** The facts about the dataset as a whole, from site_summary.json. */
/** One of NASA's label sets, and the file that groups it. */
export type Grouping = {
  name: string;
  count: number;
  /** Path inside the repository, e.g. "reference/anomaly_families.csv". */
  file: string;
};

/** How the work was done, for the method section. */
export type Method = {
  source: { name: string; exported_on: string };
  labels_per_report: {
    step_acn: number;
    before: number;
    after: number;
    by_year: { year: number; labels: number }[];
  };
  testing: {
    confidence_level: number;
    significance_level: number;
    tests: number;
    threshold: number;
  };
  groupings: Grouping[];
};

export type Classifier = {
  training_year: number;
  testing_year: number;
  testing_reports: number;
  accuracy: number;
  macro_f1: number;
  baseline_rule: string;
  baseline_accuracy: number;
  baseline_macro_f1: number;
};

export type SiteSummary = {
  total_reports: number;
  reports_per_year: { year: number; reports: number }[];
  study_window: {
    years: number[];
    first_month: number;
    last_month: number;
    compared_years: number[];
  };
  classifier: Classifier;
  method: Method;
};

const DATA_FOLDER = join(process.cwd(), "data");

function readData<T>(fileName: string): T {
  return JSON.parse(readFileSync(join(DATA_FOLDER, fileName), "utf8")) as T;
}

export function getFamilies(): Family[] {
  return readData<Family[]>("families.json");
}

export function getEscapeSlides(): EscapeSlides {
  return readData<EscapeSlides>("escape_slides.json");
}

export function getAiCheck(): AiCheck {
  return readData<AiCheck>("ai_check.json");
}

export function getSiteSummary(): SiteSummary {
  return readData<SiteSummary>("site_summary.json");
}

/* ---------------------------------------------------------------------- */
/* Shared formatting, so every page writes a number the same way.          */
/* ---------------------------------------------------------------------- */

/** 12317 -> "12,317". */
export function formatCount(value: number): string {
  return value.toLocaleString("en-US");
}

/** 5.67 -> "5.7". Shares are already percentages in the data. */
export function formatShare(value: number): string {
  return value.toFixed(1);
}

/** The months covered, e.g. "January to September". */
export function formatStudyMonths(summary: SiteSummary): string {
  const monthName = (month: number) =>
    new Date(Date.UTC(2000, month - 1, 1)).toLocaleString("en-US", {
      month: "long",
      timeZone: "UTC",
    });
  const { first_month, last_month } = summary.study_window;
  return `${monthName(first_month)} to ${monthName(last_month)}`;
}

/** The years covered, e.g. "2023–2025" (an en dash, as DESIGN.md requires). */
export function formatStudyYears(summary: SiteSummary): string {
  const years = summary.study_window.years;
  return `${years[0]}–${years[years.length - 1]}`;
}
