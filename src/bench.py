from pathlib import Path
import pandas as pd
import numpy as np

from src.config import (
    RANDOM_SEEDS, TRAFFIC, SCENARIOS, ROLLOUT_POLICIES,
    SUMMARY_PATH, STAGE_LOG_PATH,
)
from src.workload import build_requests
from src.simulator import run_rollout


def run_bench():
    Path(SUMMARY_PATH).parent.mkdir(parents=True, exist_ok=True)

    rows = []
    stage_rows = []
    total = len(SCENARIOS) * len(ROLLOUT_POLICIES) * len(RANDOM_SEEDS)
    done = 0

    for scenario_name, scenario_cfg in SCENARIOS.items():
        print(f"\n{'='*80}")
        print(f"scenario={scenario_name}: {scenario_cfg['description']}")

        for seed in RANDOM_SEEDS:
            requests = build_requests(TRAFFIC, seed)

            for policy in ROLLOUT_POLICIES:
                metrics, stage_log = run_rollout(requests, scenario_cfg, policy, seed)

                row = {
                    "scenario": scenario_name,
                    "candidate": scenario_cfg["candidate"],
                    "seed": seed,
                    "policy": policy["name"],
                    "policy_kind": policy["kind"],
                }
                row.update(metrics)
                rows.append(row)

                for sl in stage_log:
                    sl["scenario"] = scenario_name
                    sl["policy"] = policy["name"]
                    sl["seed"] = seed
                    stage_rows.append(sl)

                done += 1
                rb = "ROLLBACK" if metrics["rolled_back"] else ("FULL" if metrics["fully_rolled_out"] else "partial")
                correct = "OK" if metrics["correct_safety_decision"] else "WRONG"

                print(
                    f"  seed={seed:<2d} "
                    f"policy={policy['name']:28s} "
                    f"exposure={metrics['exposure_to_candidate']*100:5.1f}% "
                    f"bad_exp={metrics['bad_exposure_frac']*100:5.1f}% "
                    f"q_delta={metrics['quality_delta']:+.4f} "
                    f"lat_delta={metrics['latency_delta_frac']*100:+5.1f}% "
                    f"outcome={rb:8s} "
                    f"correct={correct:5s} "
                    f"score={metrics['safety_score']:.1f} "
                    f"[{done}/{total}]"
                )

    df = pd.DataFrame(rows)
    df.to_csv(SUMMARY_PATH, index=False)
    print(f"\nSaved: {SUMMARY_PATH}")

    if stage_rows:
        sdf = pd.DataFrame(stage_rows)
        sdf.to_csv(STAGE_LOG_PATH, index=False)
        print(f"Saved: {STAGE_LOG_PATH}")

    return {"summary": df, "stage_log": pd.DataFrame(stage_rows) if stage_rows else pd.DataFrame()}
