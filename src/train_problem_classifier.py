"""Learn a report's primary problem from the narrative its reporter wrote.

Trains on 2024 and is measured once on 2025, so the score says how the model
does on reports written after everything it learned from.
"""

import json
import re
import textwrap
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline

matplotlib.use("Agg")  # Write a file instead of opening a window.
import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from prepare_classifier_data import TESTING_YEAR, TRAINING_YEAR, load_classifier_data

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
CHART_FILE = PROJECT_FOLDER / "charts" / "classifier_confusion_matrix.png"
METRICS_FILE = PROJECT_FOLDER / "results" / "classifier_metrics.json"
MODEL_FILE = PROJECT_FOLDER / "models" / "problem_classifier.joblib"

# The class a model gets for free by always answering the commonest label.
# Anything that cannot beat this has learned nothing.
BASELINE_CLASS = "Human Factors"

C_VALUES = [0.1, 1, 10]
CROSS_VALIDATION_FOLDS = 5
RANDOM_SEED = 20251207
TOP_WORDS_PER_CLASS = 10

# Macro F1 averages the score of every class equally, so a model cannot look
# good by getting only the two big classes right.
SCORING = "f1_macro"

# ASRS blanks out names, airports and registrations with runs of z or x,
# numbered when one report hides several of them: zzz, zzz1, xx, zzzzz2 and so
# on, 67 different spellings across these two years. "zzz" alone is in half of
# all narratives, and the first model ranked it the second strongest word for
# Aircraft, so it was learning how reports are redacted. A pattern removes
# every spelling, including ones a later export might invent, which a fixed
# list of stop words could not.
REDACTION_PATTERN = re.compile(r"\b[zx]+[0-9]*\b", re.IGNORECASE)

SEQUENTIAL_LIGHT = "#ffffff"
SEQUENTIAL_DARK = "#0f4a96"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
SURFACE = "#ffffff"


def remove_redaction_tokens(narrative):
    """Lowercase a narrative and drop ASRS's redaction placeholders.

    This runs before the text is split into words, so the placeholders leave
    no trace in the single words or the word pairs.
    """
    return REDACTION_PATTERN.sub(" ", narrative.lower())


def build_pipeline():
    """Turn narratives into word counts, then weigh the words into a decision."""
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    preprocessor=remove_redaction_tokens,
                    stop_words="english",
                    ngram_range=(1, 2),  # Single words and word pairs.
                    min_df=2,  # A word used in one report alone teaches nothing.
                    max_features=50_000,  # Keep the vocabulary to a size that fits.
                ),
            ),
            (
                "model",
                LogisticRegression(
                    # The classes are very unequal, so each one's errors are
                    # weighted by how rare it is.
                    class_weight="balanced",
                    max_iter=2000,
                ),
            ),
        ]
    )


def score_baseline(test):
    """Score the do-nothing model that always answers the commonest class."""
    predictions = pd.Series([BASELINE_CLASS] * len(test), index=test.index)
    return {
        "rule": f"always {BASELINE_CLASS}",
        "accuracy": accuracy_score(test["label"], predictions),
        "macro_f1": f1_score(
            test["label"], predictions, average="macro", zero_division=0
        ),
    }


def choose_model(train):
    """Pick C by cross-validation inside the training year only.

    The test year is never involved: it has to stay a set of reports the
    model has had no say over.
    """
    search = GridSearchCV(
        build_pipeline(),
        {"model__C": C_VALUES},
        scoring=SCORING,
        cv=StratifiedKFold(
            n_splits=CROSS_VALIDATION_FOLDS, shuffle=True, random_state=RANDOM_SEED
        ),
        # One worker: the folds are small, and a worker per core is the
        # heaviest thing this script would do to the machine.
        n_jobs=1,
    )
    search.fit(train["text"], train["label"])
    return search


