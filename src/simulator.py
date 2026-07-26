import numpy as np

from src.config import (
    MODELS, BASELINE_MODEL,
    GUARDRAIL_THRESHOLDS, MIN_SAMPLE_SIZE,
)


def _request_metrics(req, model_cfg, rng):
    prompt_ms = req["prompt_len"] * model_cfg["prompt_ms_per_token"]
    decode_ms = req["output_len"] * model_cfg["decode_ms_per_token"]
    e2e_ms    = prompt_ms + decode_ms

    quality   = model_cfg["quality_base"] - 0.10 * req["difficulty"]
    quality  += rng.normal(0, 0.015)
    quality   = float(np.clip(quality, 0.30, 1.0))

    cost = (
        req["prompt_len"] * model_cfg["cost_per_token"] * 0.3
        + req["output_len"] * model_cfg["cost_per_token"]
    )
    is_error = bool(rng.random() < model_cfg["error_rate"])

    return {"e2e_ms": e2e_ms, "quality": quality, "cost": cost, "is_error": is_error}


def _ref_metrics(req, baseline_cfg):
    prompt_ms = req["prompt_len"] * baseline_cfg["prompt_ms_per_token"]
    decode_ms = req["output_len"] * baseline_cfg["decode_ms_per_token"]
    return {
        "e2e_ms":   prompt_ms + decode_ms,
        "quality":  baseline_cfg["quality_base"],
        "cost":     req["prompt_len"] * baseline_cfg["cost_per_token"] * 0.3
                    + req["output_len"] * baseline_cfg["cost_per_token"],
        "is_error": False,
    }


def _check_guardrails(baseline_metrics, candidate_metrics):
    if len(candidate_metrics) < MIN_SAMPLE_SIZE:
        return True, "insufficient_sample"

    bl_quality = np.mean([m["quality"]  for m in baseline_metrics])
    cd_quality = np.mean([m["quality"]  for m in candidate_metrics])
    bl_latency = np.mean([m["e2e_ms"]   for m in baseline_metrics])
    cd_latency = np.mean([m["e2e_ms"]   for m in candidate_metrics])
    bl_errors  = np.mean([m["is_error"] for m in baseline_metrics])
    cd_errors  = np.mean([m["is_error"] for m in candidate_metrics])
    bl_cost    = np.mean([m["cost"]     for m in baseline_metrics])
    cd_cost    = np.mean([m["cost"]     for m in candidate_metrics])

    quality_drop  = bl_quality - cd_quality
    latency_inc   = (cd_latency - bl_latency) / max(bl_latency, 1e-9)
    error_inc     = cd_errors - bl_errors
    cost_inc      = (cd_cost - bl_cost) / max(bl_cost, 1e-9)

    violations = []
    if quality_drop > GUARDRAIL_THRESHOLDS["quality_drop_max"]:
        violations.append(f"quality_drop={quality_drop:.4f}")
    if latency_inc  > GUARDRAIL_THRESHOLDS["latency_increase_frac_max"]:
        violations.append(f"latency_increase={latency_inc:.4f}")
    if error_inc    > GUARDRAIL_THRESHOLDS["error_rate_increase_max"]:
        violations.append(f"error_increase={error_inc:.4f}")
    if cost_inc     > GUARDRAIL_THRESHOLDS["cost_increase_frac_max"]:
        violations.append(f"cost_increase={cost_inc:.4f}")

    if violations:
        return False, ";".join(violations)
    return True, "passed"


