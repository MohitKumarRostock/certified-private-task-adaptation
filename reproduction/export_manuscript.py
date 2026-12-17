"""Render the Covertype table, figure and CSV with the manuscript's tree names.

Run from the repository root with python -m reproduction.export_manuscript.
The historical exporter and its inputs stay in application/. All outputs go
to build/manuscript/. No fitting, private release or risk estimation occurs.
"""
import csv
from fractions import Fraction

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from application.checks import export_application as retained

OUT = retained.BASE.parent / "build" / "manuscript"
TREES = ("Score", "All-coordinate")
CSV_INDEX = {"score_and_matched_native_G": 0, "ordinary_axis": 1}
SERIES = (
    ("all_nodes", "frozen", "All nodes; original", "All nodes: original", "#A65E00", "s", -.14),
    ("finest", "frozen", "Finest cells; original", "Finest cells: original", "#6D87A3", "o", 0),
    ("finest", "post_assessment_refined", "Finest cells; refined",
     "Finest cells: refined after assessment", "#005B8E", "D", .14),
)


def load_intervals():
    """Match each CSV row to the retained estimates before writing any output."""
    original = retained.read("application_result.json")["certificates"]
    refined = retained.read("post_assessment_box_refinement.json")
    estimates = {}
    for mode, stage, *_ in SERIES:
        result = original[mode] if stage == "frozen" else refined
        for item in result["finite_benchmark"]["families"]:
            estimates[mode, stage, item["tree_index"], item["leaf_cap"]] = item

    with (retained.BASE / "presentation/application_intervals.csv").open(newline="") as src:
        rows = list(csv.DictReader(src))
    cells = {}
    for row in rows:
        tree = CSV_INDEX[row["family"]]
        row["family"] = TREES[tree] + " tree"
        key = (row["mechanism"], row["calibration_stage"], tree, int(row["leaf_cap"]))
        cells[key] = row["retained_leaves"]
        for field in ("fitted_lower", "fitted_upper", "family_lower", "family_upper"):
            if estimates[key][field] != Fraction(row[f"finite_{field}_exact"]):
                raise ValueError(f"Interval mismatch for {key}, {field}")
    expected = {(mode, stage, tree, cap) for mode, stage, *_ in SERIES
                for tree in range(len(TREES)) for cap in (1, 2, 4)}
    if len(rows) != len(expected) or cells.keys() != expected or estimates.keys() != expected:
        raise ValueError("Unexpected Covertype interval rows")
    return rows, estimates, cells


def export_table(estimates, cells):
    lines = [
        r"\begin{table}[t]", r"\centering\small",
        r"\caption{Four-cell-budget results on the fixed assessment law. Intervals have joint coverage at least $99\%$ over the two assessment releases. The refined rows were derived after assessment using the same event and unchanged predictors. Endpoints are rounded outwards.}",
        r"\label{tab:application_risk}", r"\begin{tabular}{@{}llrcc@{}}", r"\toprule",
        r"Release and calibration & Tree & Cells & Fitted risk & Finite-class optimum \\", r"\midrule",
    ]
    for mode, stage, label, *_ in SERIES:
        for tree, name in enumerate(TREES):
            key = (mode, stage, tree, 4)
            bounds = estimates[key]
            lines.append(f"{label} & {name} & {cells[key]} & "
                         f"{retained.interval(bounds, 'fitted')} & {retained.interval(bounds, 'family')} \\\\")
    lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    (OUT / "application_results_table.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_figure(estimates):
    # Use the released point estimates, which need not be interval midpoints.
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8,
                         "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.0), sharey=True)
    for tree, ax in enumerate(axes):
        for mode, stage, _, label, color, marker, offset in SERIES:
            rows = [estimates[mode, stage, tree, m] for m in (1, 2, 4)]
            centers = np.array([float(r["noisy_fitted_risk"]) for r in rows])
            lows = np.array([float(r["fitted_lower"]) for r in rows])
            highs = np.array([float(r["fitted_upper"]) for r in rows])
            ax.errorbar(np.arange(3) + offset, centers, yerr=[centers - lows, highs - centers],
                        fmt=marker, markersize=3.8, capsize=3, linewidth=1.1, color=color, label=label)
        ax.axhline(.23, color="#666666", linestyle="--", linewidth=.8)
        ax.set_xticks([0, 1, 2], ["1", "2", "4"])
        ax.set_xlabel("Maximum retained cells")
        ax.set_title(TREES[tree] + " tree", fontsize=9)
        ax.grid(axis="y", color="#E4E7EB", linewidth=.6)
        ax.set_xlim(-.45, 2.45)
    axes[0].set_ylabel("Integrated squared prediction risk")
    axes[0].set_ylim(.207, .259)
    axes[0].set_yticks([.21, .22, .23, .24, .25])
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=1, frameon=False, bbox_to_anchor=(.5, -.035), fontsize=8)
    fig.tight_layout(rect=[0, .19, 1, 1])
    fig.savefig(OUT / "application_risk_intervals.pdf", bbox_inches="tight",
                metadata={"Title": "Protected application risk intervals",
                          "CreationDate": retained.PUBLIC_DATE, "ModDate": retained.PUBLIC_DATE})
    fig.savefig(OUT / "application_risk_intervals.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    rows, estimates, cells = load_intervals()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "application_intervals.csv").open("w", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    export_table(estimates, cells)
    export_figure(estimates)
    print(f"Exported the Covertype table, figure and {len(rows)} interval rows to {OUT}")


if __name__ == "__main__":
    main()
