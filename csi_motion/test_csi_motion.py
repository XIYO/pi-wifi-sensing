"""Tests for csi_motion.py: python3 -m unittest discover -s csi_motion"""

import os
import subprocess
import sys
import tempfile
import threading
import unittest

import csi_motion as cm

HERE = os.path.dirname(os.path.abspath(__file__))
T0 = 1700000000.0


def synth(path, *args):
    subprocess.run([sys.executable, os.path.join(HERE, "synth_pcap.py"), path,
                    "--start", str(T0), *args], check=True, stdout=subprocess.DEVNULL)


def run_capture(path, *extra, store=None):
    args = cm.build_parser().parse_args(["--pcap", path, "--http", "0", *extra])
    args.source_label = "test"
    hub = cm.Hub()
    proc = cm.Processor(args, hub, store)
    for ts, linktype, data in cm.pcap_frames(path, 0, threading.Event()):
        f = cm.parse_csi(ts, linktype, data, args.csi_port, hub.pstats)
        if f is not None:
            proc.feed(f)
    return proc


class HostTest(unittest.TestCase):
    IW = """global
country KR: DFS-JP
	(2400 - 2483 @ 40), (N/A, 23), (N/A)
	(5725 - 5850 @ 80), (N/A, 23), (N/A)

phy#1
country 99: DFS-UNSET
	(2402 - 2482 @ 40), (6, 20), (N/A)
"""

    def test_global_country(self):
        self.assertEqual(cm.parse_reg_country(self.IW), "KR")

    def test_ignores_phy_sections(self):
        self.assertIsNone(cm.parse_reg_country("phy#1\ncountry 99: DFS-UNSET\n"))
        self.assertEqual(cm.parse_reg_country("global\ncountry 00: DFS-UNSET\n"), "00")

    def test_new_clients_get_the_host_info(self):
        hub = cm.Hub()
        hub.publish("host", {"iface": "wlan0", "country": "KR"})
        msg = hub.subscribe().get_nowait().decode()
        self.assertTrue(msg.startswith("event: host\n"))
        self.assertIn('"country":"KR"', msg)


class StaticFileTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "web")
        os.makedirs(os.path.join(self.root, "assets"))
        for rel in ("index.html", "assets/app.js"):
            with open(os.path.join(self.root, rel), "w") as fh:
                fh.write(rel)
        with open(os.path.join(self.tmp.name, "secret.txt"), "w") as fh:
            fh.write("secret")

    def tearDown(self):
        self.tmp.cleanup()

    def test_index_and_assets(self):
        self.assertEqual(cm.static_file(self.root, "/"), os.path.realpath(
            os.path.join(self.root, "index.html")))
        self.assertTrue(cm.static_file(self.root, "/assets/app.js").endswith("app.js"))
        self.assertIsNone(cm.static_file(self.root, "/assets/"))   # no index.html there

    def test_missing(self):
        self.assertIsNone(cm.static_file(self.root, "/nope.js"))
        self.assertIsNone(cm.static_file(os.path.join(self.tmp.name, "absent"), "/"))

    def test_never_leaves_root(self):
        for p in ("/../secret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt",
                  "/..%2fsecret.txt", "//../secret.txt"):
            self.assertIsNone(cm.static_file(self.root, p), p)