def print_cross_validation(search):
    """Show what each setting scored, not only the winner."""
    header = f"{'C':>6} {'macro F1 (mean)':>17} {'std':>8}"
    print(header)
    print("-" * len(header))
    results = search.cv_results_
    for setting, mean_score, standard_deviation in zip(
        results["param_model__C"], results["mean_test_score"], results["std_test_score"]
    ):
        print(f"{setting:>6} {mean_score:>17.3f} {standard_deviation:>8.3f}")
    print("-" * len(header))
    print(
        f"chosen: C = {search.best_params_['model__C']}, "
        f"{CROSS_VALIDATION_FOLDS}-fold macro F1 {search.best_score_:.3f}"
    )


def print_per_class(report):
    """Print precision, recall, F1 and support for every class."""
    header = (
        f"{'class':<36} {'precision':>10} {'recall':>8} {'F1':>7} {'support':>8}"
    )
    print(header)
    print("-" * len(header))
    for label, scores in report.items():
        if label in ("accuracy", "macro avg", "weighted avg"):
            continue
        print(
            f"{label:<36} {scores['precision']:>10.2f} {scores['recall']:>8.2f} "
            f"{scores['f1-score']:>7.2f} {int(scores['support']):>8,}"
        )
    print("-" * len(header))
    for label in ("macro avg", "weighted avg"):
        scores = report[label]
        print(
            f"{label:<36} {scores['precision']:>10.2f} {scores['recall']:>8.2f} "
            f"{scores['f1-score']:>7.2f} {int(scores['support']):>8,}"
        )


def print_top_words(search, class_labels):
    """Show the words that pull hardest towards each class."""
    pipeline = search.best_estimator_
    feature_names = pipeline.named_steps["tfidf"].get_feature_names_out()
    coefficients = pipeline.named_steps["model"].coef_

    for class_index, label in enumerate(class_labels):
        strongest = np.argsort(coefficients[class_index])[::-1][:TOP_WORDS_PER_CLASS]
        words = ", ".join(feature_names[position] for position in strongest)
        print(f"{label}:")
        print(textwrap.fill(words, width=94, initial_indent="  ", subsequent_indent="  "))


def draw_confusion_matrix(test_labels, predictions, class_labels, accuracy, macro_f1):
    """Draw the share of each true class that went to each predicted class."""
    counts = confusion_matrix(test_labels, predictions, labels=class_labels)
    # Normalised along the row, so each row reads "of the reports that really
    # were X, this is where they went" and sums to 100%.
    row_totals = counts.sum(axis=1, keepdims=True)
    # out= gives the skipped cells a real zero: without it, a class with no
    # reports at all would leave whatever was in that memory.
    shares = np.divide(
        counts,
        row_totals,
        out=np.zeros(counts.shape, dtype=float),
        where=row_totals != 0,
    )

    class_count = len(class_labels)
    figure_width = 11.0
    figure_height = 9.4
    title_block_inches = 1.45
    footer_inches = 0.55
    label_inches = 2.5

    figure, axes = plt.subplots(figsize=(figure_width, figure_height))
    figure.patch.set_facecolor(SURFACE)
    figure.subplots_adjust(
        left=label_inches / figure_width,
        right=0.99,
        top=1 - title_block_inches / figure_height,
        bottom=footer_inches / figure_height + 0.14,
    )

    # One hue, light to dark: the cell value is a magnitude, not an identity.
    colormap = LinearSegmentedColormap.from_list(
        "skylens_blue", [SEQUENTIAL_LIGHT, SEQUENTIAL_DARK]
    )
    axes.imshow(shares, cmap=colormap, vmin=0, vmax=1, aspect="auto")

    wrapped_labels = [textwrap.fill(label, 18) for label in class_labels]
    axes.set_xticks(range(class_count))
    axes.set_xticklabels(wrapped_labels, fontsize=9, color=TEXT_PRIMARY)
    axes.set_yticks(range(class_count))
    axes.set_yticklabels(wrapped_labels, fontsize=9, color=TEXT_PRIMARY)
    axes.set_xlabel("Predicted class", fontsize=10.5, color=TEXT_SECONDARY)
    axes.set_ylabel("True class", fontsize=10.5, color=TEXT_SECONDARY)
    axes.tick_params(length=0)
    for side in ("top", "right", "bottom", "left"):
        axes.spines[side].set_visible(False)

    for row in range(class_count):
        for column in range(class_count):
            share = shares[row, column]
            axes.text(
                column,
                row,
                f"{share * 100:.0f}%",
                ha="center",
                va="center",
                fontsize=9.5,
                # White on the dark cells, ink on the light ones, so every
                # number stays readable.
                color="#ffffff" if share > 0.55 else TEXT_PRIMARY,
            )

    text_left = 0.3 / figure_width
    figure.text(
        text_left,
        1 - 0.33 / figure_height,
        f"Where the classifier sent each kind of {TESTING_YEAR} report",
        ha="left",
        va="top",
        fontsize=14.5,
        color=TEXT_PRIMARY,
        weight="bold",
    )
    figure.text(
        text_left,
        1 - 0.72 / figure_height,
        f"Each row is one true class and adds up to 100%; accuracy "
        f"{accuracy * 100:.1f}%, macro F1 {macro_f1:.2f}",
        ha="left",
        va="top",
        fontsize=10.5,
        color=TEXT_SECONDARY,
    )
    figure.text(
        text_left,
        0.22 / figure_height,
        f"Source: NASA ASRS. Trained on {TRAINING_YEAR} narratives, "
        f"tested on {TESTING_YEAR}.",
        ha="left",
        va="center",
        fontsize=9,
        color=TEXT_SECONDARY,
    )

    CHART_FILE.parent.mkdir(exist_ok=True)
    figure.savefig(CHART_FILE, dpi=200, facecolor=SURFACE)
    plt.close(figure)


