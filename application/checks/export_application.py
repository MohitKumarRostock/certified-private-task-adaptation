#!/usr/bin/env python3
"""Export tables and scientific plots from retained protected outputs only."""
import csv
import datetime
from fractions import Fraction as F
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
PUBLIC_DATE = datetime.datetime(2026, 12, 13, tzinfo=datetime.timezone.utc)

def unpack(v):
    if isinstance(v, dict):
        if set(v) <= {"numerator", "denominator", "decimal"} and "numerator" in v and "denominator" in v:
            return F(v["numerator"], v["denominator"])
        return {k: unpack(x) for k, x in v.items()}
    if isinstance(v, list):
        return [unpack(x) for x in v]
    return v

def read(name):
    return unpack(json.loads((BASE / "results" / name).read_text()))

def bound_text(x, upper=False, digits=5):
    scale = 10 ** digits
    a = x.numerator * scale
    integer = -((-a) // x.denominator) if upper else a // x.denominator
    return f"{integer / scale:.{digits}f}"

def interval(row, prefix):
    return f"$[{bound_text(row[prefix+'_lower'])}, {bound_text(row[prefix+'_upper'], True)}]$"

def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    original = read("application_result.json")
    refined = read("post_assessment_box_refinement.json")
    fitted = read("training_models.json")
    out = BASE / "presentation"
    out.mkdir(exist_ok=True)
    all_rows = []
    series = [("all_nodes", "frozen", original["certificates"]["all_nodes"]),
              ("finest", "frozen", original["certificates"]["finest"]),
              ("finest", "post_assessment_refined", refined)]
    for mode, stage, record in series:
        conditional = {(x["tree_index"], x["leaf_cap"]): x for x in record["conditional_iid"]["families"]}
        for row in record["finite_benchmark"]["families"]:
            j, m = row["tree_index"], row["leaf_cap"]
            model = fitted[mode]["trees"][j]["models"][str(m)]
            entry = {"mechanism": mode, "calibration_stage": stage,
                "family": ["score_and_matched_native_G", "ordinary_axis"][j], "leaf_cap": m,
                "retained_leaves": model["used_leaves"], "decoder_ticks": str(model["codebook_ticks"]),
                "q": 10}
            for prefix, obj in [("finite", row), ("conditional_iid", conditional[j, m])]:
                for field in ["fitted_lower", "fitted_upper", "family_lower", "family_upper", "continuous_private_summary_lower_if_bridge_applies"]:
                    entry[f"{prefix}_{field}_exact"] = str(obj[field])
                    entry[f"{prefix}_{field}_decimal"] = format(float(obj[field]), ".12g")
            all_rows.append(entry)
    with (out / "application_intervals.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_rows[0]))
        writer.writeheader(); writer.writerows(all_rows)
    table = [r"\begin{table}[t]", r"\centering\small",
        r"\caption{Four-cell-budget results on the fixed assessment law. Intervals have joint coverage at least $99\%$ over the two assessment releases. The refined rows were derived after assessment using the same event and unchanged predictors. Endpoints are rounded outwards.}",
        r"\label{tab:application_risk}", r"\begin{tabular}{@{}llrcc@{}}", r"\toprule",
        r"Release and calibration & Tree & Cells & Fitted risk & Finite-class optimum \\", r"\midrule"]
    for mode, stage, record in series:
        label = "All nodes; original" if mode == "all_nodes" else "Finest cells; original" if stage == "frozen" else "Finest cells; refined"
        for row in record["finite_benchmark"]["families"]:
            if row["leaf_cap"] != 4: continue
            j = row["tree_index"]
            used = fitted[mode]["trees"][j]["models"]["4"]["used_leaves"]
            table.append(f"{label} & {['Score','Ordinary'][j]} & {used} & {interval(row,'fitted')} & {interval(row,'family')} \\\\")
    table.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    (out / "application_results_table.tex").write_text("\n".join(table) + "\n")
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(6.8, 3.0), sharey=True)
    styles = [("#A65E00", "s", -.14, "All nodes: original"),
              ("#6D87A3", "o", 0, "Finest cells: original"),
              ("#005B8E", "D", .14, "Finest cells: refined after assessment")]
    for j, ax in enumerate(axes):
        for (mode, stage, record), (color, marker, offset, label) in zip(series, styles):
            rows = sorted((x for x in record["finite_benchmark"]["families"] if x["tree_index"] == j), key=lambda x: x["leaf_cap"])
            centers = np.array([float(x["noisy_fitted_risk"]) for x in rows])
            lows = np.array([float(x["fitted_lower"]) for x in rows])
            highs = np.array([float(x["fitted_upper"]) for x in rows])
            ax.errorbar(np.arange(3)+offset, centers, yerr=[centers-lows, highs-centers],
                fmt=marker, markersize=3.8, capsize=3, linewidth=1.1, color=color, label=label)
        ax.axhline(.23, color="#666666", linestyle="--", linewidth=.8)
        ax.set_xticks([0,1,2], ["1", "2", "4"])
        ax.set_xlabel("Maximum retained cells")
        ax.set_title(["Score tree (native G = ordinary)", "All-coordinate ordinary tree"][j], fontsize=9)
        ax.grid(axis="y", color="#E4E7EB", linewidth=.6)
        ax.set_xlim(-.45,2.45)
    axes[0].set_ylabel("Integrated squared prediction risk")
    axes[0].set_ylim(.207,.259)
    axes[0].set_yticks([.21,.22,.23,.24,.25])
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=1, frameon=False, bbox_to_anchor=(.5,-.035), fontsize=8)
    fig.tight_layout(rect=[0,.19,1,1])
    fig.savefig(out / "application_risk_intervals.pdf", bbox_inches="tight",
        metadata={"Title":"Protected application risk intervals", "CreationDate":PUBLIC_DATE, "ModDate":PUBLIC_DATE})
    fig.savefig(out / "application_risk_intervals.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(json.dumps({"status":"exported retained-output tables and figure", "interval_rows":len(all_rows),
        "raw_data_accessed":False, "new_noise_drawn":False, "output_dir":str(out)}, indent=2))

if __name__ == "__main__":
    main()
