#!/bin/bash
set -euo pipefail

# Run inside the checked-out LiBwrt/openwrt-6.x source directory.
# $1 = path to this project repo root (containing configs/, files/, scripts/)
PROJECT_DIR="${1:?Usage: $0 <project_dir>}"

echo "=== [1/5] Removing unused NSS ECM & Wi-Fi mesh manager from qualcommax DEFAULT_PACKAGES ==="
sed -i -E \
  -e 's/\bkmod-qca-nss-ecm\b//g' \
  -e 's/\bkmod-qca-nss-drv-wifi-meshmgr\b//g' \
  -e 's/\bqca-nss-pbuf\b//g' \
  target/linux/qualcommax/Makefile

echo "=== [2/5] Changing ATH11K_NSS_SUPPORT default from y to n in mac80211/ath.mk ==="
python3 - <<'PYEOF'
from pathlib import Path

p = Path("package/kernel/mac80211/ath.mk")
text = p.read_text()

old_block = """       config ATH11K_NSS_SUPPORT
               bool "Enable NSS WiFi offload"
               select ATH11K_MEM_PROFILE_512M
               select PACKAGE_kmod-qca-nss-ecm
               default y"""

new_block = """       config ATH11K_NSS_SUPPORT
               bool "Enable NSS WiFi offload"
               select ATH11K_MEM_PROFILE_512M
               select PACKAGE_kmod-qca-nss-ecm
               default n"""

if old_block in text:
    p.write_text(text.replace(old_block, new_block, 1))
    print("Patched ATH11K_NSS_SUPPORT default -> n in package/kernel/mac80211/ath.mk")
else:
    print("Note: exact ATH11K_NSS_SUPPORT block not matched; relying on explicit .config override")
PYEOF

echo "=== [3/5] Installing custom rootfs overlay files ==="
mkdir -p files
cp -a "${PROJECT_DIR}/files/." files/
chmod +x files/etc/uci-defaults/99-redmi-ax5-defaults
chmod +x files/usr/sbin/mem-watchdog-log.sh

echo "=== [4/5] Setting default LAN IP to 10.0.0.1 in base-files config_generate ==="
if [ -f package/base-files/files/bin/config_generate ]; then
    sed -i 's/192\.168\.1\.1/10.0.0.1/g' package/base-files/files/bin/config_generate
fi

echo "=== [5/5] Explicitly setting NF_CONNTRACK_DSCPREMARK_EXT=n in qualcommax/config-6.12 ==="
# Do NOT inject olddefconfig or relax FAIL_ON_UNCONFIGURED=1.
# qca-nss-ecm/Makefile previously enabled CONFIG_NF_CONNTRACK_DSCPREMARK_EXT=y;
# with ECM disabled, explicitly configure it as not set and verify strictly.
python3 - <<'PYEOF'
import re
import sys
from pathlib import Path

cfg = Path("target/linux/qualcommax/config-6.12")
if not cfg.is_file():
    msg = f"FATAL: {cfg} does not exist!"
    print(msg, file=sys.stderr)
    print(f"::error::{msg}")
    sys.exit(1)

lines = cfg.read_text().splitlines()
sym = "CONFIG_NF_CONNTRACK_DSCPREMARK_EXT"
expected = f"# {sym} is not set"
pat = re.compile(rf"^(?:#\s*)?{sym}(?:=|\s+is\s+not\s+set\s*$|\b)")

matches = [line.strip() for line in lines if pat.match(line.strip())]
if matches:
    non_expected = [m for m in matches if m != expected]
    if non_expected:
        msg = f"FATAL: Conflicting existing entries for {sym} in {cfg}: {non_expected}"
        print(msg, file=sys.stderr)
        print(f"::error::{msg}")
        sys.exit(1)
    if len(matches) != 1:
        msg = f"FATAL: Duplicate entries for {sym} in {cfg}: {matches}"
        print(msg, file=sys.stderr)
        print(f"::error::{msg}")
        sys.exit(1)
    print(f"OK: {expected} already present uniquely in {cfg}")
else:
    lines.append(expected)
    cfg.write_text("\n".join(lines) + "\n")
    print(f"ADDED: {expected} to {cfg}")

# Strict post-write verification
final_matches = [line.strip() for line in cfg.read_text().splitlines() if pat.match(line.strip())]
if final_matches != [expected]:
    msg = f"FATAL: Post-write verification failed for {sym} in {cfg}: got {final_matches!r}"
    print(msg, file=sys.stderr)
    print(f"::error::{msg}")
    sys.exit(1)
print(f"VERIFIED: {cfg} uniquely sets '{expected}'")
PYEOF

echo "=== diy.sh completed successfully ==="
