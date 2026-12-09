#!/usr/bin/env python3
"""Turn CSI capture on and off on a Raspberry Pi 4 (BCM43455c0).

    sudo devices/rpi4/csi.py on                 # channel and BSSID of the current connection
    sudo devices/rpi4/csi.py on -c 149/80 -m <BSSID>
    sudo devices/rpi4/csi.py status
    sudo devices/rpi4/csi.py off
    devices/rpi4/csi.py params -c 149/80 -m <BSSID>    # print the CSI config only

on   copies the nexmon_csi firmware to /run, points firmware_class.path at it
     and reloads brcmfmac, takes wlan0 away from NetworkManager, sends the CSI
     config and monitor mode to the firmware, and reads the channel back.
off  reloads brcmfmac with the stock firmware and gives wlan0 back to
     NetworkManager.

Commands reach the firmware through the brcmfmac vendor command of the stock
driver ("iw dev wlan0 vendor"), so nothing has to be built on the Pi. Nothing
is written outside /run and /sys: a reboot also restores everything.
Python 3 standard library and iw only.
"""

import argparse
import base64
import os
import re
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FW_DEFAULT = os.path.join(ROOT, "out", "brcmfmac43455-sdio.bin")
FW_NAME = "brcmfmac43455-sdio"
CSI_FW_VERSION = "7.45.189"          # the firmware nexmon_csi patches
STAGE = "/run/pi-wifi-sensing/fw"    # tmpfs: gone after a reboot
FW_PATH_PARAM = "/sys/module/firmware_class/parameters/path"
IFACE = "wlan0"

# brcmfmac vendor command: Broadcom OUI, subcommand 1 (BRCMF_VNDR_CMDS_DCMD)
BRCM_OUI = "0x001018"
DCMD = "0x1"
NLATTR_DATA = 2                      # BRCMF_NLATTR_DATA in the reply

WLC_SET_MONITOR = 108
WLC_GET_VAR = 262
NEX_CSI_SET = 500                    # nexmon_csi: set the CSI collector

# chanspec (d11ac format): band | bandwidth | control sideband << 8 | channel
BAND_2G, BAND_5G = 0x0000, 0xC000
BW_BITS = {20: 0x1000, 40: 0x1800, 80: 0x2000}
# first 20 MHz channel of each 40 and 80 MHz block in the 5 GHz band
BLOCKS = {40: (36, 44, 52, 60, 100, 108, 116, 124, 132, 140, 149, 157),
          80: (36, 52, 100, 116, 132, 149)}


class Fail(Exception):
    pass


# ---------------------------------------------------------------- encoding

