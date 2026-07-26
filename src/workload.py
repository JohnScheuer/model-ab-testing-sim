import numpy as np


def _sample_len(rng, mean, sd, lo, hi):
    return int(np.clip(round(rng.normal(mean, sd)), lo, hi))


def build_requests(traffic_cfg, seed):
    rng = np.random.default_rng(seed)
    n = traffic_cfg["request_count"]
    requests = []
    arrival_tick = 0.0

    for i in range(n):
        inter = rng.exponential(1.0 / max(traffic_cfg["arrival_rate_per_tick"], 0.01))
        arrival_tick += inter

        prompt_len = _sample_len(rng, traffic_cfg["prompt_len_mean"], traffic_cfg["prompt_len_sd"], 16, 512)
        output_len = _sample_len(rng, traffic_cfg["output_len_mean"], traffic_cfg["output_len_sd"], 16, 512)
        difficulty = float(np.clip(rng.normal(traffic_cfg["difficulty_mean"], traffic_cfg["difficulty_sd"]), 0.0, 1.0))

        requests.append({
            "request_id": i,
            "arrival_tick": int(round(arrival_tick)),
            "prompt_len": prompt_len,
            "output_len": output_len,
            "difficulty": difficulty,
        })

    return requests
