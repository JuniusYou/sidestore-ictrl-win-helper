#!/usr/bin/env python3
"""Windows USB helper for SideStore (iOS 26.4+/27) + iCTRL + Fish Pocket.

Handles three real Windows pain points without writing iPhone private keys to disk:
1. Pre-flight check: Apple Mobile Device Service, usbmuxd port 27015, Downloads junction
   (MSI error 1620), and USB device visibility.
2. In-memory pairing-file split: fixes SideStore's "The pairing file format is ambiguous"
   by separating RemoteRP (4 keys) and Lockdown (10 keys) and writing clean XML plists
   back to SideStore's Documents folder over USB.
3. USB file push: pushes iCTRL.ipa, iCTRLUITests-Runner.ipa, or SideStore.conf into
   SideStore's Documents folder without needing a shared Wi-Fi network.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import inspect
import os
import plistlib
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

REMOTE_RP_KEYS = ("public_key", "private_key", "identifier", "alt_irk")
LOCKDOWN_KEYS = (
    "DeviceCertificate",
    "HostPrivateKey",
    "HostCertificate",
    "RootPrivateKey",
    "RootCertificate",
    "SystemBUID",
    "HostID",
    "EscrowBag",
    "WiFiMACAddress",
    "UDID",
)
DEFAULT_PAIRING_CANDIDATES = (
    "PairingFile_RemoteRP.plist",
    "PairingFile_Lockdown.plist",
    "ALTPairingFile.mobiledevicepairing",
)


async def _maybe_await(value: Any) -> Any:
    return await value if inspect.isawaitable(value) else value


def _is_windows_reparse_point(path: Path) -> bool:
    """Detect symlinks and NTFS junctions (which trigger Windows Installer error 1620)."""
    if path.is_symlink():
        return True
    if os.name != "nt":
        return False
    try:
        attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
        return attrs != -1 and bool(attrs & 0x0400)  # FILE_ATTRIBUTE_REPARSE_POINT
    except Exception:
        return False


def split_pairing_bytes(raw: bytes) -> tuple[bytes, bytes | None]:
    """Split a mixed pairing plist in memory into (remote_rp_xml, lockdown_xml_or_none).

    Raises ValueError if the input is not a dict plist or lacks any of the 4 RemoteRP keys.
    """
    data = plistlib.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Pairing file root is not a plist dictionary.")

    missing_rp = [k for k in REMOTE_RP_KEYS if k not in data]
    if missing_rp:
        raise ValueError(f"Missing RemoteRP key(s): {', '.join(missing_rp)}")

    rp_dict = {k: data[k] for k in REMOTE_RP_KEYS}
    rp_xml = plistlib.dumps(rp_dict, fmt=plistlib.FMT_XML)

    lockdown_dict = {k: v for k, v in data.items() if k not in REMOTE_RP_KEYS}
    lockdown_xml = (
        plistlib.dumps(lockdown_dict, fmt=plistlib.FMT_XML)
        if any(k in lockdown_dict for k in LOCKDOWN_KEYS)
        else None
    )
    return rp_xml, lockdown_xml


def _import_pmd3():
    try:
        from pymobiledevice3 import lockdown, usbmux
        from pymobiledevice3.services.house_arrest import HouseArrestService
        from pymobiledevice3.services.installation_proxy import InstallationProxyService
    except ImportError:
        sys.exit(
            "Error: pymobiledevice3 is not installed.\n"
            "Install it first: pip install pymobiledevice3"
        )
    return usbmux, lockdown, HouseArrestService, InstallationProxyService


async def _open_sidestore_documents(udid: str | None, bundle_id: str | None):
    """Connect to the USB iPhone and return (lockdown_client, house_arrest, docs_dir, bundle_id)."""
    _, lockdown_mod, HouseArrestService, InstallationProxyService = _import_pmd3()

    ld = await _maybe_await(lockdown_mod.create_using_usbmux(serial=udid))
    try:
        target_bundle = bundle_id
        if not target_bundle:
            ip = InstallationProxyService(ld)
            if hasattr(ip, "connect"):
                await _maybe_await(ip.connect())
            try:
                apps = await _maybe_await(ip.get_apps(application_type="User"))
            finally:
                await _maybe_await(ip.close())

            matches = [b for b in apps if "sidestore" in b.lower()]
            if not matches:
                raise RuntimeError(
                    "SideStore not found on device. Install SideStore (Nightly) via iLoader first."
                )
            matches.sort(key=lambda b: (not b.startswith("com.SideStore.SideStore"), len(b)))
            target_bundle = matches[0]

        if hasattr(HouseArrestService, "create"):
            ha = await _maybe_await(
                HouseArrestService.create(ld, target_bundle, documents_only=True)
            )
        else:
            # Compatibility fallback for older sync pymobiledevice3 releases
            ha = HouseArrestService(ld, bundle_id=target_bundle, documents_only=True)

        root_entries = await _maybe_await(ha.listdir("/"))
        docs_dir = "/Documents" if "Documents" in root_entries else "/"
        return ld, ha, docs_dir, target_bundle
    except Exception:
        await _maybe_await(ld.close())
        raise


def _check_service_running(service_name: str) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Non-Windows OS (skipped Windows service check)"
    proc = subprocess.run(
        ["sc", "query", service_name],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = proc.stdout + proc.stderr
    if "RUNNING" in out.upper():
        return True, "RUNNING"
    if "1060" in out or "DOES NOT EXIST" in out.upper():
        return False, "NOT INSTALLED (extract and install AppleMobileDeviceSupport64.msi)"
    return False, "NOT RUNNING"


def _check_tcp(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


async def cmd_check(_args: argparse.Namespace) -> int:
    ok = True
    print("=== Windows Environment Pre-flight Check ===")

    svc_ok, svc_msg = _check_service_running("Apple Mobile Device Service")
    print(f"[{'OK' if svc_ok else 'FAIL'}] Apple Mobile Device Service: {svc_msg}")
    ok = ok and svc_ok

    port_ok = _check_tcp("127.0.0.1", 27015)
    print(f"[{'OK' if port_ok else 'FAIL'}] usbmuxd listener (127.0.0.1:27015): {'LISTENING' if port_ok else 'UNREACHABLE'}")
    ok = ok and port_ok

    downloads = Path.home() / "Downloads"
    if downloads.exists():
        is_junc = _is_windows_reparse_point(downloads)
        if is_junc:
            print(
                f"[WARN] {downloads} is a symlink/NTFS Junction -> msiexec may fail with Error 1620.\n"
                "       Copy AppleMobileDeviceSupport64.msi to %LOCALAPPDATA%\\Temp before installing."
            )
        else:
            print(f"[OK] Downloads folder is a normal directory: {downloads}")

    try:
        from pymobiledevice3 import usbmux
    except ImportError:
        print("[WARN] pymobiledevice3 not installed (run: pip install pymobiledevice3)")
        return 0 if ok else 1

    try:
        devices = await _maybe_await(usbmux.list_devices())
    except Exception as exc:
        print(f"[FAIL] Could not query usbmuxd devices: {exc}")
        return 1

    usb_devices = [d for d in devices if getattr(d, "connection_type", "USB") == "USB"]
    if not usb_devices:
        print(
            "[FAIL] No iPhone detected over USB.\n"
            "       Check: data-capable USB cable (not charge-only), phone unlocked, tapped 'Trust'."
        )
        return 1

    print(f"[OK] Detected {len(usb_devices)} USB iOS device(s):")
    for dev in usb_devices:
        print(f"     - Serial/UDID: {getattr(dev, 'serial', 'unknown')}")
    return 0 if ok else 1


async def cmd_split_pairing(args: argparse.Namespace) -> int:
    # Offline file mode
    if args.input:
        src = Path(args.input)
        if not src.is_file():
            sys.exit(f"Error: input file not found: {src}")
        rp_xml, lockdown_xml = split_pairing_bytes(src.read_bytes())
        out_dir = Path(args.out_dir or src.parent)
        out_dir.mkdir(parents=True, exist_ok=True)
        rp_path = out_dir / "RP-only.plist"
        rp_path.write_bytes(rp_xml)
        print(f"[OK] Wrote RemoteRP-only plist ({len(rp_xml)} bytes): {rp_path}")
        if lockdown_xml is not None:
            ld_path = out_dir / "PairingFile_Lockdown.clean.plist"
            ld_path.write_bytes(lockdown_xml)
            print(f"[OK] Wrote Lockdown-only plist ({len(lockdown_xml)} bytes): {ld_path}")
        print("[SECURITY] Pairing files contain device private keys. Never commit or share them.")
        return 0

    # Default USB in-memory mode: zero private key written to PC disk
    ld, ha, docs_dir, bundle_id = await _open_sidestore_documents(args.udid, args.bundle_id)
    try:
        entries = set(await _maybe_await(ha.listdir(docs_dir)))
        candidates = [args.remote_name] if args.remote_name else list(DEFAULT_PAIRING_CANDIDATES)
        source_name = next((name for name in candidates if name in entries), None)
        if not source_name:
            raise FileNotFoundError(
                f"No pairing file found in {bundle_id}:{docs_dir}. "
                f"Found: {sorted(entries)}. Run iLoader -> Manage Pairing File -> Place first."
            )

        remote_src = f"{docs_dir.rstrip('/')}/{source_name}"
        raw = await _maybe_await(ha.get_file_contents(remote_src))
        rp_xml, lockdown_xml = split_pairing_bytes(raw)

        rp_target_name = "PairingFile_RemoteRP.plist" if args.in_place else "RP-only.plist"
        rp_dest = f"{docs_dir.rstrip('/')}/{rp_target_name}"
        await _maybe_await(ha.set_file_contents(rp_dest, rp_xml))
        print(f"[OK] Wrote {rp_dest} ({len(rp_xml)} bytes) in memory via USB (no PC disk copy).")

        if lockdown_xml is not None:
            ld_target_name = (
                "PairingFile_Lockdown.plist" if args.in_place else "PairingFile_Lockdown.clean.plist"
            )
            ld_dest = f"{docs_dir.rstrip('/')}/{ld_target_name}"
            await _maybe_await(ha.set_file_contents(ld_dest, lockdown_xml))
            print(f"[OK] Wrote {ld_dest} ({len(lockdown_xml)} bytes) in memory via USB.")

        print(
            f"\nNext step on iPhone:\n"
            f"  1. In SideStore / iCTRL, import '{rp_target_name}' from On My iPhone -> SideStore.\n"
            f"  2. Do NOT select PairingFile_Lockdown.plist for iCTRL (wrong protocol)."
        )
        return 0
    finally:
        await _maybe_await(ha.close())
        await _maybe_await(ld.close())


async def cmd_push(args: argparse.Namespace) -> int:
    local_files = [Path(p) for p in args.files]
    missing = [str(p) for p in local_files if not p.is_file()]
    if missing:
        sys.exit(f"Error: file(s) not found: {', '.join(missing)}")

    ld, ha, docs_dir, bundle_id = await _open_sidestore_documents(args.udid, args.bundle_id)
    try:
        print(f"Connected to {bundle_id} ({docs_dir})")
        for path in local_files:
            dest = f"{docs_dir.rstrip('/')}/{path.name}"
            data = path.read_bytes()
            await _maybe_await(ha.set_file_contents(dest, data))
            print(f"[OK] Pushed {path.name} ({len(data) / (1024 * 1024):.2f} MB) -> {dest}")
        return 0
    finally:
        await _maybe_await(ha.close())
        await _maybe_await(ld.close())


def run_self_test() -> int:
    """Offline self-check for pairing-file splitting logic (no iPhone required)."""
    mixed = {
        "DeviceCertificate": b"cert-dev",
        "HostPrivateKey": b"key-host",
        "HostCertificate": b"cert-host",
        "RootPrivateKey": b"key-root",
        "RootCertificate": b"cert-root",
        "SystemBUID": "0000-BUID",
        "HostID": "0000-HOST",
        "EscrowBag": b"bag",
        "WiFiMACAddress": "aa:bb:cc:dd:ee:ff",
        "UDID": "00008130-TEST",
        "public_key": b"rp-pub",
        "private_key": b"rp-priv",
        "identifier": "rp-id",
        "alt_irk": b"rp-irk",
    }
    raw_bin = plistlib.dumps(mixed, fmt=plistlib.FMT_BINARY)
    rp_xml, ld_xml = split_pairing_bytes(raw_bin)

    assert b"<?xml" in rp_xml, "RP output must be XML plist"
    rp_parsed = plistlib.loads(rp_xml)
    assert set(rp_parsed.keys()) == set(REMOTE_RP_KEYS), f"Unexpected RP keys: {rp_parsed.keys()}"
    assert rp_parsed["identifier"] == "rp-id"

    assert ld_xml is not None and b"<?xml" in ld_xml
    ld_parsed = plistlib.loads(ld_xml)
    assert set(ld_parsed.keys()) == set(LOCKDOWN_KEYS), f"Unexpected Lockdown keys: {ld_parsed.keys()}"
    assert ld_parsed["UDID"] == "00008130-TEST"

    # RP-only input should return lockdown=None
    rp_only_xml, ld_none = split_pairing_bytes(rp_xml)
    assert ld_none is None and plistlib.loads(rp_only_xml) == rp_parsed

    # Missing RemoteRP key must raise ValueError
    try:
        split_pairing_bytes(ld_xml)
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError when RemoteRP keys are missing")

    print("[PASS] Self-test passed: XML/binary parsing, 4-key RemoteRP split, 10-key Lockdown split, error guard.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Windows USB helper for SideStore (iOS 26.4+/27) + iCTRL + Fish Pocket."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run offline self-test on pairing-file splitting logic.",
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("check", help="Check Windows Apple USB service, usbmuxd, Downloads junction, and iPhone.")

    p_split = sub.add_parser(
        "split-pairing",
        help="Fix 'The pairing file format is ambiguous' by splitting RemoteRP and Lockdown keys.",
    )
    p_split.add_argument("--udid", help="Target iPhone UDID (optional when only one device is connected).")
    p_split.add_argument("--bundle-id", help="Override SideStore bundle ID (auto-detected by default).")
    p_split.add_argument("--remote-name", help="Specific pairing filename in SideStore/Documents to read.")
    p_split.add_argument(
        "--in-place",
        action="store_true",
        help="Overwrite PairingFile_RemoteRP.plist and PairingFile_Lockdown.plist directly on device.",
    )
    p_split.add_argument("--input", help="Offline mode: split a local mixed .plist file instead of USB.")
    p_split.add_argument("--out-dir", help="Offline mode: output directory (defaults to input's folder).")

    p_push = sub.add_parser(
        "push",
        help="Push .ipa or SideStore.conf files to SideStore/Documents over USB (no Wi-Fi required).",
    )
    p_push.add_argument("files", nargs="+", help="Local file path(s) to push.")
    p_push.add_argument("--udid", help="Target iPhone UDID.")
    p_push.add_argument("--bundle-id", help="Override SideStore bundle ID.")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    if args.command == "check":
        return asyncio.run(cmd_check(args))
    if args.command == "split-pairing":
        return asyncio.run(cmd_split_pairing(args))
    if args.command == "push":
        return asyncio.run(cmd_push(args))
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