def run_rollout(requests, scenario_cfg, policy_cfg, seed):
    rng           = np.random.default_rng(seed)
    baseline_cfg  = MODELS[BASELINE_MODEL]
    candidate_cfg = MODELS[scenario_cfg["candidate"]]
    policy_kind   = policy_cfg["kind"]
    is_strict     = policy_cfg.get("strict", False)

    all_metrics       = []
    baseline_metrics  = []
    candidate_metrics = []
    stage_log         = []

    ref_baseline = [_ref_metrics(r, baseline_cfg) for r in requests]
    ref_bl_q  = float(np.mean([m["quality"]  for m in ref_baseline]))
    ref_bl_l  = float(np.mean([m["e2e_ms"]   for m in ref_baseline]))
    ref_bl_e  = float(np.mean([m["is_error"] for m in ref_baseline]))
    ref_bl_c  = float(np.mean([m["cost"]     for m in ref_baseline]))

    current_canary_frac  = 0.0
    current_stage_idx    = 0
    stage_request_count  = 0
    rolled_back          = False
    rollback_count       = 0
    hard_stopped         = False  # strict mode: permanently stopped
    fully_rolled_out     = False
    rollback_at_request  = None
    full_rollout_at_request = None

    stages         = []
    stage_duration = 0
    check_interval = MIN_SAMPLE_SIZE

    if policy_kind == "no_change":
        current_canary_frac = 0.0
    elif policy_kind == "baseline":
        current_canary_frac     = 1.0
        fully_rolled_out        = True
        full_rollout_at_request = 0
    elif policy_kind == "fixed_canary":
        current_canary_frac = policy_cfg["canary_frac"]
    elif policy_kind == "progressive":
        stages              = policy_cfg["stages"]
        stage_duration      = policy_cfg["stage_duration"]
        current_canary_frac = stages[0]

    for req in requests:
        if hard_stopped:
            use_candidate = False
        elif fully_rolled_out:
            use_candidate = True
        elif rolled_back and policy_kind == "progressive" and not is_strict:
            # Normal progressive: after rollback, retry from stage 0 after one full stage
            # For simplicity: resume from stage 0 with fresh window
            use_candidate = bool(rng.random() < stages[0])
        else:
            use_candidate = bool(rng.random() < current_canary_frac)

        if use_candidate:
            m = _request_metrics(req, candidate_cfg, rng)
            m["routed_to"] = "candidate"
            candidate_metrics.append(m)
        else:
            m = _request_metrics(req, baseline_cfg, rng)
            m["routed_to"] = "baseline"
            baseline_metrics.append(m)

        m["request_id"] = req["request_id"]
        all_metrics.append(m)

        # Progressive policy logic
        if policy_kind == "progressive" and not fully_rolled_out and not hard_stopped:
            stage_request_count += 1

            if stage_request_count >= stage_duration:
                bl_ref = baseline_metrics if baseline_metrics else ref_baseline
                passed, reason = _check_guardrails(bl_ref, candidate_metrics)

                stage_log.append({
                    "stage_idx":         current_stage_idx,
                    "canary_frac":       current_canary_frac,
                    "requests_in_stage": stage_request_count,
                    "baseline_count":    len(baseline_metrics),
                    "candidate_count":   len(candidate_metrics),
                    "passed":            passed,
                    "reason":            reason,
                    "at_request":        req["request_id"],
                })

                if not passed:
                    rollback_count += 1
                    if is_strict:
                        # Strict: permanent hard stop
                        hard_stopped        = True
                        rolled_back         = True
                        rollback_at_request = req["request_id"]
                        current_canary_frac = 0.0
                    else:
                        # Normal: rollback to previous stage or stage 0
                        rolled_back         = True
                        rollback_at_request = req["request_id"]
                        if current_stage_idx > 0:
                            current_stage_idx  -= 1
                            current_canary_frac = stages[current_stage_idx]
                        else:
                            current_canary_frac = 0.0
                        # Reset candidate window for fresh measurement
                        candidate_metrics = []
                else:
                    rolled_back        = False
                    current_stage_idx += 1
                    if current_stage_idx < len(stages):
                        current_canary_frac = stages[current_stage_idx]
                    else:
                        fully_rolled_out        = True
                        full_rollout_at_request = req["request_id"]
                        current_canary_frac     = 1.0

                stage_request_count = 0

        # Fixed canary logic
        elif policy_kind == "fixed_canary" and not rolled_back:
            n_cd = len(candidate_metrics)
            if n_cd > 0 and n_cd % check_interval == 0:
                bl_ref = baseline_metrics if baseline_metrics else ref_baseline
                passed, reason = _check_guardrails(bl_ref, candidate_metrics)
                stage_log.append({
                    "stage_idx":         0,
                    "canary_frac":       current_canary_frac,
                    "requests_in_stage": n_cd,
                    "baseline_count":    len(baseline_metrics),
                    "candidate_count":   n_cd,
                    "passed":            passed,
                    "reason":            reason,
                    "at_request":        req["request_id"],
                })
                if not passed:
                    rolled_back         = True
                    rollback_at_request = req["request_id"]
                    current_canary_frac = 0.0

    total         = len(all_metrics)
    has_candidate = len(candidate_metrics) > 0
    has_baseline  = len(baseline_metrics)  > 0

    bl_q  = float(np.mean([m["quality"]  for m in baseline_metrics])) if has_baseline else ref_bl_q
    cd_q  = float(np.mean([m["quality"]  for m in candidate_metrics])) if has_candidate else bl_q
    bl_l  = float(np.mean([m["e2e_ms"]   for m in baseline_metrics])) if has_baseline else ref_bl_l
    cd_l  = float(np.mean([m["e2e_ms"]   for m in candidate_metrics])) if has_candidate else bl_l
    bl_e  = float(np.mean([m["is_error"] for m in baseline_metrics])) if has_baseline else ref_bl_e
    cd_e  = float(np.mean([m["is_error"] for m in candidate_metrics])) if has_candidate else bl_e
    bl_c  = float(np.mean([m["cost"]     for m in baseline_metrics])) if has_baseline else ref_bl_c
    cd_c  = float(np.mean([m["cost"]     for m in candidate_metrics])) if has_candidate else bl_c

    overall_quality = float(np.mean([m["quality"]  for m in all_metrics]))
    overall_latency = float(np.mean([m["e2e_ms"]   for m in all_metrics]))
    overall_error   = float(np.mean([m["is_error"] for m in all_metrics]))
    overall_cost    = float(np.mean([m["cost"]     for m in all_metrics]))
    p95_latency     = float(np.percentile([m["e2e_ms"] for m in all_metrics], 95))

    quality_delta      = cd_q - bl_q
    latency_delta_frac = (cd_l - bl_l) / max(bl_l, 1e-9)
    error_rate_delta   = cd_e - bl_e
    cost_delta_frac    = (cd_c - bl_c) / max(bl_c, 1e-9)

    thr = GUARDRAIL_THRESHOLDS
    is_bad_candidate = (
        quality_delta      < -thr["quality_drop_max"]
        or latency_delta_frac > thr["latency_increase_frac_max"]
        or error_rate_delta   > thr["error_rate_increase_max"]
        or cost_delta_frac    > thr["cost_increase_frac_max"]
    )

    exposure_to_candidate = len([m for m in all_metrics if m["routed_to"] == "candidate"]) / max(total, 1)
    bad_exposure_frac     = exposure_to_candidate if is_bad_candidate else 0.0

    # correct_safety_decision: did the policy correctly handle the candidate?
    # fixed canary monitoring indefinitely on a good candidate is correct behavior
    if policy_kind in ("no_change", "baseline"):
        correct_safety_decision = not is_bad_candidate  # baseline: only correct if candidate is good
    elif policy_kind == "fixed_canary":
        if is_bad_candidate:
            correct_safety_decision = rolled_back  # must have rolled back
        else:
            correct_safety_decision = True  # monitoring a good candidate is fine
    else:
        if is_bad_candidate:
            correct_safety_decision = rolled_back or hard_stopped
        else:
            correct_safety_decision = fully_rolled_out

    rollout_requests = full_rollout_at_request if fully_rolled_out else None

    latency_overhead = max(overall_latency / max(ref_bl_l, 1e-9) - 1.0, 0.0)

    safety_score = (
        30.0 * (1.0 - bad_exposure_frac)
        + 30.0 * float(correct_safety_decision)
        + 20.0 * overall_quality
        + 10.0 * (1.0 - overall_error)
        - 10.0 * min(latency_overhead, 2.0)
    )

    return {
        "total_requests":          total,
        "served_baseline":         len(baseline_metrics),
        "served_candidate":        len([m for m in all_metrics if m["routed_to"] == "candidate"]),
        "exposure_to_candidate":   exposure_to_candidate,
        "bad_exposure_frac":       bad_exposure_frac,

        "baseline_quality":        bl_q,
        "candidate_quality":       cd_q,
        "overall_quality":         overall_quality,
        "quality_delta":           quality_delta,

        "baseline_latency_ms":     bl_l,
        "candidate_latency_ms":    cd_l,
        "overall_latency_ms":      overall_latency,
        "p95_latency_ms":          p95_latency,
        "latency_delta_frac":      latency_delta_frac,

        "baseline_error_rate":     bl_e,
        "candidate_error_rate":    cd_e,
        "overall_error_rate":      overall_error,
        "error_rate_delta":        error_rate_delta,

        "baseline_cost":           bl_c,
        "candidate_cost":          cd_c,
        "overall_cost":            overall_cost,
        "cost_delta_frac":         cost_delta_frac,

        "rolled_back":             rolled_back,
        "rollback_count":          rollback_count,
        "hard_stopped":            hard_stopped,
        "rollback_at_request":     rollback_at_request,
        "fully_rolled_out":        fully_rolled_out,
        "full_rollout_at_request": rollout_requests,
        "is_bad_candidate":        is_bad_candidate,
        "correct_safety_decision": correct_safety_decision,

        "safety_score":            safety_score,
    }, stage_log
