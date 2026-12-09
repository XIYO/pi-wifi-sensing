"""Tests for csi.py: run from this directory, python3 -m unittest test_csi"""

import base64
import struct
import unittest

import csi

# Output of nexmon_csi's makecsiparams (commit 1232edf) for the same options.
GOLDEN = [
        ('36/80', dict(macs=['02:00:00:00:00:01']), 'KuABEQAAAQACAAAAAAEAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 36/80 -C 1 -N 1 -m 02:00:00:00:00:01
        ('149/80', dict(macs=['02:00:00:00:00:01']), 'm+ABEQAAAQACAAAAAAEAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 149/80 -C 1 -N 1 -m 02:00:00:00:00:01
        ('153/80', dict(macs=[]), 'm+EBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 153/80 -C 1 -N 1
        ('157/80', dict(macs=[]), 'm+IBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 157/80 -C 1 -N 1
        ('161/80', dict(macs=[]), 'm+MBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 161/80 -C 1 -N 1
        ('40/80', dict(macs=[]), 'KuEBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 40/80 -C 1 -N 1
        ('116/80', dict(macs=[]), 'euABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 116/80 -C 1 -N 1
        ('36/20', dict(macs=[]), 'JNABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 36/20 -C 1 -N 1
        ('36', dict(macs=[]), 'JNABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 36 -C 1 -N 1
        ('165', dict(macs=[]), 'pdABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 165 -C 1 -N 1
        ('44/40', dict(macs=[]), 'LtgBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 44/40 -C 1 -N 1
        ('48/40', dict(macs=[]), 'LtkBEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 48/40 -C 1 -N 1
        ('6', dict(macs=[]), 'BhABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 6 -C 1 -N 1
        ('6/20', dict(macs=[]), 'BhABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 6/20 -C 1 -N 1
        ('13', dict(macs=[]), 'DRABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 13 -C 1 -N 1
        ('100/80', dict(macs=['02:00:00:00:00:01','02:00:00:00:00:02'], core=0x3, nss=0xf, first_byte=0x88), 'auAB8wGIAgACAAAAAAECAAAAAAIAAAAAAAAAAAAAAAAAAA=='),  # makecsiparams -c 100/80 -C 0x3 -N 0xf -b 0x88 -m 02:00:00:00:00:01,02:00:00:00:00:02
        ('100/80', dict(macs=[], core=0xf, nss=0x7), 'auABfwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAyAA=='),  # makecsiparams -c 100/80 -C 0xf -N 0x7
        ('36/80', dict(macs=[], delay=100), 'KuABEQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABkAA=='),  # makecsiparams -c 36/80 -C 1 -N 1 -d 100
]


class ParamsTest(unittest.TestCase):
    def test_matches_makecsiparams(self):
        for spec, kw, want in GOLDEN:
            with self.subTest(spec=spec, **kw):
                got = csi.csi_params(spec, **kw)
                self.assertEqual(len(got), 34)
                self.assertEqual(base64.b64encode(got).decode(), want)

    def test_chanspec(self):
        self.assertEqual(csi.chanspec("36/80"), 0xE02A)
        self.assertEqual(csi.chanspec("149/80"), 0xE09B)
        self.assertEqual(csi.chanspec("161/80"), 0xE39B)
        self.assertEqual(csi.chanspec("36"), csi.chanspec("36/20"))

    def test_rejects(self):
        for spec in ("6/40", "36/160", "38/40", "40/40x", "200", "0"):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                csi.chanspec(spec)
        with self.assertRaises(ValueError):
            csi.csi_params("36", macs=["02:00:00:00:00:01"] * 5)
        with self.assertRaises(ValueError):
            csi.csi_params("36", macs=["02:00:00:00:00"])


class VendorTest(unittest.TestCase):
    def test_header(self):
        # WLC_GET_VERSION, sent this way to a Pi 4 on the stock driver
        self.assertEqual(csi.dcmd(1, b"\0" * 4),
                         ["0x01", "0x00", "0x00", "0x00", "0x04", "0x00", "0x00", "0x00",
                          "0x14", "0x00", "0x00", "0x00", "0x00", "0x00", "0x00", "0x00",
                          "0x00", "0x00", "0x00", "0x00", "0x00", "0x00", "0x00", "0x00"])

    def test_set_length_is_data_length(self):
        msg = bytes(int(h, 16) for h in csi.dcmd(500, bytes(34), set_=True))
        self.assertEqual(struct.unpack_from("<IiIII", msg), (500, 34, 20, 1, 0))
        self.assertEqual(len(msg), 54)

    def test_get_var_buffer_holds_the_name(self):
        msg = bytes(int(h, 16) for h in csi.dcmd(262, b"chanspec\0", ret_len=9))
        self.assertEqual(struct.unpack_from("<i", msg, 4)[0], 9)
        self.assertEqual(msg[20:], b"chanspec\0")

    def test_parse_reply(self):
        # reply to WLC_GET_VERSION from the Pi: data attribute, then length attribute
        text = "vendor response: 08 00 02 00 02 00 00 00 06 00 01 00 04 00 00 00 \n\n"
        self.assertEqual(csi.parse_reply(text), b"\x02\0\0\0")

    def test_parse_reply_over_several_lines(self):
        data = bytes(range(20))
        attr = struct.pack("<HH", 24, 2) + data
        hexs = [f"{b:02x}" for b in attr]
        text = "".join(f"vendor response: {' '.join(hexs[i:i + 16])} \n" for i in range(0, len(hexs), 16))
        self.assertEqual(csi.parse_reply(text), data)

    def test_parse_reply_without_data(self):
        with self.assertRaises(csi.Fail):
            csi.parse_reply("command failed: Invalid argument (-22)")


class ParseTest(unittest.TestCase):
    def test_link(self):
        link = "Connected to 02:00:00:00:00:01 (on wlan0)\n\tSSID: test\n\tfreq: 5745.0\n"
        info = ("Interface wlan0\n\tifindex 3\n\ttype managed\n\twiphy 0\n"
                "\tchannel 149 (5745 MHz), width: 80 MHz, center1: 5775 MHz\n")
        self.assertEqual(csi.parse_link(link, info), ("149/80", "02:00:00:00:00:01"))

    def test_link_20_no_ht(self):
        info = "\tchannel 6 (2437 MHz), width: 20 MHz (no HT), center1: 2437 MHz\n"
        self.assertEqual(csi.parse_link("Connected to 02:00:00:00:00:01 (on wlan0)", info),
                         ("6/20", "02:00:00:00:00:01"))

    def test_not_connected(self):
        self.assertEqual(csi.parse_link("Not connected.\n", "\ttype managed\n"), (None, None))

    def test_country(self):
        self.assertEqual(csi.parse_reg_country("global\ncountry KR: DFS-ETSI\n\t(2400 - 2483 @ 40)\n"), "KR")

    def test_country_ignores_phy_sections(self):
        text = "global\ncountry 00: DFS-UNSET\n\nphy#0 (self-managed)\ncountry KR: DFS-ETSI\n"
        self.assertEqual(csi.parse_reg_country(text), "00")
        self.assertIsNone(csi.parse_reg_country("phy#0\ncountry KR: DFS-ETSI\n"))

    def test_ssh_peers(self):
        text = ("0      0      192.0.2.10:22      198.51.100.5:61924\n"
                "0      0      [::ffff:192.0.2.10]:22      [::ffff:192.0.2.20]:50000\n"
                "0      0      [fe80::1%eth0]:22      [fe80::2%eth0]:40000\n")
        self.assertEqual(csi.parse_ssh_peers(text), ["198.51.100.5", "192.0.2.20", "fe80::2"])

    def test_route_dev(self):
        self.assertEqual(csi.parse_route_dev(
            "1.1.1.1 via 192.0.2.1 dev eth0 src 192.0.2.10 uid 1000 \\    cache "), "eth0")
        self.assertIsNone(csi.parse_route_dev("RTNETLINK answers: Network is unreachable"))

    def test_tailscale_ip(self):
        self.assertEqual(csi.parse_tailscale_ip("198.51.100.7\n"), "198.51.100.7")
        self.assertEqual(csi.parse_tailscale_ip("fd7a:115c::1\n198.51.100.7\n"), "198.51.100.7")
        self.assertIsNone(csi.parse_tailscale_ip(""))

    def test_dashboard_bind(self):
        self.assertEqual(csi.dashboard_bind(None), "127.0.0.1")
        self.assertEqual(csi.dashboard_bind("192.0.2.7"), "127.0.0.1,192.0.2.7")
        self.assertEqual(csi.dashboard_bind("127.0.0.1"), "127.0.0.1")
        self.assertEqual(csi.dashboard_bind("0.0.0.0"), "0.0.0.0")
        with self.assertRaises(csi.Fail):
            csi.dashboard_bind("pi.local")


if __name__ == "__main__":
    unittest.main()
