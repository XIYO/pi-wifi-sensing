#!/usr/bin/env python3
"""Turn CSI capture on and off on a Raspberry Pi 4 (BCM43455c0).

    sudo devices/rpi4/csi.py run        # on, the dashboard until Ctrl-C, then off
    sudo devices/rpi4/csi.py run --listen tailscale   # the dashboard on Tailscale too
    sudo devices/rpi4/csi.py on         # channel and BSSID of the current Wi-Fi connection
    sudo devices/rpi4/csi.py on -c 149/80 -m <BSSID>
    sudo devices/rpi4/csi.py status
    sudo devices/rpi4/csi.py off

on   copies the nexmon_csi firmware to /run, points firmware_class.path at it
     and reloads brcmfmac, takes wlan0 away from NetworkManager, sends the CSI
     config and monitor mode to the firmware, and reads the channel back.
     Anything that fails or interrupts it puts the stock firmware back.
off  reloads brcmfmac with the stock firmware and gives wlan0 back to
     NetworkManager. Does nothing when CSI is not on.
run  on, then csi_motion with the dashboard on 127.0.0.1:8550 until it ends
     (Ctrl-C, the ssh connection drops), then off in any case. --listen ADDR
     opens the dashboard on that address too; "tailscale" is this Pi's
     Tailscale IPv4 address. The dashboard has no password.

Commands reach the firmware through the brcmfmac vendor command of the stock
driver ("iw dev wlan0 vendor"), so nothing has to be built on the Pi. Nothing
is written outside /run and /sys: a reboot also restores everything.
Python 3 standard library, iw and NetworkManager only.
"""

import argparse
import contextlib
import fcntl
import ipaddress
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FW_DEFAULT = os.path.join(ROOT, "out", "brcmfmac43455-sdio.bin")
CSI_MOTION = os.path.join(ROOT, "csi_motion", "csi_motion.py")
FW_NAME = "brcmfmac43455-sdio"
CSI_FW_VERSION = "7.45.189"          # the firmware nexmon_csi patches
TESTED_BOARD = "raspberrypi,4-model-b"
STAGE = "/run/pi-wifi-sensing/fw"    # tmpfs: gone after a reboot
LOCK = "/run/pi-wifi-sensing.lock"
FW_PATH_PARAM = "/sys/module/firmware_class/parameters/path"
IFACE = "wlan0"
DASHBOARD_PORT = 8550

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

SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class Fail(Exception):
    pass


class Interrupted(Exception):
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
    """Country of the global regulatory domain in 'iw reg get' output, e.g. 'KR'.
    The same as csi_motion.parse_reg_country."""
    in_global = False
    for line in text.splitlines():
        s = line.strip()
        if s == "global":
            in_global = True
        elif s.startswith("phy#"):
            in_global = False
        elif in_global and s.startswith("country "):
            return s.split()[1].rstrip(":")
    return None


def parse_ssh_peers(text):
    """Peer addresses in 'ss -Htn state established ( sport = :22 )' output."""
    peers = []
    for line in text.splitlines():
        cols = line.split()
        if len(cols) < 4:
            continue
        addr = cols[-1].rsplit(":", 1)[0].strip("[]").split("%", 1)[0]
        if addr.startswith("::ffff:") and "." in addr:
            addr = addr[7:]
        peers.append(addr)
    return peers


def parse_route_dev(text):
    m = re.search(r"\bdev (\S+)", text)
    return m.group(1) if m else None


# ---------------------------------------------------------------- system

def log(msg):
    # the terminal may be gone when off runs after the ssh connection dropped
    try:
        print(f"[csi] {msg}", flush=True)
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


def current_version():
    """Firmware version, or None while wlan0 does not exist."""
    if not os.path.exists(f"/sys/class/net/{IFACE}"):
        return None
    try:
        return fw_version()
    except Fail:
        return None


def current_chanspec():
    return struct.unpack_from("<H", get_var("chanspec", 4))[0]


def country():
    return parse_reg_country(run([iw(), "reg", "get"], check=False)) or "?"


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
    run(["nmcli", *args], check=False)


def loaded(module):
    with open("/proc/modules") as f:
        return any(line.split(" ", 1)[0] == module for line in f)


