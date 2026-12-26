"""Recount anonymous per-frame availability flags and check the export metadata."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent / "coverage"
FLAGS = ("chest_imu", "arm_imu", "video_pose", "phone_mag_yaw")


def summarize(path):
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    totals = dict.fromkeys(FLAGS, 0)
    count = 0
    with path.open(encoding="utf-8", newline="") as handle:
        for count, row in enumerate(csv.DictReader(handle), 1):
            if int(row["frame"]) != count:
                raise ValueError(f"{path.name}: unexpected frame at row {count}")
            for name in FLAGS:
                if row[name] not in ("0", "1"):
                    raise ValueError(f"{path.name}: invalid {name} at frame {count}")
                totals[name] += int(row[name])
    if not count:
        raise ValueError(f"{path.name}: empty export")
    for key in FLAGS[:3]:
        if totals[key] != meta[key + "_frames"]:
            raise ValueError(f"{path.name}: {key} disagrees with timing metadata")
    return count, count / meta["fps"], totals


if __name__ == "__main__":
    print("Export      Frames   Seconds   Chest    Arm   Video    Mag")
    for number in range(1, 6):
        path = HERE / f"export-{number}.csv"
        n, seconds, total = summarize(path)
        print(f"{path.stem:10} {n:7} {seconds:9.2f} " +
              " ".join(f"{total[key]:6}" for key in FLAGS))
