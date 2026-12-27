"""Recalculate bounded first-order peripheral circuit estimates from a JSON list."""

import argparse
import json
import math
import sys
from itertools import product
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def corners(value, tol):
    return value * (1 - tol), value * (1 + tol)


def window(low, high, limit_min, limit_max):
    require(limit_min < limit_max, "empty voltage window")
    return {"v_min": low, "v_max": high, "margin_low_v": low - limit_min,
            "margin_high_v": limit_max - high}


def divider(*, vin_min_v, vin_max_v, top_ohm, bottom_ohm, top_tol, bottom_tol,
            leakage_a, limit_min_v, limit_max_v):
    """Two resistors with a bounded signed DC load at the common node."""
    require(vin_min_v <= vin_max_v, "reversed input range")
    upper = corners(top_ohm, top_tol)
    lower = corners(bottom_ohm, bottom_tol)
    values = [(v - i * a) * b / (a + b)
              for v, a, b, i in product((vin_min_v, vin_max_v), upper, lower,
                                        (-leakage_a, leakage_a))]
    return {**window(min(values), max(values), limit_min_v, limit_max_v),
            "rth_max_ohm": upper[1] * lower[1] / (upper[1] + lower[1])}


def adc(*, bits, source_ohm, series_ohm, switch_ohm, sample_f, available_s):
    require(type(bits) is int and bits > 0, "bits must be a positive integer")
    tau = (source_ohm + series_ohm + switch_ohm) * sample_f
    required = tau * (bits + 1) * math.log(2)
    return {"required_s": required, "margin_sample_s": available_s - required}


def shunt(*, i_min_a, i_max_a, rms_a, shunt_ohm, shunt_tol, gain, gain_tol,
          offset_v, bias_v, limit_min_v, limit_max_v):
    require(i_min_a <= i_max_a, "reversed current range")
    floor = max(i_min_a, -i_max_a, 0)
    require(floor <= rms_a <= max(abs(i_min_a), abs(i_max_a)), "inconsistent RMS")
    rs = corners(shunt_ohm, shunt_tol)
    values = [bias_v + (i * r + e) * g
              for i, r, e, g in product((i_min_a, i_max_a), rs,
                                         (-offset_v, offset_v), corners(gain, gain_tol))]
    return {**window(min(values), max(values), limit_min_v, limit_max_v),
            "shunt_max_w": rms_a ** 2 * rs[1]}


def buck(*, vin_max_v, vout_v, load_a, inductance_min_h, frequency_min_hz,
         peak_limit_a):
    require(vin_max_v > vout_v > 0, "expected vin_max_v > vout_v > 0")
    ripple = vout_v * (1 - vout_v / vin_max_v) / (inductance_min_h * frequency_min_hz)
    require(load_a > ripple / 2, "outside assumed continuous conduction mode")
    peak = load_a + ripple / 2
    return {"ripple_pp_a": ripple, "peak_a": peak, "margin_peak_a": peak_limit_a - peak}


def ldo(*, vin_min_v, vin_max_v, vout_min_v, vout_max_v, load_a, ground_a,
        dropout_max_v, ambient_c, theta_ja_c_per_w, junction_limit_c):
    require(0 < vin_min_v <= vin_max_v and 0 < vout_min_v <= vout_max_v <= vin_max_v,
            "invalid LDO voltage ranges")
    loss = (vin_max_v - vout_min_v) * load_a + vin_max_v * ground_a
    tj = ambient_c + loss * theta_ja_c_per_w
    return {"loss_w": loss, "junction_estimate_c": tj,
            "margin_temp_c": junction_limit_c - tj,
            "margin_dropout_v": vin_min_v - vout_max_v - dropout_max_v}


def bootstrap(*, gate_coulomb, extra_coulomb, drain_a, on_max_s, droop_v,
              effective_f):
    total = gate_coulomb + extra_coulomb + drain_a * on_max_s
    return {"charge_coulomb": total, "required_f": total / droop_v,
            "margin_droop_v": droop_v - total / effective_f}


def crystal(*, load_f, stray_f):
    require(load_f > stray_f, "no positive equal capacitors for this load")
    return {"each_f": 2 * (load_f - stray_f)}


MODELS = {f.__name__: f for f in (divider, adc, shunt, buck, ldo, bootstrap, crystal)}
SIGNED = {"vin_min_v", "vin_max_v", "limit_min_v", "limit_max_v", "i_min_a",
          "i_max_a", "bias_v", "ambient_c", "junction_limit_c"}
ZERO_OK = {"leakage_a", "series_ohm", "switch_ohm", "source_ohm", "rms_a",
           "offset_v", "ground_a", "dropout_max_v", "drain_a", "extra_coulomb", "stray_f"}


def evaluate(case):
    require(isinstance(case, dict) and set(case) == {"name", "kind", "params"},
            "expected exactly name, kind, params")
    name, kind, params = case["name"], case["kind"], case["params"]
    require(isinstance(name, str) and name.strip(), "empty case name")
    require(isinstance(kind, str) and kind in MODELS, "unknown kind")
    require(isinstance(params, dict), "params must be an object")
    for key, value in params.items():
        require(type(value) in (float, int) and math.isfinite(value), f"invalid number: {key}")
        if key.endswith("_tol"):
            require(0 <= value < 1, f"expected fraction in [0, 1): {key}")
        elif key not in SIGNED:
            require(value >= 0 if key in ZERO_OK else value > 0, f"invalid magnitude: {key}")
    result = MODELS[kind](**params)
    require(all(math.isfinite(v) for v in result.values()), "non-finite result")
    flags = [k for k, v in result.items() if k.startswith("margin_") and v < 0]
    return {"name": name, "kind": kind, "result": result, "flags": flags}


def unique_pairs(items):
    require(len(dict(items)) == len(items), "duplicate JSON key")
    return dict(items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    args = parser.parse_args()
    row = 0
    try:
        cases = json.loads(args.cases.read_text(encoding="utf-8-sig"),
                           object_pairs_hook=unique_pairs)
        require(isinstance(cases, list) and cases, "expected a non-empty array")
        results = []
        names = set()
        for row, case in enumerate(cases, 1):
            result = evaluate(case)
            require(result["name"] not in names, "duplicate case name")
            names.add(result["name"])
            results.append(result)
        print(json.dumps(results, indent=2, allow_nan=False))
        return int(any(r["flags"] for r in results))
    except (ValueError, TypeError, OSError, ArithmeticError) as error:
        print(f"{'case ' + str(row) if row else 'input'}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
