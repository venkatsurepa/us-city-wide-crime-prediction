#!/usr/bin/env python3
"""Figure Assembly Pass — 8 publication figures (5 empirical + 3 methodology).

Read-only from existing parquet/appendix outputs. Saves PNG (300 dpi) + PDF
(vector) per figure to outputs/figures/.
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import seaborn as sns

# ---------------------------------------------------------------- style
FIGDIR = "outputs/figures"
os.makedirs(FIGDIR, exist_ok=True)

CB = sns.color_palette("colorblind")  # colorblind-safe categorical
# named handles into the colorblind palette
C_BLUE, C_ORANGE, C_GREEN, C_RED, C_PURPLE = CB[0], CB[1], CB[2], CB[3], CB[4]
C_GRAY = "0.55"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.titlesize": 9,
    "axes.labelsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.linewidth": 0.6,
    "axes.edgecolor": "0.3",
    "axes.grid": False,
    "savefig.dpi": 300,
    "figure.dpi": 300,
    "pdf.fonttype": 42,   # embed TrueType (editable text in vector PDF)
    "ps.fonttype": 42,
})

CITY_UP = {  # display labels
    "bos": "BOS", "chi": "CHI", "dal": "DAL", "dc": "DC", "den": "DEN",
    "det": "DET", "min": "MIN", "nyc": "NYC", "phi": "PHI", "san": "SAN",
    "sea": "SEA", "sfo": "SFO",
}
ALL_CITIES = sorted(CITY_UP.keys())  # 12, alphabetical
BAND_LABEL = lambda b: b.replace("_", " ").replace("vandalism", "vand.").title()


def save(fig, name):
    png = f"{FIGDIR}/{name}.png"
    pdf = f"{FIGDIR}/{name}.pdf"
    fig.savefig(png, bbox_inches="tight")
    fig.savefig(pdf, bbox_inches="tight")
    plt.close(fig)
    for p in (png, pdf):
        sz = os.path.getsize(p)
        print(f"  saved {p}  ({sz/1024:.1f} KB)")
        if sz > 5 * 1024 * 1024:
            print(f"  !! WARNING {p} exceeds 5 MB")


# ================================================================ E.1
def fig_e1():
    m = pd.read_parquet("outputs/phase52_full_cohort_run/smoke_metrics.parquet")
    bands = sorted(m.band.unique())  # 9 trained bands (spec said 11; data has 9)
    LO, HI = 0.80, 1.25  # soft-flag band
    ncol = 3
    nrow = int(np.ceil(len(bands) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(7, 9), sharex=True)
    axes = axes.ravel()
    ypos = {c: i for i, c in enumerate(ALL_CITIES)}

    for k, band in enumerate(bands):
        ax = axes[k]
        sub = m[m.band == band].set_index("city")
        for c in ALL_CITIES:
            y = ypos[c]
            if c in sub.index:
                r = sub.loc[c]
                est = r.calibration_ratio_mean
                lo, hi = r.calibration_ratio_ci_lo, r.calibration_ratio_ci_hi
                flagged = (est < LO) or (est > HI)
                col = C_RED if flagged else C_BLUE
                ax.plot([lo, hi], [y, y], color=col, lw=1.1, zorder=2)
                ax.plot(est, y, "o", color=col, ms=3.5, zorder=3)
            else:
                # not trained (below threshold / zero-event) — gray dash + rug
                ax.plot(0.5, y, marker="$-$", color=C_GRAY, ms=6, zorder=1)
        ax.axvline(1.0, color="0.25", lw=0.7, ls="--", zorder=0)
        ax.set_title(BAND_LABEL(band), fontsize=8)
        ax.set_yticks(range(len(ALL_CITIES)))
        ax.set_yticklabels([CITY_UP[c] for c in ALL_CITIES], fontsize=6)
        ax.set_ylim(-0.7, len(ALL_CITIES) - 0.3)
        ax.invert_yaxis()
        ax.set_xlim(0.3, 1.6)
        ax.tick_params(length=2)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)

    for k in range(len(bands), len(axes)):
        axes[k].axis("off")

    # shared x-label on bottom row of used axes
    for k in range(len(bands)):
        if k >= len(bands) - ncol:
            axes[k].set_xlabel("Calibration ratio")

    handles = [
        plt.Line2D([], [], color=C_BLUE, marker="o", ms=4, lw=1.1,
                   label="In-range cell [0.80, 1.25]"),
        plt.Line2D([], [], color=C_RED, marker="o", ms=4, lw=1.1,
                   label="Soft-flagged (outside [0.80, 1.25])"),
        plt.Line2D([], [], color=C_GRAY, marker="$-$", ms=7, ls="none",
                   label="Not trained (below 10K / zero-event)"),
        plt.Line2D([], [], color="0.25", ls="--", lw=0.7,
                   label="Perfect calibration (ratio = 1.0)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=2,
               frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Per-(City, Band) Calibration Ratio with 95% Bootstrap CIs",
                 fontsize=10, y=0.995)
    fig.tight_layout(rect=(0, 0.04, 1, 0.985))
    save(fig, "fig_e1_calibration_forest")


# ================================================================ E.2
def fig_e2():
    o = pd.read_parquet("outputs/phase6_fairness_audit_overall.parquet").copy()
    o["abs"] = o.bias_slope_overall.abs()
    o = o.sort_values("abs")  # ascending -> largest at top in barh
    fig, ax = plt.subplots(figsize=(5, 3))
    y = np.arange(len(o))
    for i, (_, r) in enumerate(o.iterrows()):
        sig = bool(r.ci_excludes_zero)
        col = C_BLUE if sig else "#aec7e8"
        err_lo = r.bias_slope_overall - r.bias_ci_lo
        err_hi = r.bias_ci_hi - r.bias_slope_overall
        ax.barh(y[i], r.bias_slope_overall, color=col, height=0.62,
                edgecolor="0.3", lw=0.5, zorder=2)
        ax.errorbar(r.bias_slope_overall, y[i],
                    xerr=[[err_lo], [err_hi]], fmt="none",
                    ecolor="0.2", elinewidth=0.9, capsize=2.5, zorder=3)
    ax.axvline(0, color="0.2", lw=0.8, zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels([a.replace("_", " ") for a in o.axis])
    ax.set_xlabel("Overall bias slope (cohort-pooled)")
    ax.set_title("Per-Axis Overall Fairness Bias", fontsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    handles = [
        mpatches.Patch(color=C_BLUE, label="Significant (CI excludes 0)"),
        mpatches.Patch(color="#aec7e8", label="Not significant"),
    ]
    ax.legend(handles=handles, loc="lower left", frameon=False)
    fig.tight_layout()
    save(fig, "fig_e2_per_axis_overall")


# ================================================================ E.3
def fig_e3():
    pc = pd.read_parquet("outputs/phase6_fairness_audit_per_cell.parquet")
    sub = pc[pc.band == "motor_vehicle_theft"].copy()
    axes_order = ["pct_hispanic", "adi_natrank", "pct_nh_black",
                  "pct_nh_asian", "median_hh_income"]
    cities = sorted(sub.city.unique())  # 11 trained cells (spec said 10)
    sig_block = {"dc", "den", "sfo", "san"}  # §5.4 signature cities
    M = np.full((len(cities), len(axes_order)), np.nan)
    SIG = np.zeros_like(M, dtype=bool)
    for i, c in enumerate(cities):
        for j, ax_name in enumerate(axes_order):
            row = sub[(sub.city == c) & (sub.axis == ax_name)]
            if len(row):
                r = row.iloc[0]
                M[i, j] = r.bias_slope
                SIG[i, j] = (r.bias_ci_lo > 0) or (r.bias_ci_hi < 0)

    fig, ax = plt.subplots(figsize=(6, 5))
    vmax = np.nanmax(np.abs(M))
    im = ax.imshow(M, cmap="RdBu_r", vmin=-vmax, vmax=vmax, aspect="auto")
    ax.set_xticks(range(len(axes_order)))
    ax.set_xticklabels([a.replace("_", " ") for a in axes_order],
                       rotation=30, ha="right")
    ax.set_yticks(range(len(cities)))
    ax.set_yticklabels([CITY_UP[c] for c in cities])
    # annotate values + significance asterisk
    for i in range(len(cities)):
        for j in range(len(axes_order)):
            if np.isnan(M[i, j]):
                continue
            star = "*" if SIG[i, j] else ""
            txt = f"{M[i, j]:.2f}{star}"
            ax.text(j, i, txt, ha="center", va="center", fontsize=6.5,
                    color="black" if abs(M[i, j]) < 0.6 * vmax else "white")
    # highlight signature-city rows with a left bracket / row border
    for i, c in enumerate(cities):
        if c in sig_block:
            ax.add_patch(mpatches.Rectangle(
                (-0.5, i - 0.5), len(axes_order), 1, fill=False,
                edgecolor=C_ORANGE, lw=2.0, zorder=5))
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("Bias slope", fontsize=7)
    cbar.ax.tick_params(labelsize=6)
    ax.set_title("Motor-Vehicle-Theft Per-City × Per-Axis Bias\n"
                 "(* = 95% CI excludes 0; orange = §5.4 signature cities)",
                 fontsize=8.5)
    fig.tight_layout()
    save(fig, "fig_e3_mv_theft_axis_heatmap")


# ================================================================ E.4
def fig_e4():
    t = pd.read_parquet("outputs/phase7_transfer_difficulty.parquet").copy()
    bands = sorted(t.band.unique())  # 8 transfer-eligible bands
    piv = t.pivot(index="target_city", columns="band",
                  values="transfer_difficulty_score")
    piv = piv.reindex(columns=bands)
    # sort targets by mean difficulty descending (hardest at top)
    order = piv.mean(axis=1).sort_values(ascending=False).index
    piv = piv.loc[order]

    fig, ax = plt.subplots(figsize=(7, 5))
    # discrete green->yellow->orange->red for scores 0/1/2/3
    cmap = matplotlib.colors.ListedColormap(
        ["#1a9850", "#fee08b", "#fc8d59", "#d73027"])
    bounds = [-0.5, 0.5, 1.5, 2.5, 3.5]
    norm = matplotlib.colors.BoundaryNorm(bounds, cmap.N)
    data = piv.values.astype(float)
    masked = np.ma.masked_invalid(data)
    cmap.set_bad("0.85")
    im = ax.imshow(masked, cmap=cmap, norm=norm, aspect="auto")
    ax.set_xticks(range(len(bands)))
    ax.set_xticklabels([BAND_LABEL(b) for b in bands], rotation=30, ha="right")
    ax.set_yticks(range(len(piv.index)))
    ax.set_yticklabels([CITY_UP[c] for c in piv.index])
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            if np.isnan(v):
                ax.text(j, i, "—", ha="center", va="center",
                        color="0.4", fontsize=8)
            else:
                lab = "3+" if v >= 3 else str(int(v))
                ax.text(j, i, lab, ha="center", va="center", fontsize=8,
                        color="white" if v >= 2 else "black")
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04,
                        ticks=[0, 1, 2, 3])
    cbar.set_label("Transfer-difficulty score", fontsize=7)
    cbar.ax.set_yticklabels(["0", "1", "2", "3+"])
    cbar.ax.tick_params(labelsize=6)
    ax.set_title("Cross-City Transfer Difficulty by Target × Band\n"
                 "(hardest targets at top; — = not transfer-eligible)",
                 fontsize=8.5)
    fig.tight_layout()
    save(fig, "fig_e4_transfer_difficulty_heatmap")


# ================================================================ E.5
def fig_e5():
    t = pd.read_parquet("outputs/phase7_transfer_difficulty.parquet").copy()
    agg = t.groupby("target_city").agg(
        mean_diff=("transfer_difficulty_score", "mean"),
        n_bands=("band", "nunique")).reset_index()
    agg = agg.sort_values("mean_diff", ascending=True)  # hardest at top in barh
    fig, ax = plt.subplots(figsize=(5, 4))
    y = np.arange(len(agg))
    nmin, nmax = agg.n_bands.min(), agg.n_bands.max()
    norm = matplotlib.colors.Normalize(vmin=nmin, vmax=nmax)
    cmap = sns.color_palette("crest", as_cmap=True)
    colors = [cmap(norm(n)) for n in agg.n_bands]
    ax.barh(y, agg.mean_diff, color=colors, edgecolor="0.3", lw=0.5, height=0.7)
    ax.set_yticks(y)
    ax.set_yticklabels([CITY_UP[c] for c in agg.target_city])
    ax.set_xlabel("Mean transfer-difficulty score")
    ax.set_xlim(0, max(3.2, agg.mean_diff.max() * 1.18))
    # annotate the 4 hardest (top of plot = end of ascending list)
    hardest = agg.tail(4)
    for _, r in hardest.iterrows():
        yi = list(agg.target_city).index(r.target_city)
        ax.text(r.mean_diff + 0.04, yi, f"{r.mean_diff:.2f}",
                va="center", fontsize=7, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    sm = matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap)
    cbar = fig.colorbar(sm, ax=ax, fraction=0.046, pad=0.03)
    cbar.set_label("# trained bands contributing", fontsize=7)
    cbar.ax.tick_params(labelsize=6)
    ax.set_title("Per-Target-City Mean Transfer Difficulty", fontsize=9)
    fig.tight_layout()
    save(fig, "fig_e5_per_target_ranking")


# ================================================================ M.1
def fig_m1():
    # decomposed cities (explicit A/B/C); MIN per spec (clean UCR, =DC); BOS sep.
    rows = [
        ("sfo", 34.54, 4.40, 0.00),
        ("dal", 32.90, 2.42, 0.00),
        ("san", 27.04, 5.41, 0.00),
        ("nyc", 10.65, 3.04, 0.00),
        ("phi", 9.71, 6.28, 0.00),
        ("det", 5.98, 12.56, 0.00),
        ("dc", 0.00, 0.00, 0.00),
        ("min", 0.00, 0.00, 0.00),
    ]
    df = pd.DataFrame(rows, columns=["city", "A", "B", "C"])
    df = df.sort_values("A", ascending=True)  # largest A at top in barh
    fig, ax = plt.subplots(figsize=(6, 4))
    y = np.arange(len(df) + 1)  # +1 reserved slot for BOS at top
    labels = [CITY_UP[c] for c in df.city] + ["BOS"]
    A, B, C = df.A.values, df.B.values, df.C.values
    ax.barh(y[:-1], A, color="0.78", edgecolor="0.3", lw=0.5,
            label="Bucket A (administrative)")
    ax.barh(y[:-1], B, left=A, color="0.50", edgecolor="0.3", lw=0.5,
            label="Bucket B (OOS_spec_omit)")
    ax.barh(y[:-1], C, left=A + B, color=C_RED, edgecolor="0.3", lw=0.5,
            label="Bucket C (unmapped)")
    # BOS placeholder row
    ax.text(1, y[-1], "BOS — Bucket A/B/C not decomposed at Phase 1 "
            "(vintage gap)", va="center", fontsize=6.8, style="italic",
            color="0.3")
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Share of fetched rows (%)")
    ax.set_xlim(0, 45)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="lower right", frameon=False, fontsize=6.8)
    ax.set_title("Per-City Mapping Bucket Decomposition\n"
                 "(Bucket C = 0% for all cities — SCP gate pass)",
                 fontsize=8.5)
    fig.tight_layout()
    save(fig, "fig_m1_bucket_abc_per_city")


# ================================================================ M.2
def _box(ax, xy, w, h, text, fc, ec="0.3", fontsize=7.5, shape="round"):
    x, y = xy
    if shape == "diamond":
        diamond = mpatches.FancyBboxPatch(
            (x - w / 2, y - h / 2), w, h,
            boxstyle="round,pad=0.01,rounding_size=0.25",
            fc=fc, ec=ec, lw=1.0)
        ax.add_patch(diamond)
    else:
        box = FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                             boxstyle="round,pad=0.01,rounding_size=0.04",
                             fc=fc, ec=ec, lw=1.0)
        ax.add_patch(box)
    ax.text(x, y, text, ha="center", va="center", fontsize=fontsize,
            wrap=True, zorder=5)
    return (x, y)


def _arrow(ax, p0, p1, color="0.3", style="-|>", lw=1.2):
    a = FancyArrowPatch(p0, p1, arrowstyle=style, mutation_scale=12,
                        color=color, lw=lw, shrinkA=2, shrinkB=2)
    ax.add_patch(a)


def fig_m2():
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    W, H = 3.4, 0.95
    cx = 5.0
    ys = [9.0, 7.3, 5.6, 3.9, 2.2, 0.6]
    nodes = [
        "Phase 0:\nPlatform classification + mapping-CSV validation",
        "Bucket A/B/C decomposition (per-city)",
        "SCP gate:  Bucket C = 0% required",
        "Phase 1:  Smoke test (BOS) vs four-city reference",
        "Phase 2:  Cohort-wide ingestion + audit",
        "Phase 3:  Covariate-stack integration",
    ]
    fcs = ["#dbe9f6", "#dbe9f6", "#fde8c8", "#dbe9f6", "#dbe9f6", "#d7efd9"]
    shapes = ["round", "round", "diamond", "round", "round", "round"]
    centers = []
    for txt, y, fc, sh in zip(nodes, ys, fcs, shapes):
        w = W if sh != "diamond" else W + 0.3
        centers.append(_box(ax, (cx, y), w, H, txt, fc, shape=sh))
    for i in range(len(centers) - 1):
        _arrow(ax, (cx, ys[i] - H / 2), (cx, ys[i + 1] + H / 2))

    # side drop arrows
    drops = [
        (0, "PHX dropped\n(Phase 0)"),
        (0, "AUS dropped\n(Phase 0)"),
        (4, "CIN dropped\n(Phase 2)"),
        (4, "ATL dropped\n(Phase 2.5)"),
    ]
    side_x = [8.6, 8.6, 8.6, 8.6]
    # place PHX/AUS to the right of Phase 0, CIN/ATL to the right of Phase 2
    placements = [
        (8.7, 9.4, 0), (8.7, 8.5, 0),
        (8.7, 2.6, 4), (8.7, 1.7, 4),
    ]
    for (dx, dy, idx), (_, lbl) in zip(placements, drops):
        ax.text(dx, dy, lbl, ha="center", va="center", fontsize=6.3,
                color=C_RED,
                bbox=dict(boxstyle="round,pad=0.2", fc="#fde3e0",
                          ec=C_RED, lw=0.7))
        _arrow(ax, (cx + W / 2, ys[idx]), (dx - 0.85, dy),
               color=C_RED, lw=1.0, style="-|>")
    ax.set_title("Adapter-Quality Validation Flow (Phase 0 → 3)",
                 fontsize=9.5)
    fig.tight_layout()
    save(fig, "fig_m2_adapter_quality_flow")


# ================================================================ M.3
def fig_m3():
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 11)
    ax.axis("off")

    sources = [
        ("NIBRS Group A\n(SEA, SAN, DAL, DET) ~60 codes", 9.4),
        ("IUCR\n(CHI) ~360 codes", 7.7),
        ("UCR Part I\n(MIN, DC) 10 codes", 6.0),
        ("Vendor RMS\n(BOS, DEN, SFO, PHI, NYC) ~30–90 codes", 4.3),
    ]
    src_w = 0.05  # weights for edge thickness
    code_counts = [60, 360, 10, 90]
    src_centers = []
    for txt, y in sources:
        _box(ax, (1.7, y), 2.6, 1.1, txt, "#dbe9f6", fontsize=6.6)
        src_centers.append((1.7, y))

    # middle: mapping CSV files
    mid_y = 6.6
    _box(ax, (5.0, mid_y), 2.0, 1.5,
         "Mapping CSVs\nmappings/*.csv\n(per-city crosswalks)",
         "#fde8c8", fontsize=6.8)
    mid_left = (4.0, mid_y)
    mid_right = (6.0, mid_y)

    # right: 11 unified categories
    cats = ["homicide", "sexual_assault", "robbery", "aggravated_assault",
            "simple_assault", "burglary", "larceny_theft",
            "motor_vehicle_theft", "property_destruction_vandalism",
            "drug_weapon_public_order", "arson"]
    ys = np.linspace(10.2, 1.0, len(cats))
    for cat, y in zip(cats, ys):
        _box(ax, (8.6, y), 2.3, 0.62, cat.replace("_", " "), "#d7efd9",
             fontsize=6.0)

    # edges: source -> mapping (thickness ~ code count)
    maxc = max(code_counts)
    for (sx, sy), cc in zip(src_centers, code_counts):
        lw = 0.6 + 3.0 * (cc / maxc)
        _arrow(ax, (sx + 1.3, sy), mid_left, color="0.45", lw=lw, style="-|>")
    # edges: mapping -> each category (many-to-one fan)
    for y in ys:
        _arrow(ax, mid_right, (7.45, y), color="0.6", lw=0.6, style="-|>")

    ax.text(1.7, 10.4, "Source code systems", ha="center", fontsize=8,
            fontweight="bold")
    ax.text(5.0, 8.0, "Harmonization", ha="center", fontsize=8,
            fontweight="bold")
    ax.text(8.6, 10.9, "Unified 11-category taxonomy", ha="center",
            fontsize=8, fontweight="bold")
    ax.set_title("Taxonomy Harmonization: Heterogeneous Codes → "
                 "Unified Taxonomy", fontsize=9)
    fig.tight_layout()
    save(fig, "fig_m3_taxonomy_harmonization")


if __name__ == "__main__":
    print("E.1 calibration forest");        fig_e1()
    print("E.2 per-axis overall bias");      fig_e2()
    print("E.3 MV-theft axis heatmap");      fig_e3()
    print("E.4 transfer-difficulty heatmap"); fig_e4()
    print("E.5 per-target ranking");         fig_e5()
    print("M.1 bucket A/B/C per city");      fig_m1()
    print("M.2 adapter-quality flow");       fig_m2()
    print("M.3 taxonomy harmonization");     fig_m3()
    print("DONE")
