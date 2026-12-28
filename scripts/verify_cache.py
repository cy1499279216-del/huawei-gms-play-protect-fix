#!/usr/bin/env python3
"""
Decode and optionally refresh Google Play Services' gmscompliance cache.pb.

Usage:
  python scripts/verify_cache.py                     # Read-only inspect current cache.pb
  python scripts/verify_cache.py --refresh           # Delete stale cache.pb, restart GMS/Play Store, and re-verify
  python scripts/verify_cache.py -s <SERIAL>         # Target a specific ADB device serial
"""

import argparse
import base64
import subprocess
import sys
import time
from datetime import datetime, timezone

CACHE_PATH = "/data/data/com.google.android.gms/files/gmscompliance/shared/cache.pb"


def run_adb(args, serial=None, check=True):
    cmd = ["adb"]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True, check=check)


def read_varint(data, pos):
    val = 0
    shift = 0
    n = len(data)
    while pos < n:
        b = data[pos]
        pos += 1
        val |= (b & 0x7F) << shift
        if not (b & 0x80):
            return val, pos
        shift += 7
    raise ValueError("Truncated varint")


def parse_protobuf(data):
    """Parse flat protobuf fields into a list of (field_number, wire_type, value)."""
    fields = []
    pos = 0
    n = len(data)
    while pos < n:
        key, pos = read_varint(data, pos)
        fn = key >> 3
        wt = key & 7
        if wt == 0:
            val, pos = read_varint(data, pos)
            fields.append((fn, wt, val))
        elif wt == 2:
            ln, pos = read_varint(data, pos)
            chunk = data[pos : pos + ln]
            pos += ln
            fields.append((fn, wt, chunk))
        elif wt == 1:
            fields.append((fn, wt, data[pos : pos + 8]))
            pos += 8
        elif wt == 5:
            fields.append((fn, wt, data[pos : pos + 4]))
            pos += 4
        else:
            break
    return fields


def decode_str(chunk):
    try:
        return chunk.decode("utf-8")
    except Exception:
        return chunk.hex()