def chanspec(spec):
    """'149/80' -> 0xe09b. Bandwidth defaults to 20 MHz; the BCM43455 has no 160 MHz."""
    m = re.fullmatch(r"(\d+)(?:/(\d+))?", spec.strip())
    if not m:
        raise ValueError(f"channel must look like 36, 36/20, 36/40 or 36/80: {spec!r}")
    ch, bw = int(m.group(1)), int(m.group(2) or 20)
    if bw not in BW_BITS:
        raise ValueError(f"bandwidth {bw} MHz: use 20, 40 or 80")
    if 1 <= ch <= 14:
        if bw != 20:
            raise ValueError("2.4 GHz channels: 20 MHz only")
        return BAND_2G | BW_BITS[20] | ch
    if not 32 <= ch <= 177:
        raise ValueError(f"unknown channel {ch}")
    if bw == 20:
        return BAND_5G | BW_BITS[20] | ch
    width = bw // 5                  # channel numbers spanned: 8 for 40 MHz, 16 for 80 MHz
    for first in BLOCKS[bw]:
        offset = ch - first
        if 0 <= offset < width and offset % 4 == 0:
            center = first + width // 2 - 2
            return BAND_5G | BW_BITS[bw] | (offset // 4) << 8 | center
    raise ValueError(f"channel {ch} is not the start of a {bw} MHz block")


def mac_bytes(mac):
    parts = mac.split(":")
    if len(parts) != 6:
        raise ValueError(f"MAC address must look like aa:bb:cc:dd:ee:ff: {mac!r}")
    return bytes(int(p, 16) for p in parts)


def csi_params(spec, macs=(), core=1, nss=1, first_byte=None, delay=None):
    """The 34-byte config that nexmon_csi takes with ioctl 500.

    u16 chanspec, u8 collect, u8 nss<<4 | core, u8 use byte filter,
    u8 first frame byte, u16 number of MAC filters, 4 x 6 bytes source MAC
    filters, u16 delay between extractions in us. Little endian.
    """
    if len(macs) > 4:
        raise ValueError("at most 4 MAC addresses")
    if not (0 < core <= 0xF and 0 < nss <= 0xF):
        raise ValueError("core and nss masks must be 1..0xf")
    if delay is None:
        # many CSI per frame need a pause between extractions
        delay = 50 if bin(core).count("1") * bin(nss).count("1") >= 12 else 0
    head = struct.pack("<HBBBBH", chanspec(spec), 1, nss << 4 | core,
                       first_byte is not None, first_byte or 0, len(macs))
    filters = b"".join(mac_bytes(m) for m in macs).ljust(24, b"\0")
    return head + filters + struct.pack("<H", delay)


def dcmd(cmd, data=b"", set_=False, ret_len=None):
    """brcmf_vndr_dcmd_hdr {u32 cmd, i32 len, u32 offset, u32 set, u32 magic}
    followed by the data, as the hex arguments iw takes. For a set, len is the
    length the driver passes to the firmware, so it must be the data length."""
    n = len(data) if ret_len is None else ret_len
    msg = struct.pack("<IiIII", cmd, n, 20, int(set_), 0) + data
    return ["0x%02x" % b for b in msg]


def parse_reply(text):
    """Data attribute of an 'iw ... vendor recv' reply."""
    raw = bytes(int(h, 16) for line in text.splitlines()
                if line.startswith("vendor response:")
                for h in line.split(":", 1)[1].split())
    i = 0
    while i + 4 <= len(raw):
        n, kind = struct.unpack_from("<HH", raw, i)
        if n < 4:
            break
        if kind == NLATTR_DATA:
            return raw[i + 4:i + n]
        i += (n + 3) & ~3
    raise Fail(f"no data in vendor reply: {text.strip()!r}")


def parse_link(link, info):
    """BSSID from 'iw dev wlan0 link', channel/width from 'iw dev wlan0 info'."""
    m = re.search(r"Connected to ([0-9a-f:]{17})", link)
    c = re.search(r"channel (\d+) \(\d+ MHz\), width: (\d+) MHz", info)
    if not m or not c:
        return None, None
    width = int(c.group(2))
    return f"{c.group(1)}/{width if width in BW_BITS else 20}", m.group(1)


def parse_reg_country(text):
    m = re.search(r"^country (\w\w):", text, re.M)
    return m.group(1) if m else "?"


# ---------------------------------------------------------------- system

def log(msg):
    print(f"[csi] {msg}", flush=True)


def kmsg(msg):
    try:
        with open("/dev/kmsg", "w") as f:
            f.write(f"pi-wifi-sensing: {msg}\n")
    except OSError:
        pass


def run(argv, check=True):
    r = subprocess.run(argv, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise Fail(f"{' '.join(argv[:6])}{' ...' if len(argv) > 6 else ''}: "
                   f"{(r.stderr or r.stdout).strip()}")
    return r.stdout


def iw():
    return shutil.which("iw") or "/usr/sbin/iw"


def vendor(cmd, data=b"", set_=False, ret_len=None):
    return parse_reply(run([iw(), "dev", IFACE, "vendor", "recv", BRCM_OUI, DCMD,
                            *dcmd(cmd, data, set_, ret_len)]))


def get_var(name, size):
    buf = name.encode() + b"\0"
    return vendor(WLC_GET_VAR, buf, ret_len=max(size, len(buf)))


def fw_version():
    return get_var("ver", 256).split(b"\0", 1)[0].decode(errors="replace").strip()


def current_chanspec():
    return struct.unpack_from("<H", get_var("chanspec", 4))[0]


def write_fw_path(value):
    # an empty write never reaches sysfs, and a newline is kept as part of the
    # path: only a leading NUL clears it
    with open(FW_PATH_PARAM, "wb") as f:
        f.write(value.encode() if value else b"\0")


def read_fw_path():
    with open(FW_PATH_PARAM, "rb") as f:
        return f.read().split(b"\0", 1)[0].decode().strip()


def board_name():
    try:
        with open("/proc/device-tree/compatible", "rb") as f:
            return f.read().split(b"\0", 1)[0].decode()   # e.g. raspberrypi,4-model-b
    except OSError:
        return ""


def nmcli(*args):
    if shutil.which("nmcli"):
        run(["nmcli", *args], check=False)


def loaded(module):
    with open("/proc/modules") as f:
        return any(line.split(" ", 1)[0] == module for line in f)


def reload_driver():
    for m in ("brcmfmac_cyw", "brcmfmac_wcc", "brcmfmac_bca", "brcmfmac"):
        if loaded(m):
            run(["modprobe", "-r", m])
    run(["modprobe", "brcmfmac"])
    for _ in range(40):
        if os.path.exists(f"/sys/class/net/{IFACE}"):
            break
        time.sleep(0.5)
    else:
        raise Fail(f"{IFACE} did not come back after reloading brcmfmac")
    time.sleep(2)


def need_root():
    if os.geteuid() != 0:
        raise Fail("run with sudo")


# ---------------------------------------------------------------- commands

def stage_firmware(fw):
    with open(fw, "rb") as f:
        data = f.read()
    if CSI_FW_VERSION.encode() not in data:
        raise Fail(f"{fw} is not a {CSI_FW_VERSION} firmware")
    d = os.path.join(STAGE, "brcm")
    os.makedirs(d, exist_ok=True)
    # brcmfmac asks for the board-specific name first, and the stock one exists
    names = [f"{FW_NAME}.bin"]
    if board_name():
        names.insert(0, f"{FW_NAME}.{board_name()}.bin")
    for n in names:
        shutil.copyfile(fw, os.path.join(d, n))


def cmd_on(a):
    need_root()
    if not os.path.exists(a.fw):
        raise Fail(f"{a.fw} not found: build it with ./build.sh firmware and copy out/ to the Pi")
    spec, mac = a.channel, a.mac
    if not spec or not mac:
        cur_spec, cur_mac = parse_link(run([iw(), "dev", IFACE, "link"], check=False),
                                       run([iw(), "dev", IFACE, "info"], check=False))
        if not cur_spec:
            raise Fail(f"{IFACE} is not connected: give the channel and BSSID (-c 36/80 -m <BSSID>)")
        spec, mac = spec or cur_spec, mac or cur_mac
    params = csi_params(spec, [mac] if mac else [], a.core, a.nss)
    want = chanspec(spec)
    country = parse_reg_country(run([iw(), "reg", "get"], check=False))
    log(f"channel {spec} (0x{want:04x}), source {mac}, country {country}")
    kmsg(f"csi on {spec}")

    stage_firmware(a.fw)
    write_fw_path(STAGE)
    nmcli("dev", "disconnect", IFACE)
    nmcli("dev", "set", IFACE, "managed", "no")
    try:
        reload_driver()
        # the firmware is requested once, while the driver probes
        write_fw_path("")
        nmcli("dev", "set", IFACE, "managed", "no")   # the device is new after the reload
        ver = fw_version()
        if CSI_FW_VERSION not in ver:
            raise Fail(f"CSI firmware did not load: {ver}")
        log(f"firmware: {ver}")
        run(["ip", "link", "set", IFACE, "up"])       # the CSI config needs the radio up
        vendor(NEX_CSI_SET, params, set_=True)
        vendor(WLC_SET_MONITOR, struct.pack("<i", 1), set_=True)
        time.sleep(0.5)
        got = current_chanspec()
        if got != want:
            raise Fail(f"the firmware is on chanspec 0x{got:04x}, not 0x{want:04x} ({spec}). "
                       f"The regulatory data for country {country} may not allow this channel: "
                       f"check that the Wi-Fi country is where you are "
                       f"(sudo raspi-config nonint do_wifi_country <CC>)")
    except BaseException:
        log("failed, restoring the stock firmware")
        restore()
        raise
    log(f"CSI on: frames from {mac} on {spec} arrive on {IFACE} as UDP port 5500")
    log("dashboard: sudo csi_motion/csi_motion.py --iface wlan0")


def restore():
    write_fw_path("")
    reload_driver()
    nmcli("dev", "set", IFACE, "managed", "yes")
    shutil.rmtree(os.path.dirname(STAGE), ignore_errors=True)
    kmsg("csi off")


def cmd_off(a):
    need_root()
    restore()
    ver = fw_version()
    log(f"firmware: {ver}")
    if CSI_FW_VERSION in ver:
        raise Fail("the CSI firmware is still loaded")
    if shutil.which("nmcli"):
        for _ in range(15):
            out = run(["nmcli", "-t", "-f", "DEVICE,STATE", "dev"], check=False)
            if f"{IFACE}:connected" in out:
                log(f"{IFACE} connected again")
                return
            nmcli("dev", "connect", IFACE)
            time.sleep(2)
        log(f"{IFACE} is not connected yet: nmcli dev connect {IFACE}")


def cmd_status(a):
    need_root()
    ver = fw_version()
    print(f"firmware:            {ver}")
    print(f"csi firmware:        {'yes' if CSI_FW_VERSION in ver else 'no'}")
    print(f"chanspec:            0x{current_chanspec():04x}")
    print(f"country:             {parse_reg_country(run([iw(), 'reg', 'get'], check=False))}")
    print(f"firmware_class.path: {read_fw_path() or '(empty)'}")


def cmd_params(a):
    if not a.channel:
        raise Fail("-c is required")
    p = csi_params(a.channel, [a.mac] if a.mac else [], a.core, a.nss)
    print(p.hex())
    print(base64.b64encode(p).decode())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("on", cmd_on), ("off", cmd_off), ("status", cmd_status),
                     ("params", cmd_params)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name in ("on", "params"):
            p.add_argument("-c", "--channel", help="channel/bandwidth, e.g. 149/80 "
                           "(default: the current connection)")
            p.add_argument("-m", "--mac", help="only frames from this source, usually the "
                           "access point's BSSID (default: the current connection)")
            p.add_argument("--core", type=lambda s: int(s, 0), default=1, help="core mask (1)")
            p.add_argument("--nss", type=lambda s: int(s, 0), default=1,
                           help="spatial stream mask (1)")
        if name == "on":
            p.add_argument("--fw", default=FW_DEFAULT, help="CSI firmware (default: %(default)s)")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (Fail, ValueError) as e:
        print(f"csi: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