if __name__ == "__main__":
    train, test = load_classifier_data()
    class_labels = sorted(train["label"].unique())

    print(f"training on {len(train):,} reports from {TRAINING_YEAR}")
    print(f"testing on {len(test):,} reports from {TESTING_YEAR}")
    print(f"{len(class_labels)} classes: {class_labels}")
    print()

    print("=== 1. baseline ===")
    baseline = score_baseline(test)
    print(f"rule     : {baseline['rule']}")
    print(f"accuracy : {baseline['accuracy'] * 100:.1f}%")
    print(f"macro F1 : {baseline['macro_f1']:.3f}")
    print()

    print(f"=== 2. choosing C on {TRAINING_YEAR} only ===")
    search = choose_model(train)
    print_cross_validation(search)
    print()

    print(f"=== 3. measured once on {TESTING_YEAR} ===")
    predictions = search.best_estimator_.predict(test["text"])
    accuracy = accuracy_score(test["label"], predictions)
    macro_f1 = f1_score(test["label"], predictions, average="macro", zero_division=0)
    print(
        f"accuracy : {accuracy * 100:.1f}%  "
        f"(baseline {baseline['accuracy'] * 100:.1f}%)"
    )
    print(f"macro F1 : {macro_f1:.3f}  (baseline {baseline['macro_f1']:.3f})")
    print()

    report = classification_report(
        test["label"], predictions, output_dict=True, zero_division=0
    )
    print_per_class(report)
    print()

    print(f"=== 4. strongest {TOP_WORDS_PER_CLASS} words per class ===")
    print_top_words(search, search.best_estimator_.named_steps["model"].classes_)
    print()

    draw_confusion_matrix(test["label"], predictions, class_labels, accuracy, macro_f1)

    METRICS_FILE.parent.mkdir(exist_ok=True)
    METRICS_FILE.write_text(
        json.dumps(
            {
                "training_year": TRAINING_YEAR,
                "testing_year": TESTING_YEAR,
                "training_reports": len(train),
                "testing_reports": len(test),
                "classes": class_labels,
                "baseline": baseline,
                "chosen_c": search.best_params_["model__C"],
                "cross_validation_macro_f1": search.best_score_,
                "test_accuracy": accuracy,
                "test_macro_f1": macro_f1,
                "per_class": {
                    label: scores
                    for label, scores in report.items()
                    if label not in ("accuracy",)
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Kept out of git: a rebuilt model belongs to whoever runs the script.
    MODEL_FILE.parent.mkdir(exist_ok=True)
    import joblib

    joblib.dump(search.best_estimator_, MODEL_FILE)

    print(f"wrote {CHART_FILE}")
    print(f"wrote {METRICS_FILE}")
    print(f"wrote {MODEL_FILE} (not tracked in git)")
