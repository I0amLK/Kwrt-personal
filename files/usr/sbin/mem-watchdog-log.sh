#!/bin/sh
# 30-minute rolling memory & ath11k health blackbox logger

LOG="/etc/mem-blackbox.log"
ts=$(date "+%Y-%m-%d %H:%M:%S")
up=$(cut -d" " -f1 /proc/uptime)
avail=""
sunrec=""
slab=""
while read -r k v _; do
    [ "$k" = "MemAvailable:" ] && avail="$v"
    [ "$k" = "SUnreclaim:" ] && sunrec="$v"
    [ "$k" = "Slab:" ] && slab="$v"
done < /proc/meminfo
k4p=$(cut -d" " -f1 /sys/kernel/slab/kmalloc-4k/partial 2>/dev/null || echo "-")
skbhp=$(cut -d" " -f1 /sys/kernel/slab/skbuff_head_cache/partial 2>/dev/null || echo "-")
desc0="-"
inv_rbm="-"
if [ -r /sys/kernel/debug/ath11k/ahb-c000000.wifi/soc_dp_stats ]; then
    while IFS=: read -r k v; do
        v=$(echo "$v" | tr -d " \t\r")
        case "$k" in
            "Desc addr zero") desc0="$v" ;;
            "Invalid RBM") inv_rbm="$v" ;;
        esac
    done < /sys/kernel/debug/ath11k/ahb-c000000.wifi/soc_dp_stats
fi
ct=$(cat /proc/sys/net/netfilter/nf_conntrack_count 2>/dev/null || echo "-")
p0ap=$(iw dev phy0-ap0 info 2>/dev/null | grep -q "channel " && echo "up" || echo "down")
wan_up=$(ubus call network.interface.wan status 2>/dev/null | grep -q "\"up\": true" && echo "up" || echo "down")
wwan_up=$(ubus call network.interface.wwan status 2>/dev/null | grep -q "\"up\": true" && echo "up" || echo "down")
echo "$ts up=${up}s avail=${avail}KB sunrec=${sunrec}KB slab=${slab}KB k4_part=$k4p skbh_part=$skbhp desc0=$desc0 inv_rbm=$inv_rbm ct=$ct hh_5g=$p0ap wan=$wan_up wwan=$wwan_up" >> "$LOG"
tail -n 200 "$LOG" > "${LOG}.tmp" && mv "${LOG}.tmp" "$LOG"