def wait_for_iface(seconds=20):
    for _ in range(seconds * 2):
        if os.path.exists(f"/sys/class/net/{IFACE}"):
            time.sleep(2)                     # let the driver finish attaching
            return True
        time.sleep(0.5)
    return False


def modprobe(*args):
    # its own session: a Ctrl-C on the terminal must not reach it
    r = subprocess.run(["modprobe", *args], capture_output=True, text=True,
                       start_new_session=True)
    if r.returncode != 0:
        raise Fail(f"modprobe {' '.join(args)}: {(r.stderr or r.stdout).strip()}")


def reload_driver():
    """Unload and load brcmfmac. Removing its vendor module while the driver is
    still attaching to the chip crashes it (kernel oops, Wi-Fi gone until a
    reboot), so signals wait until this is done, and a probe that is still
    running is waited for first."""
    with deferred_signals():
        if loaded("brcmfmac") and not os.path.exists(f"/sys/class/net/{IFACE}"):
            wait_for_iface()
        for m in ("brcmfmac_cyw", "brcmfmac_wcc", "brcmfmac_bca", "brcmfmac"):
            if loaded(m):
                modprobe("-r", m)
        modprobe("brcmfmac")
        if not wait_for_iface():
            raise Fail(f"{IFACE} did not come back after reloading brcmfmac")


def need_root():
    if os.geteuid() != 0:
        raise Fail("run with sudo")


def _interrupt(signum, frame):
    raise Interrupted(signal.Signals(signum).name)


def catch_signals():
    """Ctrl-C, a dropped ssh connection or a kill become an exception, so the
    stock firmware is put back."""
    for s in SIGNALS:
        signal.signal(s, _interrupt)


def ignore_signals():
    """While restoring: a second Ctrl-C must not leave the Wi-Fi half done."""
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


@contextlib.contextmanager
def deferred_signals():
    """Signals that arrive inside wait until the end, then interrupt as usual."""
    old = {s: signal.getsignal(s) for s in SIGNALS}
    got = []
    for s in SIGNALS:
        if old[s] is not signal.SIG_IGN:
            signal.signal(s, lambda n, f: got.append(n))
    try:
        yield
    finally:
        for s in SIGNALS:
            signal.signal(s, old[s])
    if got and old[got[0]] is _interrupt:
        raise Interrupted(signal.Signals(got[0]).name)


@contextlib.contextmanager
def locked():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        for _ in range(120):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.5)
        else:
            raise Fail("another csi.py is still running")
        yield
    finally:
        os.close(fd)


def check_not_on_wlan():
    """CSI mode takes wlan0 off the network: refuse when this Pi is reached
    through it (the default route, or an ssh session)."""
    via = []
    if parse_route_dev(run(["ip", "-o", "route", "get", "1.1.1.1"], check=False)) == IFACE:
        via.append("the default route")
    out = run(["ss", "-Htn", "state", "established", "( sport = :22 )"], check=False)
    for peer in parse_ssh_peers(out):
        if parse_route_dev(run(["ip", "-o", "route", "get", peer], check=False)) == IFACE:
            via.append(f"the ssh session from {peer}")
    if via:
        raise Fail(f"{' and '.join(via)} use {IFACE}. CSI mode takes {IFACE} off the "
                   f"network and this Pi would be cut off: connect it by Ethernet "
                   f"(or use --force at the Pi's own keyboard)")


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


def configure(spec, mac, a):
    """CSI config and monitor mode, then check the channel the firmware is on."""
    want = chanspec(spec)
    run(["ip", "link", "set", IFACE, "up"])       # the CSI config needs the radio up
    vendor(NEX_CSI_SET, csi_params(spec, [mac] if mac else [], a.core, a.nss), set_=True)
    vendor(WLC_SET_MONITOR, struct.pack("<i", 1), set_=True)   # no CSI without it
    time.sleep(0.5)
    got = current_chanspec()
    if got != want:
        raise Fail(f"the firmware is on chanspec 0x{got:04x}, not 0x{want:04x} ({spec}). "
                   f"Country {country()} may not allow this channel: set the Wi-Fi "
                   f"country to where you are (sudo raspi-config nonint do_wifi_country KR)")


