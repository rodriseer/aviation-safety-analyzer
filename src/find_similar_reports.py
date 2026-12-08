"""Find the past reports most like a given one, by the words in its narrative.

Reads from PostgreSQL only and writes nothing. The index is built over every
report in the study window, not only the two compared years, because the point
of a search is to reach back as far as the data goes.
"""

import textwrap

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel
from sqlalchemy import text

from build_anomaly_families import family_for_label
from clean_asrs import ANOMALY_COLUMN, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name
from text_cleaning import remove_redaction_tokens

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)
LABEL_COLUMN = "assessments_primary_problem"
SYNOPSIS_COLUMN = "report_1_synopsis"
NARRATIVE_COLUMNS = ["report_1_narrative", "report_2_narrative"]

# The same settings the classifier uses, so the two read a narrative the same
# way: redaction placeholders removed, English stop words dropped, single
# words and word pairs.
MAX_FEATURES = 50_000
NGRAM_RANGE = (1, 2)
MINIMUM_DOCUMENT_FREQUENCY = 2

DEFAULT_TOP_K = 5

# ASRS's analysts use this when they cannot say what the problem was, so two
# reports both marked "Ambiguous" have not been matched on anything.
UNUSABLE_LABEL = "Ambiguous"

EVALUATION_SAMPLE_SIZE = 300
EVALUATION_YEAR = 2025
RANDOM_SEED = 20251207

# One report that is clearly about a single subject, used to show what the
# search returns: "Air carrier Flight Attendant reported avoiding an
# inadvertent escape slide deployment when gate agent opened an armed
# aircraft door."
DEMO_ACN = 2_225_996


def fetch_reports():
    """Read every report, with its narrative, synopsis, label and anomalies."""
    narrative_sql = ", ".join(NARRATIVE_COLUMNS)
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        reports = pd.read_sql(
            text(
                f"SELECT acn, incident_year, incident_month, {narrative_sql}, "
                f"{SYNOPSIS_COLUMN} AS synopsis, "
                f"{LABEL_COLUMN} AS primary_problem, "
                f"{ANOMALY_SQL_COLUMN} AS anomaly_cell "
                f"FROM {REPORTS_TABLE_NAME} ORDER BY acn"
            ),
            connection,
        )

    joined = reports[NARRATIVE_COLUMNS[0]].fillna("")
    for column in NARRATIVE_COLUMNS[1:]:
        joined = joined + " " + reports[column].fillna("")
    reports["narrative_text"] = joined.str.strip()

    reports["incident_date"] = (
        reports["incident_year"].astype(int).astype(str)
        + "-"
        + reports["incident_month"].astype(int).astype(str).str.zfill(2)
    )
    reports["families"] = reports["anomaly_cell"].apply(families_in_cell)
    return reports.reset_index(drop=True)


def families_in_cell(anomaly_cell):
    """Return the set of anomaly families one report's anomaly cell names."""
    if not isinstance(anomaly_cell, str):
        return frozenset()
    families = set()
    for raw_label in anomaly_cell.split(VALUE_SEPARATOR):
        label = raw_label.strip()
        if not label:
            continue
        family = family_for_label(label)
        if family is not None:
            families.add(family)
    return frozenset(families)


def build_index():
    """Read the reports once and turn their narratives into TF-IDF vectors."""
    reports = fetch_reports()
    vectorizer = TfidfVectorizer(
        preprocessor=remove_redaction_tokens,
        stop_words="english",
        ngram_range=NGRAM_RANGE,
        min_df=MINIMUM_DOCUMENT_FREQUENCY,
        max_features=MAX_FEATURES,
    )
    document_vectors = vectorizer.fit_transform(reports["narrative_text"])
    return reports, vectorizer, document_vectors


# Built on first use and kept, so a session that searches many times reads the
# database and fits the vectoriser once.
_INDEX = None


def get_index():
    """Return the index, building it the first time it is asked for."""
    global _INDEX
    if _INDEX is None:
        _INDEX = build_index()
    return _INDEX


def find_similar_reports(
    text_to_match, top_k=DEFAULT_TOP_K, exclude_acn=None, before_acn=None
):
    """Return the reports whose narratives are closest to the given text.

    Similarity is the cosine between TF-IDF vectors: 1 means the same words in
    the same proportions, 0 means no word in common. exclude_acn keeps a report
    from matching itself. before_acn keeps only reports NASA logged earlier,
    which is what makes an answer about a report honest: it can only draw on
    what was already on file.
    """
    reports, vectorizer, document_vectors = get_index()
    query_vector = vectorizer.transform([text_to_match])

    # TF-IDF vectors are unit length, so a dot product is the cosine.
    similarities = linear_kernel(query_vector, document_vectors).ravel()

    results = pd.DataFrame(
        {
            "acn": reports["acn"],
            "similarity": similarities,
            "incident_date": reports["incident_date"],
            "synopsis": reports["synopsis"],
        }
    )
    if exclude_acn is not None:
        results = results[results["acn"] != exclude_acn]
    if before_acn is not None:
        results = results[results["acn"] < before_acn]
    return results.nlargest(top_k, "similarity").reset_index(drop=True)


