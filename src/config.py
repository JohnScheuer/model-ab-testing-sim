RANDOM_SEEDS = [11, 22, 33]

MODELS = {
    "baseline_7b_v1": {
        "name": "baseline_7b_v1",
        "decode_ms_per_token": 2.20,
        "prompt_ms_per_token": 0.120,
        "cost_per_token": 0.0180,
        "quality_base": 0.920,
        "error_rate": 0.005,
    },
    "candidate_7b_v2_good": {
        "name": "candidate_7b_v2_good",
        "decode_ms_per_token": 2.05,
        "prompt_ms_per_token": 0.110,
        "cost_per_token": 0.0170,
        "quality_base": 0.935,
        "error_rate": 0.004,
    },
    "candidate_7b_v2_bad_quality": {
        "name": "candidate_7b_v2_bad_quality",
        "decode_ms_per_token": 2.10,
        "prompt_ms_per_token": 0.115,
        "cost_per_token": 0.0175,
        "quality_base": 0.860,
        "error_rate": 0.012,
    },
    "candidate_7b_v2_bad_latency": {
        "name": "candidate_7b_v2_bad_latency",
        "decode_ms_per_token": 3.40,
        "prompt_ms_per_token": 0.180,
        "cost_per_token": 0.0220,
        "quality_base": 0.930,
        "error_rate": 0.005,
    },
    "candidate_7b_v2_marginal": {
        "name": "candidate_7b_v2_marginal",
        "decode_ms_per_token": 2.25,
        "prompt_ms_per_token": 0.125,
        "cost_per_token": 0.0185,
        "quality_base": 0.915,
        "error_rate": 0.007,
    },
}

BASELINE_MODEL = "baseline_7b_v1"

SCENARIOS = {
    "good_upgrade": {
        "candidate": "candidate_7b_v2_good",
        "description": "candidate is strictly better on all dimensions",
    },
    "bad_quality": {
        "candidate": "candidate_7b_v2_bad_quality",
        "description": "candidate has worse quality and higher error rate",
    },
    "bad_latency": {
        "candidate": "candidate_7b_v2_bad_latency",
        "description": "candidate is 55% slower in decode",
    },
    "marginal_regression": {
        "candidate": "candidate_7b_v2_marginal",
        "description": "candidate is slightly worse, below guardrail thresholds",
    },
}

TRAFFIC = {
    "request_count": 2000,
    "arrival_rate_per_tick": 0.8,
    "prompt_len_mean": 120,
    "prompt_len_sd": 30,
    "output_len_mean": 170,
    "output_len_sd": 42,
    "difficulty_mean": 0.48,
    "difficulty_sd": 0.22,
}

ROLLOUT_POLICIES = [
    {
        "name": "instant_rollout",
        "kind": "baseline",
    },
    {
        "name": "no_rollout_baseline_only",
        "kind": "no_change",
    },
    {
        "name": "fixed_canary_1pct",
        "kind": "fixed_canary",
        "canary_frac": 0.01,
    },
    {
        "name": "fixed_canary_5pct",
        "kind": "fixed_canary",
        "canary_frac": 0.05,
    },
    {
        "name": "progressive_canary",
        "kind": "progressive",
        "stages": [0.01, 0.05, 0.10, 0.25, 0.50, 1.00],
        "stage_duration": 200,
        "strict": False,
    },
    {
        "name": "progressive_canary_strict",
        "kind": "progressive",
        "stages": [0.01, 0.05, 0.10, 0.25, 0.50, 1.00],
        "stage_duration": 200,
        "strict": True,
    },
]

GUARDRAIL_THRESHOLDS = {
    "quality_drop_max":          0.03,
    "latency_increase_frac_max": 0.15,
    "error_rate_increase_max":   0.005,
    "cost_increase_frac_max":    0.10,
}

MIN_SAMPLE_SIZE = 15

POLICY_COLORS = {
    "instant_rollout":            "#d62728",
    "no_rollout_baseline_only":   "#111111",
    "fixed_canary_1pct":          "#ff7f0e",
    "fixed_canary_5pct":          "#bcbd22",
    "progressive_canary":         "#1f77b4",
    "progressive_canary_strict":  "#9467bd",
}

SUMMARY_PATH      = "results/summary.csv"
DECISION_MAP_PATH = "results/decision_map.csv"
STAGE_LOG_PATH    = "results/stage_log.csv"