def restore():
    """Stock firmware and NetworkManager back, every step even if one fails."""
    errors = []
    for step in (lambda: write_fw_path(""), reload_driver):
        try:
            step()
        except Exception as e:
            errors.append(str(e))
    nmcli("dev", "set", IFACE, "managed", "yes")
    shutil.rmtree(os.path.dirname(STAGE), ignore_errors=True)
    reconnect()
    if errors:
        raise Fail("restoring: " + "; ".join(errors) + " (a reboot restores everything)")


def connected():
    return f"{IFACE}:connected\n" in run(["nmcli", "-t", "-f", "DEVICE,STATE", "dev"], check=False)


def reconnect():
    """'nmcli dev disconnect' in on also turned autoconnect off: connect again."""
    # right after a reload NetworkManager needs a few seconds before it can
    deadline = time.time() + 45
    while time.time() < deadline:
        if connected():
            log(f"{IFACE} connected")
            return
        nmcli("--wait", "15", "dev", "connect", IFACE)
        if not connected():
            time.sleep(2)
    log(f"{IFACE} is not connected: sudo nmcli dev connect {IFACE}")


def turn_on(a):
    if not os.path.exists(a.fw):
        raise Fail(f"{a.fw} not found: build it with ./run.sh build and copy it with "
                   f"./run.sh install")
    if not shutil.which("nmcli"):
        raise Fail("NetworkManager (nmcli) not found: Raspberry Pi OS Bookworm or later is needed")
    if board_name() != TESTED_BOARD:
        log(f"warning: tested on a Raspberry Pi 4 Model B only, this is {board_name() or '?'}")
    ver = current_version()
    if ver and CSI_FW_VERSION in ver:
        if not (a.channel and a.mac):
            log(f"already on (chanspec 0x{current_chanspec():04x}): give -c and -m to "
                f"change the channel or source, or turn it off first")
            return
        chanspec(a.channel)
        catch_signals()
        try:
            configure(a.channel, a.mac, a)
        except BaseException:
            ignore_signals()
            log("failed, restoring the stock firmware")
            restore()
            raise
        log(f"CSI on: frames from {a.mac} on {a.channel}")
        return

    if not a.force:
        check_not_on_wlan()
    spec, mac = a.channel, a.mac
    if not spec or not mac:
        cur_spec, cur_mac = parse_link(run([iw(), "dev", IFACE, "link"], check=False),
                                       run([iw(), "dev", IFACE, "info"], check=False))
        if not cur_spec:
            raise Fail(f"{IFACE} is not connected to the access point. Connect it "
                       f"(sudo nmcli dev wifi connect <SSID> --ask), or give the channel "
                       f"and BSSID: -c 36/80 -m <BSSID> (nmcli -f SSID,BSSID,CHAN dev wifi)")
        spec, mac = spec or cur_spec, mac or cur_mac
    chanspec(spec)                                 # reject a bad channel before anything changes
    log(f"channel {spec} (0x{chanspec(spec):04x}), source {mac}, country {country()}")

    catch_signals()
    try:
        stage_firmware(a.fw)
        write_fw_path(STAGE)
        nmcli("dev", "disconnect", IFACE)
        nmcli("dev", "set", IFACE, "managed", "no")
        reload_driver()
        # the firmware is requested once, while the driver probes
        write_fw_path("")
        nmcli("dev", "set", IFACE, "managed", "no")   # the device is new after the reload
        ver = fw_version()
        if CSI_FW_VERSION not in ver:
            raise Fail(f"CSI firmware did not load: {ver}")
        log(f"firmware: {ver}")
        configure(spec, mac, a)
    except BaseException as e:
        ignore_signals()
        log(f"{'interrupted' if isinstance(e, Interrupted) else 'failed'}, "
            f"restoring the stock firmware")
        restore()
        raise
    log(f"CSI on: frames from {mac} on {spec} arrive on {IFACE} as UDP port 5500")


def turn_off():
    ignore_signals()
    ver = current_version()
    if ver and CSI_FW_VERSION not in ver and not read_fw_path():
        log(f"already off: {ver}")
        nmcli("dev", "set", IFACE, "managed", "yes")
        shutil.rmtree(os.path.dirname(STAGE), ignore_errors=True)
        reconnect()
        return
    restore()
    ver = fw_version()
    log(f"firmware: {ver}")
    if CSI_FW_VERSION in ver:
        raise Fail("the CSI firmware is still loaded")