def neighbours_by_position(document_vectors, query_position, top_k):
    """Return the positions of the closest reports to one already in the index."""
    similarities = linear_kernel(
        document_vectors[query_position], document_vectors
    ).ravel()
    similarities[query_position] = -1  # A report is not its own neighbour.
    return similarities.argsort()[::-1][:top_k]


def evaluate_search(reports, document_vectors, top_k=DEFAULT_TOP_K):
    """Measure how often a neighbour shares the query's problem or anomaly.

    The same measurements on randomly chosen reports say what the numbers
    would be if the search were doing nothing.
    """
    sample = reports[reports["incident_year"] == EVALUATION_YEAR].sample(
        n=EVALUATION_SAMPLE_SIZE, random_state=RANDOM_SEED
    )
    random_generator = pd.Series(range(len(reports)))

    scores = {
        "search": {"problem_hits": 0, "problem_pairs": 0, "family_hits": 0, "family_pairs": 0},
        "random": {"problem_hits": 0, "problem_pairs": 0, "family_hits": 0, "family_pairs": 0},
    }

    for position in sample.index:
        query = reports.loc[position]
        query_problem = (query["primary_problem"] or "").strip()
        query_families = query["families"]

        neighbour_positions = neighbours_by_position(
            document_vectors, position, top_k
        )
        random_positions = (
            random_generator.drop(position)
            .sample(n=top_k, random_state=RANDOM_SEED + int(query["acn"]))
            .to_numpy()
        )

        for name, positions in (
            ("search", neighbour_positions),
            ("random", random_positions),
        ):
            for neighbour_position in positions:
                neighbour = reports.loc[neighbour_position]
                neighbour_problem = (neighbour["primary_problem"] or "").strip()

                # A problem can only be shared if both reports have one that
                # says something.
                if (
                    query_problem
                    and query_problem != UNUSABLE_LABEL
                    and neighbour_problem
                    and neighbour_problem != UNUSABLE_LABEL
                ):
                    scores[name]["problem_pairs"] += 1
                    if neighbour_problem == query_problem:
                        scores[name]["problem_hits"] += 1

                if query_families and neighbour["families"]:
                    scores[name]["family_pairs"] += 1
                    if query_families & neighbour["families"]:
                        scores[name]["family_hits"] += 1

    return scores


def print_evaluation(scores, top_k=DEFAULT_TOP_K):
    """Print the search's hit rates next to the random ones."""
    header = f"{'measure':<34} {'search':>9} {'random':>9} {'pairs':>8}"
    print(header)
    print("-" * len(header))
    for measure, key in (
        ("same primary problem", "problem"),
        ("at least one anomaly family shared", "family"),
    ):
        search_rate = (
            scores["search"][f"{key}_hits"] / scores["search"][f"{key}_pairs"] * 100
        )
        random_rate = (
            scores["random"][f"{key}_hits"] / scores["random"][f"{key}_pairs"] * 100
        )
        print(
            f"{measure:<34} {search_rate:>8.1f}% {random_rate:>8.1f}% "
            f"{scores['search'][f'{key}_pairs']:>8,}"
        )
    print("-" * len(header))
    print(
        f"{EVALUATION_SAMPLE_SIZE} random {EVALUATION_YEAR} reports, "
        f"their {top_k} closest matches each, against {top_k} reports picked at "
        f"random (seed {RANDOM_SEED})."
    )
    print(
        "Pairs where either report has no usable value are left out of that "
        "measure, so the two columns count the same pairs."
    )


def print_results(results):
    """Print one line per match, with its synopsis."""
    for _index, row in results.iterrows():
        print()
        print(
            f"  ACN {int(row['acn']):,}  {row['incident_date']}  "
            f"similarity {row['similarity']:.3f}"
        )
        synopsis = row["synopsis"]
        if not isinstance(synopsis, str) or not synopsis.strip():
            synopsis = "(no synopsis)"
        print(
            textwrap.fill(
                " ".join(synopsis.split()),
                width=94,
                initial_indent="    ",
                subsequent_indent="    ",
            )
        )


if __name__ == "__main__":
    reports, vectorizer, document_vectors = get_index()
    print(f"indexed {len(reports):,} reports")
    print(
        f"{document_vectors.shape[1]:,} words and word pairs in the vocabulary "
        f"(cap {MAX_FEATURES:,})"
    )
    print()

    print(f"=== 1. does the search find related reports? ===")
    scores = evaluate_search(reports, document_vectors)
    print_evaluation(scores)
    print()

    print(f"=== 2. the {DEFAULT_TOP_K} reports most like ACN {DEMO_ACN:,} ===")
    demo = reports[reports["acn"] == DEMO_ACN]
    if demo.empty:
        print(f"ACN {DEMO_ACN:,} is not in the database.")
    else:
        demo_row = demo.iloc[0]
        print(f"  query: ACN {DEMO_ACN:,}  {demo_row['incident_date']}")
        print(
            textwrap.fill(
                " ".join(str(demo_row["synopsis"]).split()),
                width=94,
                initial_indent="    ",
                subsequent_indent="    ",
            )
        )
        print_results(
            find_similar_reports(demo_row["narrative_text"], exclude_acn=DEMO_ACN)
        )