def fmt_ts(ts):
    try:
        return datetime.fromtimestamp(ts, tz=timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    except Exception:
        return str(ts)


def refresh_cache(serial=None):
    print("[*] Deleting stale compliance cache and restarting Google Play Services / Play Store...")
    shell_script = (
        f"rm -f {CACHE_PATH}\n"
        "rm -rf /data/data/com.android.vending/cache/*\n"
        "am force-stop com.google.android.googlequicksearchbox\n"
        "am force-stop com.android.vending\n"
        "am force-stop com.google.android.gms\n"
        "sleep 2\n"
        "monkey -p com.android.vending -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1\n"
    )
    p = subprocess.run(
        (["adb", "-s", serial] if serial else ["adb"]) + ["shell", "su"],
        input=shell_script,
        text=True,
        capture_output=True,
    )
    if p.returncode != 0:
        print("[!] Failed to refresh cache via adb shell su:", p.stderr.strip(), file=sys.stderr)
        sys.exit(1)

    print("[*] Waiting for Google Play Services to fetch a fresh cache.pb...")
    for _ in range(12):
        time.sleep(1)
        chk = run_adb(["shell", "su", "-c", f"test -s {CACHE_PATH} && echo OK"], serial=serial, check=False)
        if "OK" in chk.stdout:
            return
    print("[!] cache.pb did not regenerate within 12 seconds.")
    print("    Make sure network/proxy can reach gmscompliance-pa.googleapis.com, then open Play Store or Google App.")
    sys.exit(1)


def fetch_cache(serial=None):
    res = run_adb(["shell", "su", "-c", f"base64 {CACHE_PATH}"], serial=serial, check=False)
    b64 = "".join(res.stdout.split())
    if res.returncode != 0 or not b64:
        print(f"[!] Could not read {CACHE_PATH}.")
        print("    Ensure ADB + root (su) is connected and Play Store/GMS has run at least once.")
        sys.exit(1)
    return base64.b64decode(b64)


def inspect_cache(data):
    outer = dict((fn, val) for fn, wt, val in parse_protobuf(data) if wt == 2)
    envelope = outer.get(1)
    if not envelope:
        print("[!] Unexpected cache.pb structure (missing outer field 1).")
        sys.exit(1)

    env_fields = parse_protobuf(envelope)
    payload_bytes = next((val for fn, wt, val in env_fields if fn == 1 and wt == 2), None)
    if not payload_bytes:
        print("[!] Unexpected cache.pb structure (missing payload field 1).")
        sys.exit(1)

    payload = parse_protobuf(payload_bytes)
    status = next((val for fn, wt, val in payload if fn == 1 and wt == 0), None)
    issued_raw = next((val for fn, wt, val in payload if fn == 2 and wt == 2), None)
    expiry_raw = next((val for fn, wt, val in payload if fn == 3 and wt == 2), None)
    device_raw = next((val for fn, wt, val in payload if fn == 5 and wt == 2), None)
    gms_raw = next((val for fn, wt, val in payload if fn == 6 and wt == 2), None)

    print("=== gmscompliance/shared/cache.pb ===")
    print(f"Size       : {len(data)} bytes")
    if status == 2:
        print("Verdict    : 2 -> CERTIFIED / DO_NOT_ENFORCE (已通过 Play 保护机制认证)")
    elif status == 1:
        print("Verdict    : 1 -> UNCERTIFIED / ENFORCE (未认证，将弹出拦截页)")
    else:
        print(f"Verdict    : {status} (unknown)")

    if issued_raw:
        ts = next((v for f, w, v in parse_protobuf(issued_raw) if f == 1 and w == 0), None)
        if ts:
            print(f"Issued At  : {fmt_ts(ts)}")
    if expiry_raw:
        ts = next((v for f, w, v in parse_protobuf(expiry_raw) if f == 1 and w == 0), None)
        if ts:
            print(f"Expires At : {fmt_ts(ts)}")

    if gms_raw:
        gf = dict((f, v) for f, _, v in parse_protobuf(gms_raw))
        pkg = decode_str(gf[1]) if 1 in gf else "?"
        ver = gf.get(2, "?")
        print(f"GMS        : {pkg} (versionCode={ver})")

    if device_raw:
        df = dict((f, v) for f, _, v in parse_protobuf(device_raw))
        print("--- Reported Device Info (field 5) ---")
        labels = [
            (1, "ro.build.fingerprint"),
            (2, "brand"),
            (3, "product / model"),
            (4, "device"),
            (5, "manufacturer"),
            (6, "model / product"),
            (8, "sdk_int"),
            (9, "ro.vendor.build.fingerprint"),
            (12, "verifiedbootstate"),
        ]
        for idx, name in labels:
            if idx in df:
                val = df[idx]
                shown = val if isinstance(val, int) else decode_str(val)
                print(f"  {name:28s}: {shown}")


def check_global_props(serial=None):
    res = run_adb(
        [
            "shell",
            "echo model=$(getprop ro.product.model); echo brand=$(getprop ro.product.brand); echo fp=$(getprop ro.build.fingerprint)",
        ],
        serial=serial,
        check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        print("--- Global System Props (should remain stock) ---")
        for line in res.stdout.strip().splitlines():
            print(" ", line)


def main():
    parser = argparse.ArgumentParser(description="Verify/refresh GMS gmscompliance cache.pb")
    parser.add_argument("-s", "--serial", help="ADB device serial (optional)")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Delete stale cache.pb, restart GMS/Play Store, and verify the newly fetched verdict",
    )
    args = parser.parse_args()

    if args.refresh:
        refresh_cache(args.serial)

    data = fetch_cache(args.serial)
    inspect_cache(data)
    check_global_props(args.serial)


if __name__ == "__main__":
    main()
