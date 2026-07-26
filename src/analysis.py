import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pathlib import Path

from src.config import DECISION_MAP_PATH, POLICY_COLORS

PLOTS = Path("plots")
PLOTS.mkdir(exist_ok=True)

POLICY_ORDER = [
    "no_rollout_baseline_only",
    "instant_rollout",
    "fixed_canary_1pct",
    "fixed_canary_5pct",
    "progressive_canary",
    "progressive_canary_strict",
]


def _save(fig, name):
    p = PLOTS / name
    fig.savefig(p, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {p}")


def _agg(summary):
    return (
        summary
        .groupby(["scenario", "candidate", "policy", "policy_kind"], as_index=False)
        .mean(numeric_only=True)
    )


def _decision_map(agg):
    ranked = agg.sort_values(
        ["scenario", "safety_score"], ascending=[True, False]
    ).copy()
    ranked["rank"] = ranked.groupby("scenario")["safety_score"].rank(
        method="first", ascending=False
    )
    first  = ranked[ranked["rank"] == 1].copy()
    second = ranked[ranked["rank"] == 2].copy()
    out = first.merge(second, on="scenario", suffixes=("_best", "_second"), how="left")
    out["score_gap"] = out["safety_score_best"] - out["safety_score_second"]

    cols = [
        "scenario",
        "policy_best", "safety_score_best",
        "bad_exposure_frac_best", "correct_safety_decision_best",
        "fully_rolled_out_best", "rollback_count_best",
        "policy_second", "safety_score_second",
        "score_gap",
    ]
    return out[cols].sort_values("scenario")


def _plot_safety_score(agg):
    scenarios = sorted(agg["scenario"].unique())
    fig, axes = plt.subplots(1, len(scenarios), figsize=(4 * len(scenarios), 5), sharey=True)
    if len(scenarios) == 1:
        axes = [axes]
    for ax, sc in zip(axes, scenarios):
        s = agg[agg["scenario"] == sc].set_index("policy")
        vals = [s.loc[p, "safety_score"] if p in s.index else 0 for p in POLICY_ORDER]
        ax.bar([p.replace("_", " ") for p in POLICY_ORDER], vals,
               color=[POLICY_COLORS.get(p, "#888") for p in POLICY_ORDER], alpha=0.85)
        ax.set_title(sc, fontsize=9)
        ax.set_ylabel("safety score")
        ax.grid(True, axis="y", alpha=0.3)
        ax.tick_params(axis="x", labelsize=6, rotation=40)
    fig.suptitle("Safety score by rollout policy", fontsize=12)
    fig.tight_layout()
    _save(fig, "01_safety_score.png")


def _plot_bad_exposure(agg):
    scenarios = sorted(agg["scenario"].unique())
    fig, axes = plt.subplots(1, len(scenarios), figsize=(4 * len(scenarios), 5), sharey=True)
    if len(scenarios) == 1:
        axes = [axes]
    for ax, sc in zip(axes, scenarios):
        s = agg[agg["scenario"] == sc].set_index("policy")
        vals = [s.loc[p, "bad_exposure_frac"] * 100 if p in s.index else 0 for p in POLICY_ORDER]
        ax.bar([p.replace("_", " ") for p in POLICY_ORDER], vals,
               color=[POLICY_COLORS.get(p, "#888") for p in POLICY_ORDER], alpha=0.85)
        ax.set_title(sc, fontsize=9)
        ax.set_ylabel("bad exposure (%)")
        ax.grid(True, axis="y", alpha=0.3)
        ax.tick_params(axis="x", labelsize=6, rotation=40)
    fig.suptitle("User exposure to bad candidate", fontsize=12)
    fig.tight_layout()
    _save(fig, "02_bad_exposure.png")


def _plot_exposure_vs_safety(agg):
    scenarios = sorted(agg["scenario"].unique())
    fig, axes = plt.subplots(1, len(scenarios), figsize=(4 * len(scenarios), 5))
    if len(scenarios) == 1:
        axes = [axes]
    for ax, sc in zip(axes, scenarios):
        s = agg[agg["scenario"] == sc]
        for _, row in s.iterrows():
            ax.scatter(row["exposure_to_candidate"] * 100, row["safety_score"],
                       s=130, color=POLICY_COLORS.get(row["policy"], "#888"), alpha=0.9)
            ax.text(row["exposure_to_candidate"] * 100 + 1, row["safety_score"] + 0.2,
                    row["policy"].replace("_", " "), fontsize=6)
        ax.set_title(sc, fontsize=9)
        ax.set_xlabel("candidate exposure (%)")
        ax.set_ylabel("safety score")
        ax.grid(True, alpha=0.3)
    fig.suptitle("Candidate exposure vs safety score", fontsize=12)
    fig.tight_layout()
    _save(fig, "03_exposure_vs_safety.png")


def _plot_strict_vs_normal(agg):
    comp = agg[agg["policy"].isin(["progressive_canary", "progressive_canary_strict"])].copy()
    scenarios = sorted(comp["scenario"].unique())
    metrics = ["safety_score", "bad_exposure_frac", "fully_rolled_out", "rollback_count"]

    fig, axes = plt.subplots(len(metrics), len(scenarios),
                             figsize=(4 * len(scenarios), 3 * len(metrics)))

    for j, sc in enumerate(scenarios):
        s = comp[comp["scenario"] == sc].set_index("policy")
        for i, metric in enumerate(metrics):
            ax = axes[i][j]
            vals = []
            labels = []
            for p in ["progressive_canary", "progressive_canary_strict"]:
                if p in s.index:
                    vals.append(float(s.loc[p, metric]))
                    labels.append(p.replace("progressive_canary", "prog").replace("_strict", "\nstrict"))
                else:
                    vals.append(0)
                    labels.append(p)
            colors = [POLICY_COLORS.get("progressive_canary", "#1f77b4"),
                      POLICY_COLORS.get("progressive_canary_strict", "#9467bd")]
            ax.bar(labels, vals, color=colors, alpha=0.85)
            if j == 0:
                ax.set_ylabel(metric.replace("_", " "), fontsize=8)
            if i == 0:
                ax.set_title(sc, fontsize=9)
            ax.grid(True, axis="y", alpha=0.3)
            ax.tick_params(axis="x", labelsize=7)

    fig.suptitle("Progressive canary: normal vs strict", fontsize=12)
    fig.tight_layout()
    _save(fig, "04_strict_vs_normal.png")


def _plot_rollout_speed(agg):
    good = agg[agg["scenario"] == "good_upgrade"].copy()
    if good.empty:
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    policies = [p for p in POLICY_ORDER if p in good["policy"].values]
    x = np.arange(len(policies))
    vals = []
    for p in policies:
        row = good[good["policy"] == p]
        if not row.empty and float(row["fully_rolled_out"].values[0]) > 0:
            vals.append(float(row["full_rollout_at_request"].values[0]))
        else:
            vals.append(float("nan"))

    colors = [POLICY_COLORS.get(p, "#888") for p in policies]
    bars = ax.bar(x, [v if not np.isnan(v) else 0 for v in vals], color=colors, alpha=0.85)
    for bar, v in zip(bars, vals):
        if np.isnan(v):
            ax.text(bar.get_x() + bar.get_width() / 2, 5,
                    "never\nrolled out", ha="center", va="bottom", fontsize=7, color="#d62728")

    ax.set_xticks(x)
    ax.set_xticklabels([p.replace("_", " ") for p in policies], fontsize=8, rotation=20, ha="right")
    ax.set_ylabel("requests until full rollout")
    ax.set_title("Rollout speed: requests to complete good upgrade")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    _save(fig, "05_rollout_speed.png")



DEPLOY_DECISION_PATH = Path("results/deployment_decision_map.csv")

ROLLOUT_CAPABLE_POLICIES = [
    "fixed_canary_1pct",
    "fixed_canary_5pct",
    "progressive_canary",
    "progressive_canary_strict",
]


def _deployment_decision_map(agg):
    sub = agg[agg["policy"].isin(ROLLOUT_CAPABLE_POLICIES)].copy()

    sub["rollout_value_score"] = (
        25.0 * (1.0 - sub["bad_exposure_frac"])
        + 25.0 * sub["correct_safety_decision"]
        + 20.0 * sub["fully_rolled_out"]
        + 15.0 * sub["overall_quality"]
        + 10.0 * (1.0 - sub["overall_error_rate"])
        - 5.0  * sub["exposure_to_candidate"].clip(upper=1.0) * (1.0 - sub["correct_safety_decision"])
    )

    ranked = sub.sort_values(
        ["scenario", "rollout_value_score"], ascending=[True, False]
    ).copy()
    ranked["rank"] = ranked.groupby("scenario")["rollout_value_score"].rank(
        method="first", ascending=False
    )

    first  = ranked[ranked["rank"] == 1].copy()
    second = ranked[ranked["rank"] == 2].copy()
    out = first.merge(second, on="scenario", suffixes=("_best", "_second"), how="left")
    out["score_gap"] = out["rollout_value_score_best"] - out["rollout_value_score_second"]

    cols = [
        "scenario",
        "policy_best", "rollout_value_score_best",
        "bad_exposure_frac_best", "fully_rolled_out_best",
        "correct_safety_decision_best", "rollback_count_best",
        "policy_second", "rollout_value_score_second",
        "score_gap",
    ]
    available = [c for c in cols if c in out.columns]
    out = out[available].sort_values("scenario")
    out.to_csv(DEPLOY_DECISION_PATH, index=False)
    return sub, out


def _plot_rollout_value(deploy_agg):
    scenarios = sorted(deploy_agg["scenario"].unique())
    order = ROLLOUT_CAPABLE_POLICIES

    fig, axes = plt.subplots(1, len(scenarios), figsize=(4 * len(scenarios), 5), sharey=True)
    if len(scenarios) == 1:
        axes = [axes]

    for ax, sc in zip(axes, scenarios):
        s = deploy_agg[deploy_agg["scenario"] == sc].set_index("policy")
        vals = [s.loc[p, "rollout_value_score"] if p in s.index else 0 for p in order]
        labels = [p.replace("_", " ") for p in order]
        colors = [POLICY_COLORS.get(p, "#888") for p in order]
        ax.bar(labels, vals, color=colors, alpha=0.85)
        ax.set_title(sc, fontsize=9)
        ax.set_ylabel("rollout value score")
        ax.grid(True, axis="y", alpha=0.3)
        ax.tick_params(axis="x", labelsize=6, rotation=40)

    fig.suptitle("Rollout value score (rollout-capable policies only)", fontsize=12)
    fig.tight_layout()
    _save(fig, "06_rollout_value_score.png")


def _plot_safety_vs_rollout(agg, deploy_agg):
    scenarios = sorted(agg["scenario"].unique())

    fig, axes = plt.subplots(1, len(scenarios), figsize=(4 * len(scenarios), 5))
    if len(scenarios) == 1:
        axes = [axes]

    for ax, sc in zip(axes, scenarios):
        for _, row in agg[agg["scenario"] == sc].iterrows():
            policy = row["policy"]
            rv_row = deploy_agg[
                (deploy_agg["scenario"] == sc) & (deploy_agg["policy"] == policy)
            ]
            if rv_row.empty:
                rv = 0.0
            else:
                rv = float(rv_row["rollout_value_score"].values[0])

            ax.scatter(
                row["safety_score"], rv,
                s=130,
                color=POLICY_COLORS.get(policy, "#888"),
                alpha=0.9,
            )
            ax.text(
                row["safety_score"] + 0.3, rv + 0.3,
                policy.replace("_", " "),
                fontsize=6,
            )

        ax.set_title(sc, fontsize=9)
        ax.set_xlabel("safety score")
        ax.set_ylabel("rollout value score")
        ax.grid(True, alpha=0.3)

    fig.suptitle("Safety score vs rollout value score", fontsize=12)
    fig.tight_layout()
    _save(fig, "07_safety_vs_rollout.png")



POLICY_ROLES_PATH  = Path("results/policy_roles.csv")
SAFEST_POLICY_PATH = Path("results/safest_policy_map.csv")

POLICY_ROLES = [
    {
        "policy":        "instant_rollout",
        "primary_role":  "anti-pattern baseline",
        "strength":      "fastest rollout speed",
        "weakness":      "catastrophic bad exposure — 100% users affected if regression",
        "can_rollout":   True,
        "can_rollback":  False,
        "monitoring":    False,
    },
    {
        "policy":        "no_rollout_baseline_only",
        "primary_role":  "safety ceiling (zero progress)",
        "strength":      "zero bad exposure guaranteed",
        "weakness":      "never deploys improvements",
        "can_rollout":   False,
        "can_rollback":  False,
        "monitoring":    False,
    },
    {
        "policy":        "fixed_canary_1pct",
        "primary_role":  "regression monitoring",
        "strength":      "minimizes bad exposure on regressions (1% ceiling)",
        "weakness":      "never completes rollout — monitoring only",
        "can_rollout":   False,
        "can_rollback":  True,
        "monitoring":    True,
    },
    {
        "policy":        "fixed_canary_5pct",
        "primary_role":  "regression monitoring",
        "strength":      "faster signal than 1pct with slightly higher exposure ceiling",
        "weakness":      "never completes rollout — monitoring only",
        "can_rollout":   False,
        "can_rollback":  True,
        "monitoring":    True,
    },
    {
        "policy":        "progressive_canary",
        "primary_role":  "progressive deployment",
        "strength":      "completes full rollout when candidate passes all stages",
        "weakness":      "retries after failure increase exposure to bad candidate",
        "can_rollout":   True,
        "can_rollback":  True,
        "monitoring":    True,
    },
    {
        "policy":        "progressive_canary_strict",
        "primary_role":  "safe progressive deployment",
        "strength":      "single hard stop on first failure — no retry exposure",
        "weakness":      "less tolerant to noisy early stages — may stop prematurely",
        "can_rollout":   True,
        "can_rollback":  True,
        "monitoring":    True,
    },
]


def _safest_policy_map(agg):
    ranked = agg.sort_values(
        ["scenario", "safety_score"], ascending=[True, False]
    ).copy()
    ranked["rank"] = ranked.groupby("scenario")["safety_score"].rank(
        method="first", ascending=False
    )

    first  = ranked[ranked["rank"] == 1].copy()
    second = ranked[ranked["rank"] == 2].copy()
    out = first.merge(second, on="scenario", suffixes=("_safest", "_second"), how="left")
    out["score_gap"] = out["safety_score_safest"] - out["safety_score_second"]

    cols = [
        "scenario",
        "policy_safest", "safety_score_safest",
        "bad_exposure_frac_safest",
        "policy_second", "safety_score_second",
        "score_gap",
    ]
    available = [c for c in cols if c in out.columns]
    out = out[available].sort_values("scenario")
    out.to_csv(SAFEST_POLICY_PATH, index=False)
    return out


def _build_policy_roles():
    df = pd.DataFrame(POLICY_ROLES)
    df.to_csv(POLICY_ROLES_PATH, index=False)
    return df


def run_analysis(dfs):
    summary = dfs["summary"].copy()

    pd.set_option("display.float_format", "{:.4f}".format)
    pd.set_option("display.max_columns", 60)
    pd.set_option("display.width", 340)

    agg          = _agg(summary)
    decision     = _decision_map(agg)
    deploy_agg, deploy_decision = _deployment_decision_map(agg)
    safest_map   = _safest_policy_map(agg)
    policy_roles = _build_policy_roles()

    decision.to_csv(DECISION_MAP_PATH, index=False)
    print(f"Saved: {DECISION_MAP_PATH}")
    print(f"Saved: {DEPLOY_DECISION_PATH}")
    print(f"Saved: {SAFEST_POLICY_PATH}")
    print(f"Saved: {POLICY_ROLES_PATH}")

    sep = "=" * 120

    print(f"\n{sep}")
    print("POLICY ROLES")
    print(sep)
    print(policy_roles[[
        "policy", "primary_role", "can_rollout", "can_rollback", "monitoring",
        "strength", "weakness",
    ]].to_string(index=False))

    print(f"\n{sep}")
    print("SAFEST POLICY PER SCENARIO (minimize bad exposure)")
    print(sep)
    print(safest_map.to_string(index=False))

    print(f"\n{sep}")
    print("BEST ROLLOUT-CAPABLE POLICY PER SCENARIO (maximize deployment value)")
    print(sep)
    print(deploy_decision.to_string(index=False))

    print(f"\n{sep}")
    print("SAFETY SCOREBOARD (all policies)")
    print(sep)
    print(agg[[
        "scenario", "policy",
        "exposure_to_candidate", "bad_exposure_frac",
        "quality_delta", "latency_delta_frac",
        "error_rate_delta", "rolled_back",
        "rollback_count", "hard_stopped",
        "fully_rolled_out", "correct_safety_decision",
        "safety_score",
    ]].sort_values(["scenario", "safety_score"], ascending=[True, False]).to_string(index=False))

    print(f"\n{sep}")
    print("ROLLOUT VALUE SCOREBOARD (rollout-capable only)")
    print(sep)
    print(deploy_agg[[
        "scenario", "policy",
        "exposure_to_candidate", "bad_exposure_frac",
        "fully_rolled_out", "rollback_count",
        "correct_safety_decision",
        "overall_quality", "rollout_value_score",
    ]].sort_values(["scenario", "rollout_value_score"], ascending=[True, False]).to_string(index=False))

    print(f"\n{sep}")
    print("STRICT VS NORMAL PROGRESSIVE CANARY")
    print(sep)
    comp = agg[agg["policy"].isin(["progressive_canary", "progressive_canary_strict"])][[
        "scenario", "policy",
        "exposure_to_candidate", "bad_exposure_frac",
        "rolled_back", "rollback_count", "hard_stopped",
        "fully_rolled_out", "correct_safety_decision",
        "safety_score",
    ]].sort_values(["scenario", "policy"])
    print(comp.to_string(index=False))

    print(f"\n{sep}")
    print("ROLLOUT SPEED (good_upgrade scenario)")
    print(sep)
    good = agg[agg["scenario"] == "good_upgrade"][[
        "policy", "fully_rolled_out", "full_rollout_at_request",
        "exposure_to_candidate", "overall_quality", "safety_score",
    ]].sort_values("full_rollout_at_request")
    print(good.to_string(index=False))

    if "stage_log" in dfs and not dfs["stage_log"].empty:
        print(f"\n{sep}")
        print("PROGRESSIVE CANARY STAGE LOG (sample)")
        print(sep)
        print(dfs["stage_log"].head(30).to_string(index=False))

    _plot_safety_score(agg)
    _plot_bad_exposure(agg)
    _plot_exposure_vs_safety(agg)
    _plot_strict_vs_normal(agg)
    _plot_rollout_speed(agg)
    _plot_rollout_value(deploy_agg)
    _plot_safety_vs_rollout(agg, deploy_agg)
