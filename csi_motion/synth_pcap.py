#!/usr/bin/env python3
"""Write a synthetic nexmon_csi capture for trying csi_motion without a Pi.

The channel is a sum of static propagation paths plus one path that moves
during the motion periods. Packets have the UDP/5500 format of the bcm43455c0
(int16 CSI) on channel 36, 20 MHz. A few frames come from "another antenna"
(a different static channel) like the one-off frames of real captures.

  ./synth_pcap.py demo.pcap                          # 180 s, motion at 40-55 s and 100-120 s
  ./synth_pcap.py demo.pcap --seconds 600 --motion 60:80,200:230
  ./csi_motion.py --pcap demo.pcap
"""

import argparse
import cmath
import math
import random
import struct
import time

from csi_motion import LINKTYPE_ETHERNET, PcapWriter

N = 64                       # FFT size of a 20 MHz channel
CHANSPEC = 0xD024            # 5 GHz, 20 MHz, channel 36
CHIP = 101                   # bcm43455c0
DF = 312.5e3                 # subcarrier spacing, Hz
MAC = bytes.fromhex("020000000001")   # locally administered, not a real device
SPORT = DPORT = 5500


def udp_frame(payload):
    udp = struct.pack("!HHHH", SPORT, DPORT, 8 + len(payload), 0) + payload
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 0, 0, 1, 17, 0,
                     bytes([10, 10, 10, 10]), bytes([255, 255, 255, 255]))
    eth = b"\xff" * 6 + MAC + struct.pack("!H", 0x0800)
    return eth + ip + udp


def csi_payload(h, seq, rssi, fc):
    head = struct.pack("<HbB", 0x1111, rssi, fc) + MAC
    head += struct.pack("<HHHH", (seq & 0xFFF) << 4, 0, CHANSPEC, CHIP)
    vals = []
    for i in range(N):
        v = h[i]
        vals += [max(-32768, min(32767, int(round(v.real)))),
                 max(-32768, min(32767, int(round(v.imag))))]
    # the firmware puts six PHY status words over values 28-30 on 20 MHz channels
    vals[56:62] = [0x1234, 0x0042, 0x0000, 0x00ff, 0x0101, 0x0000]
    return head + struct.pack("<%dh" % len(vals), *vals)


class Channel:
    def __init__(self, rnd, paths):
        self.rnd = rnd
        self.paths = [(a, tau * 1e-9, rnd.uniform(0, 2 * math.pi)) for a, tau in paths]

    def response(self, extra=()):
        h = [0j] * N
        for i in range(N):
            k = i if i < N // 2 else i - N
            if k == 0 or abs(k) > 26:
                h[i] = complex(64, 0)            # DC and guard bins hold constants
                continue
            s = 0j
            for a, tau, ph in list(self.paths) + list(extra):
                s += a * cmath.exp(1j * (ph - 2 * math.pi * k * DF * tau))
            h[i] = s
        return h


def parse_periods(s):
    out = []
    for part in filter(None, s.split(",")):
        a, b = part.split(":")
        out.append((float(a), float(b)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", help="pcap file to write")
    ap.add_argument("--seconds", type=float, default=180.0)
    ap.add_argument("--rate", type=float, default=35.0, help="CSI frames per second")
    ap.add_argument("--motion", default="40:55,100:120",
                    help="motion periods in seconds from the start, a:b,c:d")
    ap.add_argument("--start", type=float, default=None,
                    help="unix time of the first frame (default: now - seconds)")
    ap.add_argument("--oneoff", type=float, default=0.02,
                    help="share of frames from \"another antenna\" (default 0.02)")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()

    rnd = random.Random(args.seed)
    periods = parse_periods(args.motion)
    t0 = args.start if args.start is not None else time.time() - args.seconds
    room = Channel(rnd, [(1.0, 12), (0.55, 38), (0.35, 66), (0.2, 95)])
    other = Channel(rnd, [(1.0, 20), (0.7, 45), (0.4, 80)])   # "another antenna"
    person_tau, person_ph = 50e-9, rnd.uniform(0, 2 * math.pi)
    t, seq, n = 0.0, 0, 0
    w = PcapWriter(args.out, LINKTYPE_ETHERNET)
    while t < args.seconds:
        moving = any(a <= t < b for a, b in periods)
        if moving:
            # a walking person: the reflected path changes length by centimeters
            # within a fraction of a second
            person_tau = 50e-9 + 2.5e-9 * math.sin(2 * math.pi * 0.6 * t) \
                + rnd.gauss(0, 0.2e-9)
            person_ph = (person_ph + rnd.uniform(0.3, 0.9)) % (2 * math.pi)
        oneoff = rnd.random() < args.oneoff
        ch = other if oneoff else room
        h = ch.response(() if oneoff else [(0.3, person_tau, person_ph)])
        gain = 400 * 10 ** (rnd.gauss(0, 0.5) / 20)            # AGC steps
        delay = rnd.uniform(-60e-9, 60e-9)                      # timing offset
        common = rnd.uniform(0, 2 * math.pi)
        out = []
        for i, v in enumerate(h):
            k = i if i < N // 2 else i - N
            if k == 0 or abs(k) > 26:
                out.append(v)
                continue
            rot = cmath.exp(1j * (common - 2 * math.pi * k * DF * delay))
            noise = complex(rnd.gauss(0, 0.012), rnd.gauss(0, 0.012))
            out.append((v + noise) * rot * gain)
        fc = 0x08 if oneoff else (0x80 if seq % 4 == 0 else 0x88)
        rssi = int(round(-55 + rnd.gauss(0, 1.5)))
        w.write(t0 + t, udp_frame(csi_payload(out, seq, rssi, fc)))
        seq += 1
        n += 1
        t += rnd.expovariate(args.rate)
    w.close()
    print("%s: %d frames, %.0f s, motion %s" % (args.out, n, args.seconds,
          ", ".join("%g-%g s" % p for p in periods) or "none"))


if __name__ == "__main__":
    main()
