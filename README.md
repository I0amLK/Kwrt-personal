# Redmi AX5（512MB / 112M 单大分区）纯净非 NSS `ath11k` 固件云编译工程

针对 **Redmi AX5（`RA67` / `redmi,ax5` / 512MB RAM / 112MiB `mtd12` SMEM 单大分区 + 不死 U-Boot）** 定制的 GitHub Actions 云编译工程。

## 解决的核心问题

- 基于与 Kwrt 同源的 [`LiBwrt/openwrt-6.x`](https://github.com/LiBwrt/openwrt-6.x)（`25.12-nss` 分支）：
  - **100% 沿用同一份 `ipq6000-ax5.dts` → `ipq6000-xiaomi.dtsi`（`qcom,smem-part` 动态读取当前 U-Boot 112M 分区表 + `ipq6018-512m.dtsi` 512MB 内存配置）**，与现有分区表完全对齐；
  - 保留有线网口底层驱动 `qca-nss-dp` / `qca-nss-drv`（`lan1..3`、`wan` 正常工作）；
  - **编译期彻底关闭 `CONFIG_ATH11K_NSS_SUPPORT` 与 `CONFIG_PACKAGE_MAC80211_NSS_SUPPORT`**：跳过 `package/kernel/mac80211/patches/nss/` 全部魔改补丁，直接编译 **纯净上游 Linux `6.18.67` `ath11k`**，根除 `tx completion mismatch` 刷屏与 `data pkts pending → 8192` 约 20 小时定时死锁；
  - 编译前由 `scripts/verify_dp_rx_barrier.py` 严格断言无 `nss_offload` 残留，并核验/补全 `dp_rx.c` 中的 `dma_rmb()` 内存屏障（OpenWrt `#24416`）；
  - 彻底剔除零收益/易泄漏的 `qca-nss-ecm`、`qca-nss-pbuf`、`kmod-qca-nss-drv-wifi-meshmgr` 与大体积 `quickstart`（`firewall4` 硬依赖的 `kmod-nft-fullcone` 运行期通过 `fullcone='0'` 保持关闭）；
  - 预装校园网与双线必备包：`wpad-openssl`（支持 802.1X PEAP/EAP-MSCHAPv2）、`mwan3`、`luci-app-mwan3`、`dnsmasq-full`、`odhcpd-ipv6only`、`kmod-tcp-bbr`、轻量 `uhttpd` 中文 LuCI；
  - 默认有线管理口 LAN IP 为 `10.0.0.1`（测试构建默认不拉起弱口令 Wi-Fi，通过有线网口登录管理；`99-redmi-ax5-defaults` 首启脚本仅做幂等定时日志与保存列表注册，绝不覆盖用户现有配置）。

---

## 一、 如何使用 GitHub Actions 云编译

1. 在 GitHub 上新建一个**私有或公开仓库**（例如 `redmi-ax5-clean-firmware`）。
2. 将本目录推送到该仓库：
   ```bash
   cd /Users/lk/Desktop/network/redmi-ax5-clean-firmware
   git init -b main
   git add .
   git commit -m "Initial Redmi AX5 clean non-NSS ath11k build workflow"
   git remote add origin https://github.com/<你的用户名>/redmi-ax5-clean-firmware.git
   git push -u origin main
   ```
3. 默认 `push` 触发的 CI 仅生成 **GitHub Actions 测试产物（Artifacts：`redmi-ax5-test-run-*`）**，不会自动发布 Release；只有实机验证通过后，才在 **Actions → Build Redmi AX5 Clean Non-NSS Firmware → Run workflow** 中手动勾选 `publish_release=true` 正式发布。
4. 等待编译完成（首次约 60～90 分钟），下载：
   - `sysupgrade/*-qualcommax-ipq60xx-redmi_ax5-squashfs-sysupgrade.bin`
   - `sysupgrade/sha256sums.txt`

---

## 二、 刷机前必做（极重要！）

1. **插好网线连接电脑与路由器 LAN 口**（防止任何意外，且可直通不死 U-Boot 救砖）。
2. **确认本地已有完整备份**（之前已拉回电脑：`/Users/lk/Desktop/network/backups/20261211/`）。
3. **【生死关键步骤】由于 OpenWrt 启动流程（`/etc/init.d/boot`）会先于 `uci-defaults` 加载内核模块，绝对不能指望首启脚本兜底！如果刷机时打算“保留配置”，刷前必须先把路由器里的 `/etc/modules.d/ath11k` 里的 `nss_offload=0` 删掉！**
   - 原因：纯净上游 `ath11k.ko` **不再有 `nss_offload` 模块参数**；如果旧的 `ath11k nss_offload=0 frame_mode=2` 通过 `sysupgrade.conf` 带进新固件，开机 `kmodloader` 会因未知参数拒绝加载 `ath11k.ko` 导致无线起不来！
   - 刷前在路由器执行：
     ```sh
     echo "ath11k" > /etc/modules.d/ath11k
     ```
   - **更推荐的做法（最干净无残留）**：直接**不保留配置**刷入 `sysupgrade.bin`（`sysupgrade -n`），插网线进 `10.0.0.1`，再只恢复我们提前备份好的 `/etc/config/{network,wireless,dhcp,firewall,mwan3}`（绝不把旧 Kwrt 杂项带过去）。

---

## 三、 刷入后验收命令

刷完重启后，SSH 登录 `10.0.0.1` 检查：

```sh
# 1. 确认已切换为纯净上游非 NSS ath11k（nss_offload 文件应不存在！）
ls /sys/module/ath11k/parameters/
modinfo ath11k | grep -E "filename|depends|parm"

# 2. 确认无 ecm、无 tx completion mismatch 刷屏
lsmod | grep -E "^ecm |^ath11k"
dmesg | grep -ic "tx completion mismatch"   # 期望为 0！

# 3. 确认双 WAN、Wi-Fi、内存和 IPv6 正常
mwan3 status | head -n 10
iw dev phy0-ap0 info
iw dev phy0-sta0 link
grep -E "MemTotal|MemFree|MemAvailable|SUnreclaim" /proc/meminfo
ping -c 3 223.5.5.5 && ping6 -c 3 2400:3200::1
```
