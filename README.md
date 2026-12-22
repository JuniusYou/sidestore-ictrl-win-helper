# SideStore + iCTRL + Fish Pocket Windows Helper (iOS 26.4+ / iOS 27)

[中文文档 (README_zh.md)](./README_zh.md)

A minimal Windows USB helper and troubleshooting playbook for setting up **SideStore (Nightly) + WireGuard/EMProxy + iCTRL + Fish Pocket** on **iOS 26.4+ / iOS 27** — without needing a Mac, without LocalDevVPN (removed from the App Store), and without the PC and iPhone sharing the same Wi-Fi network.

## Tested Environment

- **PC**: Windows 10/11 desktop (wired Ethernet only, no Wi-Fi card)
- **Device**: iPhone on **iOS 27.2.1**
- **Verified Versions**:
  - Apple iTunes `12.13.12.3` (`AppleMobileDeviceSupport64.msi` extracted)
  - [nab138/iloader](https://github.com/nab138/iloader) `v2.4.5`
  - SideStore Nightly (`0.7` series with built-in EMProxy WireGuard Server)
  - [OpenMinis/iCTRL](https://github.com/OpenMinis/iCTRL) `v1.98.16` (`iCTRL.ipa` + `iCTRLUITests-Runner.ipa`)
  - `pymobiledevice3` `11.80.1` (Python 3.11)

> This repo does **not** redistribute third-party `.ipa` binaries or personal pairing files. Download official releases directly from the upstream repositories linked above.

## What `helper.py` Does

1. **Pre-flight check (`check`)**: verifies `Apple Mobile Device Service`, `usbmuxd` (`127.0.0.1:27015`), USB iPhone detection, and warns if `%USERPROFILE%\Downloads` is a symlink/NTFS junction (which causes Windows Installer `Error 1620`).
2. **In-memory pairing file split (`split-pairing`)**: fixes `The pairing file format is ambiguous` on iOS 27 + SideStore Nightly by separating the 4 RemoteRP keys (`public_key`, `private_key`, `identifier`, `alt_irk`) from the 10 Lockdown keys over USB via `pymobiledevice3` — **private keys are never written to your PC disk**.
3. **USB push (`push`)**: copies `SideStore.conf`, `iCTRL.ipa`, and `iCTRLUITests-Runner.ipa` straight into `On My iPhone > SideStore` over USB.

## Quick Start (Windows)

```powershell
pip install pymobiledevice3

# 1. Check Windows USB service, Downloads junction, and iPhone connection
python helper.py check

# 2. After installing SideStore (Nightly) and placing pairing files with iLoader:
#    Fix "The pairing file format is ambiguous" in memory over USB
python helper.py split-pairing

# 3. Push SideStore.conf and downloaded iCTRL IPAs to SideStore over USB
python helper.py push .\SideStore.conf .\iCTRL.ipa .\iCTRLUITests-Runner.ipa
```

Or double-click `run.bat` to use the interactive menu.

## WireGuard + EMProxy Setup (LocalDevVPN Replacement)

`LocalDevVPN` has been removed from the App Store. Modern SideStore Nightly includes a built-in **EMProxy (WireGuard) Server** listening on `127.0.0.1:51820`.

1. Install the official **WireGuard** app from the App Store and import [`SideStore.conf`](./SideStore.conf) (do **not** write a self-looping config with `ListenPort = 51820` or `Address = 10.7.0.1/32`).
2. In **SideStore**:
   - `Settings -> Advanced -> User Customizations -> EMPROXY & WIREGUARD` -> enable **EMProxy (WireGuard) Server** -> tap **Restart Now**.
   - `Settings -> Connection Config` -> enable **Use Local VPN**, set `Device IP = 10.7.0.1`, `RemotePair Port = 49152` -> tap **Confirm**.
3. Turn on the `SideStore` tunnel in **WireGuard** (disable other VPN/proxy apps first; iOS allows only one active system VPN).
4. Verify in SideStore `Connection Config`: `Tunnel IP = 10.7.0.10`, `Device IP = 10.7.0.1`, `Active = Yes`.

## Install iCTRL & Verify

1. In SideStore `My Apps`, tap `+` to install `iCTRLUITests-Runner.ipa` first, then `iCTRL.ipa` (free Apple IDs allow 3 active apps: SideStore + iCTRL + Runner).
   - Do **not** install Runner directly via iLoader (`Invalid bundle` error).
   - Tapping the Runner icon directly crashes immediately — this is expected; it is launched by `iCTRL`.
2. Open **iCTRL** -> Mount DDI:
   - Select `RP-only.plist` (or clean `PairingFile_RemoteRP.plist`, ~501 bytes) — **not** `PairingFile_Lockdown.plist` (~10 KB).
   - Download and mount the Developer Disk Image (persists across reboots on iOS 26.4+ until the next iOS update).
3. Return to iCTRL and tap **Start Service**, then long-press the pairing notification -> **Allow**.
4. Verify `http://127.0.0.1:8200/whoami` returns JSON, then check **Fish Pocket** shows the phone control status as running.

## Verified Screenshots (iOS 27.2.1)

| SideStore Connection Config | Installed iCTRL + Runner | Fish Pocket: iCTRL Running |
| :---: | :---: | :---: |
| <img src="./assets/sidestore-connection-config.jpg" width="240" alt="SideStore Connection Config" /> | <img src="./assets/ictrl-icons.jpg" width="240" alt="iCTRL and Runner icons" /> | <img src="./assets/fishpocket-ictrl-running.jpg" width="240" alt="Fish Pocket iCTRL running" /> |
| `Use Local VPN` ON, `Device IP = 10.7.0.1`, `RemotePair Port = 49152`, `Active = Yes`, WireGuard `Bind Port = 51820` | Both apps installed via SideStore (do not tap the Runner icon directly) | Fish Pocket Phone Control connected (`iCTRL` service running) |

## Quick Troubleshooting

| Symptom | Root Cause | Fix |
| :--- | :--- | :--- |
| `msiexec` fails with **Error 1620** on `AppleMobileDeviceSupport64.msi` | `Downloads` is an NTFS junction/symlink | Copy `.msi` to `%LOCALAPPDATA%\Temp` and run from there; use NSIS `.exe` for iLoader |
| `iTunes64Setup.exe` finished but iLoader sees no iPhone | `Apple Mobile Device Service` not installed, or charge-only USB cable | Extract `AppleMobileDeviceSupport64.msi` from `iTunes64Setup.exe` with 7-Zip, install it, verify service is `RUNNING`, use a data cable |
| iLoader step 3 (`Place Pairing File`) fails with `device socket io failed` | Phone auto-locked while downloading SideStore (~29 MB) | Do not reinstall SideStore; unlock iPhone and click `Manage Pairing File (Ctrl+P) -> Place` |
| SideStore rejects pairing file (`The pairing file format is ambiguous`) | iLoader wrote both Lockdown and RemoteRP keys into the same `.plist` | Run `python helper.py split-pairing` and import `RP-only.plist` |
| SideStore login fails with **HTTP 401 / 503** | Built-in `On-Device Anisette` outdated or mismatched client headers | Disable `On-Device Anisette`, pick a healthy Anisette server, disable auto-rotation, configure `Anisette Client Configuration` (not `SideSign Client Configuration`), `Reset adi.pb` (keep headers), force-restart SideStore |
| WireGuard is active (`Sent 1.30 KiB`, `Received 0 B`) and SideStore shows `Active = No` | EMProxy Server disabled, `RemotePair Port` set to `51820`, or wrong WireGuard config | Enable `EMProxy (WireGuard) Server` + Restart Now, set `RemotePair Port = 49152`, use [`SideStore.conf`](./SideStore.conf) |
| iCTRL stops working after 7 days | Free Apple ID 7-day signing expiry | Enable WireGuard tunnel, unlock iPhone, manually refresh apps inside SideStore `My Apps` |

## Security Notes

- **Never share or commit `.plist` pairing files** — they contain device certificates, private keys, and UDID.
- Keep **Remote Access** and **Nearby Discovery** turned **off** inside iCTRL when using Fish Pocket locally (`127.0.0.1:8200`).
- LocalDevVPN / WireGuard tunnel is only required for DDI mounting and SideStore installs/refreshes; once iCTRL is running, you can switch back to your regular VPN.

## License

MIT