class PipelineTest(unittest.TestCase):
    """A synthetic capture through the parser, processor and detector."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pcap = os.path.join(cls.tmp.name, "synth.pcap")
        synth(cls.pcap, "--seconds", "90", "--motion", "40:55")
        cls.proc = run_capture(cls.pcap)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_parses_every_frame(self):
        self.assertGreater(self.proc.hub.pstats.ok, 2500)
        self.assertEqual(self.proc.hub.pstats.unsupported, 0)
        self.assertEqual(self.proc.selected.label, "20 MHz (36/20)")

    def test_skips_one_off_frames(self):
        self.assertGreater(self.proc.outliers, 10)

    def test_detects_the_motion_period_only(self):
        events = list(self.proc.det.events)
        self.assertEqual(len(events), 1, events)
        e = events[0]
        self.assertAlmostEqual(e["start"] - T0, 40, delta=2)
        self.assertAlmostEqual(e["end"] - T0, 56, delta=3)
        self.assertGreater(e["peak"], 3)


class OneOffRunTest(unittest.TestCase):
    """Runs of two or three one-off frames are skipped like single ones."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pcap = os.path.join(cls.tmp.name, "synth.pcap")
        synth(cls.pcap, "--seconds", "90", "--motion", "40:55", "--oneoff", "0.1")
        cls.proc = run_capture(cls.pcap)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_capture_has_runs(self):
        pstats = cm.Hub().pstats
        fcs = []
        for ts, linktype, data in cm.pcap_frames(self.pcap, 0, threading.Event()):
            f = cm.parse_csi(ts, linktype, data, 5500, pstats)
            fcs.append(f.fc)
        runs = sum(1 for i in range(1, len(fcs))
                   if fcs[i] == fcs[i - 1] == 0x08 and (i < 2 or fcs[i - 2] != 0x08))
        self.assertGreater(runs, 10)

    def test_detects_the_motion_period_only(self):
        events = list(self.proc.det.events)
        self.assertEqual(len(events), 1, events)
        self.assertAlmostEqual(events[0]["start"] - T0, 40, delta=2)


class HistoryTest(unittest.TestCase):
    """Samples and events stored while a capture runs, read back per range."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.pcap = os.path.join(cls.tmp.name, "synth.pcap")
        cls.db = os.path.join(cls.tmp.name, "data", "csi.db")
        synth(cls.pcap, "--seconds", "120", "--motion", "40:55")
        store = cm.Store(cls.db)
        cls.proc = run_capture(cls.pcap, store=store)
        cls.proc.finish_event()
        store.close()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_sample_per_second(self):
        h = cm.query_history(self.db, {"range": ["120"], "points": ["120"]}, 2.0)
        self.assertEqual(h["step"], 1)
        self.assertAlmostEqual(h["summary"]["samples"], 120, delta=3)
        self.assertAlmostEqual(h["first"] - T0, 0, delta=1.5)

    def test_motion_in_the_samples_and_events(self):
        h = cm.query_history(self.db, {"range": ["120"], "points": ["120"]}, 2.0)
        moving = [b - T0 for b, _a, _m, frac, *_ in h["points"] if frac]
        self.assertTrue(moving)
        self.assertGreaterEqual(min(moving), 39)
        self.assertLessEqual(max(moving), 59)
        self.assertEqual(h["summary"]["events"], 1)
        self.assertAlmostEqual(h["summary"]["motion_seconds"], 15.5, delta=3)
        e = h["events"][0]
        self.assertEqual(e["stream"], "20 MHz (36/20)")
        self.assertFalse(e["ongoing"])

    def test_buckets_cover_the_range(self):
        h = cm.query_history(self.db, {"range": ["3600"]}, 2.0)
        self.assertEqual(h["step"], 6)
        self.assertLessEqual(len(h["points"]), 21)
        self.assertAlmostEqual(h["summary"]["coverage"], 120 / 3600, delta=0.002)

    def test_running_event_counts(self):
        last = cm.query_history(self.db, {}, 2.0)["last"]
        live = {"start": last - 5, "end": last, "peak": 4.0, "stream": "x"}
        h = cm.query_history(self.db, {"range": ["120"]}, 2.0, live)
        self.assertTrue(h["events"][0]["ongoing"])
        self.assertEqual(h["summary"]["events"], 2)

    def test_old_rows_are_deleted(self):
        db = os.path.join(self.tmp.name, "keep.db")
        s = cm.Store(db, keep_days=60 / 86400)
        for t in range(0, 4000):
            s.add_sample(T0 + t, 1.0, 0.01, 0.01, -55, 35, 35, cm.Store.STILL)
        s.close()
        first = cm.query_history(db, {}, 2.0)["first"]
        self.assertGreaterEqual(first - T0, 3600 - 60)


class BindTest(unittest.TestCase):
    def test_parse_bind(self):
        self.assertEqual(cm.parse_bind("127.0.0.1"), ["127.0.0.1"])
        self.assertEqual(cm.parse_bind("127.0.0.1, 192.0.2.7,127.0.0.1"), ["127.0.0.1", "192.0.2.7"])
        for bad in ("", " , ", "pi.local", "::1"):
            with self.assertRaises(ValueError):
                cm.parse_bind(bad)


if __name__ == "__main__":
    unittest.main()
