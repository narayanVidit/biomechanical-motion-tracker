"""Synthetic invariants for calibration, paired packets and recorder files."""
import csv
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'software' / 'capture'))
from imu import IDENTITY, UP, Mounting, PhoneFilter, axis, inv, mul, angle, scale
from record import GuidedCalibration, Receiver, Recording


def histories(chest, arm):
    return [[(i * 50_000_000, q if i % 2 else scale(q, -1)) for i in range(21)]
            for q in (chest, arm)]


def aligned_mount():
    m = Mounting()
    bow = axis((1, 0, 0), -math.pi / 6)
    for pair in [(IDENTITY, IDENTITY), (bow, bow), (IDENTITY, axis((1, 0, 0), math.pi / 2))]:
        m.capture(histories(*pair), UP, 1_000_000_000)
    return m


class TrackerTests(unittest.TestCase):
    def test_common_motion_cancels(self):
        m = aligned_mount()
        q = axis(UP, .7)
        self.assertAlmostEqual(angle(mul(inv(m.body(0, q)), m.body(1, q))), 0, places=5)

    def test_mismatched_bow_rejected(self):
        m = Mounting()
        m.capture(histories(IDENTITY, IDENTITY), UP, 1_000_000_000)
        with self.assertRaises(ValueError):
            m.capture(histories(axis((1, 0, 0), -.6), IDENTITY), UP, 1_000_000_000)
        self.assertEqual(m.stage, 1)

    def test_handshake_waits_for_confirmation(self):
        guide, m = GuidedCalibration(), Mounting()
        guide.receive(["17", "CAPTURE"], 100_000_000, m)
        reply = guide.reply(1_000_000_000, m, histories(IDENTITY, IDENTITY), UP)
        self.assertEqual(reply, b"TSC_CAL_RESULT,17,OK")
        self.assertEqual(m.stage, 0)
        self.assertEqual(guide.receive(["18", "SAVED"], 1_010_000_000, m).stage, 0)
        self.assertEqual(guide.receive(["17", "SAVED"], 1_020_000_000, m).stage, 1)

    def test_flexion_and_pair_window(self):
        r = Receiver("127.0.0.1", ROOT)
        r.mount = aligned_mount()
        r.tracker_packet("TSC1,LIVE,1,0,0,0,3.8", 1_000_000_000)
        r.add_orientation(1_080_000_000, 1, axis((1, 0, 0), math.pi/2))
        self.assertAlmostEqual(r.snapshot(1_080_000_000)["shoulder"][0], 90)
        r.add_orientation(1_081_000_000, 1, IDENTITY)
        self.assertIsNone(r.snapshot(1_081_000_000)["shoulder"])

    def test_singular_pose_hidden(self):
        r = Receiver("127.0.0.1", ROOT)
        r.mount = aligned_mount()
        r.add_orientation(1_000_000_000, 0, IDENTITY)
        r.add_orientation(1_000_000_000, 1, axis((1, 0, 0), math.pi))
        self.assertIsNone(r.snapshot(1_000_000_000)["shoulder"])

    def test_phone_bootstrap_and_dropout(self):
        phone = PhoneFilter()
        packet = "0,0,9.81,0,0,0;"
        for n in range(1, 9):
            reading = phone.feed(packet, n * 20_000_000)
        self.assertEqual(reading[0], IDENTITY)
        self.assertIsNone(phone.feed(packet, 1_000_000_000))

    def test_record_and_sync(self):
        with tempfile.TemporaryDirectory() as temp:
            rec = Recording(Path(temp), 10, {})
            rec.raw_sample(15, "chest", (0, 0, 9.81), (0, 0, 0))
            rec.orientation_sample(16, "chest", IDENTITY, IDENTITY)
            rec.mark(20)
            rec.finish(30)
            with (rec.folder / "events.csv").open() as f:
                self.assertEqual(next(csv.DictReader(f)), {"t_ns": "10", "event": "sync_1"})


if __name__ == "__main__":
    unittest.main()
