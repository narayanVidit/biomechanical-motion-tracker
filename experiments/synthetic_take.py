"""Write deterministic, idealized sensor data for the offline pipeline. No hardware."""
import argparse
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "software" / "capture"))
from imu import axis, inv, rotate
from record import ORIENT_FIELDS, RAW_FIELDS


def generate(target):
    target.mkdir(parents=True, exist_ok=False)
    with (target / "imu_raw.csv").open("w", newline="", encoding="utf8") as raw, \
         (target / "orientations.csv").open("w", newline="", encoding="utf8") as orient:
        a, q = csv.writer(raw), csv.writer(orient)
        a.writerow(RAW_FIELDS)
        q.writerow(ORIENT_FIELDS)
        for i in range(401):
            t, ns = i / 50, i * 20_000_000
            # Assumed perfect sensor alignment. Two synthetic impacts per second.
            for name, amplitude in (("chest", 3), ("phone", 33)):
                phase = math.tau * t
                theta = math.radians(amplitude) * math.sin(phase)
                omega = math.radians(amplitude) * math.tau * math.cos(phase)
                pose = axis((1, 0, 0), theta)
                accel = rotate(inv(pose), (0, 0, 9.80665 + 1.3 * math.cos(2 * phase)))
                a.writerow((ns, name, *accel, omega, 0, 0, "", "", ""))
                q.writerow((ns, name, *pose, *pose, 0 if name == "phone" else "", ""))
    (target / "events.csv").write_text("t_ns,event\n1000000000,sync_1\n7000000000,sync_2\n", encoding="utf8")
    print(f"Synthetic 8 s fixture written to {target}. All values are simulated.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="a new empty path")
    generate(parser.parse_args().target)
