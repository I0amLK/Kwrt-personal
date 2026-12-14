#!/bin/bash
set -euo pipefail

# Run inside the checked-out LiBwrt/openwrt-6.x source directory.
# $1 = path to this project repo root (containing configs/, files/, scripts/)
PROJECT_DIR="${1:?Usage: $0 <project_dir>}"

echo "=== [1/4] Removing unused NSS ECM & Wi-Fi mesh manager from qualcommax DEFAULT_PACKAGES ==="
sed -i -E \
  -e 's/\bkmod-qca-nss-ecm\b//g' \
  -e 's/\bkmod-qca-nss-drv-wifi-meshmgr\b//g' \
  -e 's/\bqca-nss-pbuf\b//g' \
  target/linux/qualcommax/Makefile

echo "=== [2/4] Changing ATH11K_NSS_SUPPORT default from y to n in mac80211/ath.mk ==="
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

echo "=== [3/4] Installing custom rootfs overlay files ==="
mkdir -p files
cp -a "${PROJECT_DIR}/files/." files/
chmod +x files/etc/uci-defaults/99-redmi-ax5-defaults
chmod +x files/usr/sbin/mem-watchdog-log.sh

echo "=== [4/4] Setting default LAN IP to 10.0.0.1 in base-files config_generate ==="
if [ -f package/base-files/files/bin/config_generate ]; then
    sed -i 's/192\.168\.1\.1/10.0.0.1/g' package/base-files/files/bin/config_generate
fi

echo "=== diy.sh completed successfully ==="