def parse_tailscale_ip(text):
    """The first IPv4 address in the output of `tailscale ip -4`, or None."""
    for word in text.split():
        try:
            return str(ipaddress.IPv4Address(word))
        except ValueError:
            pass
    return None


def dashboard_bind(listen):
    """csi_motion's --bind: 127.0.0.1 for the SSH tunnel, plus the --listen address."""
    if not listen:
        return "127.0.0.1"
    if listen == "tailscale":
        ts = shutil.which("tailscale")
        if not ts:
            raise Fail("--listen tailscale: tailscale is not installed on this Pi")
        addr = parse_tailscale_ip(run([ts, "ip", "-4"], check=False))
        if not addr:
            raise Fail("--listen tailscale: this Pi has no Tailscale address (sudo tailscale up)")
    else:
        try:
            addr = str(ipaddress.IPv4Address(listen))
        except ValueError:
            raise Fail(f"--listen takes an IPv4 address or 'tailscale', not {listen!r}") from None
    if addr in ("127.0.0.1", "0.0.0.0"):   # 0.0.0.0 already covers 127.0.0.1
        return addr
    return f"127.0.0.1,{addr}"


def free_dashboard_port():
    """Stop a csi_motion left over from a session whose connection died."""
    out = run(["ss", "-Hltnp", f"sport = :{DASHBOARD_PORT}"], check=False)
    for pid in set(re.findall(r"pid=(\d+)", out)):
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if "csi_motion.py" not in cmd:
            raise Fail(f"port {DASHBOARD_PORT} is in use by: {cmd}")
        os.kill(int(pid), signal.SIGTERM)
        log("stopped a csi_motion left from an earlier session")
        time.sleep(1)


def cmd_on(a):
    need_root()
    with locked():
        turn_on(a)
    log(f"dashboard: sudo {CSI_MOTION} --iface {IFACE}")


def cmd_off(a):
    need_root()
    with locked():
        turn_off()


def cmd_run(a):
    need_root()
    bind = dashboard_bind(a.listen)
    with locked():
        free_dashboard_port()
        turn_on(a)
    p = None
    try:
        catch_signals()
        p = subprocess.Popen([sys.executable, CSI_MOTION, "--iface", IFACE,
                              "--http", str(DASHBOARD_PORT), "--bind", bind])
        p.wait()
    except Interrupted:
        pass
    finally:
        ignore_signals()
        if p and p.poll() is None:            # a dropped connection may reach only us
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        with locked():
            turn_off()


def cmd_status(a):
    need_root()
    ver = current_version()
    print(f"firmware:            {ver or '(no ' + IFACE + ')'}")
    print(f"csi:                 {'on' if ver and CSI_FW_VERSION in ver else 'off'}")
    if ver:
        print(f"chanspec:            0x{current_chanspec():04x}")
    print(f"country:             {country()}")
    print(f"firmware_class.path: {read_fw_path() or '(empty)'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("on", cmd_on), ("run", cmd_run), ("off", cmd_off),
                     ("status", cmd_status)):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if name in ("on", "run"):
            p.add_argument("-c", "--channel", help="channel/bandwidth, e.g. 149/80 "
                           "(default: the current connection)")
            p.add_argument("-m", "--mac", help="only frames from this source, usually the "
                           "access point's BSSID (default: the current connection)")
            p.add_argument("--core", type=lambda s: int(s, 0), default=1, help="core mask (1)")
            p.add_argument("--nss", type=lambda s: int(s, 0), default=1,
                           help="spatial stream mask (1)")
            p.add_argument("--fw", default=FW_DEFAULT, help="CSI firmware (default: %(default)s)")
            p.add_argument("--force", action="store_true",
                           help="go on even if this Pi is reached through wlan0")
        if name == "run":
            p.add_argument("--listen", metavar="ADDR",
                           help="open the dashboard on this IPv4 address too, or "
                                "'tailscale' for this Pi's Tailscale address; the "
                                "dashboard has no password, so only on a private network")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except (Fail, ValueError) as e:
        log(f"error: {e}")
        return 1
    except (Interrupted, KeyboardInterrupt):
        log("interrupted")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
