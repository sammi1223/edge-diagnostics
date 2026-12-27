"""Build independent evidence for one boot. Thresholds belong to this 100 kHz fixture."""
from collections import Counter
import math


def telemetry(db, node, boot):
    rows = db.execute("""SELECT seq,status FROM frames
                         WHERE node=? AND boot=? ORDER BY seq""", (node, boot)).fetchall()
    counts = Counter(status for _, status in rows)
    return {
        "samples": len(rows),
        "gaps": rows[-1][0] - rows[0][0] + 1 - len(rows) if rows else 0,
        "bad_crc": counts["bad_crc"],
        "bus_error": counts["bus_error"],
        "out_of_range": counts["out_of_range"],
    }


def electrical(rail_v=None, rise_ns=None, sda_ohm=None):
    """Minimum rail under load, 30–70% rise and unpowered J1.2 to J2.2 resistance."""
    result = {}
    for name, value in (("rail_v", rail_v), ("rise_ns", rise_ns), ("sda_ohm", sda_ohm)):
        if value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError(name)
        result[name] = value
    return result


def estimate_pf(rise_ns, pullup_ohm):
    if not (math.isfinite(pullup_ohm) and pullup_ohm > 0):
        raise ValueError("pullup_ohm")
    return electrical(rise_ns=rise_ns)["rise_ns"] * 1000 / (0.8473 * pullup_ohm)


# Each rule defines required evidence, a predicate and a single bounded intervention.
RULES = {
    "rail": (("rail_v",), lambda f: not 3.1 <= f["rail_v"] <= 3.5,
             "Check the supply and ground at J2 under load before interpreting bus timing."),
    "open_sda": (("bus_error", "sda_ohm"),
                 lambda f: f["bus_error"] > 0 and f["sda_ohm"] > 10,
                 "With power removed, check JP1 and continuity on each side of the shunt."),
    "slow_edge": (("bad_crc", "rise_ns", "rail_v"),
                  lambda f: f["bad_crc"] > 0 and f["rise_ns"] > 1000
                  and 3.1 <= f["rail_v"] <= 3.5,
                  "Shorten the cable and repeat the SDA rise-time and CRC measurements."),
    "transport_gap": (("gaps",), lambda f: f["gaps"] > 0,
                      "Compare missing sequence numbers with the node serial capture."),
    "range": (("out_of_range",), lambda f: f["out_of_range"] > 0,
              "Compare raw sensor words with a reference at a stable temperature."),
    "nominal": (("samples", "gaps", "bad_crc", "bus_error", "out_of_range"),
                lambda f: f["samples"] >= 3 and not any(
                    f[k] for k in ("gaps", "bad_crc", "bus_error", "out_of_range")),
                "Keep this capture as a baseline for the next run."),
}


def candidates(facts):
    matches = [label for label, (keys, check, _) in RULES.items()
               if set(keys) <= facts.keys() and check(facts)]
    if "rail" in matches:
        return ["rail"]
    return matches
