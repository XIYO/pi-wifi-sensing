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


def run_capture(path, *extra):
    args = cm.build_parser().parse_args(["--pcap", path, "--http", "0", *extra])
    args.source_label = "test"
    hub = cm.Hub()
    proc = cm.Processor(args, hub)
    for ts, linktype, data in cm.pcap_frames(path, 0, threading.Event()):
        f = cm.parse_csi(ts, linktype, data, args.csi_port, hub.pstats)
        if f is not None:
            proc.feed(f)
    return proc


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


if __name__ == "__main__":
    unittest.main()
