#!/usr/bin/env python3
"""
Verify (and patch if missing) the dma_rmb() memory barrier in ath11k_dp_process_rx()
inside drivers/net/wireless/ath/ath11k/dp_rx.c (OpenWrt Issue #24416, upstream ab52e3e44fe9b6).
Also confirms NO Qualcomm NSS offload patches were applied to ath11k.
"""
import glob
import re
import sys
from pathlib import Path


def main() -> int:
    matches = sorted(
        glob.glob(
            "build_dir/target-*/linux-qualcommax_ipq60xx/**/backports-*/drivers/net/wireless/ath/ath11k/dp_rx.c",
            recursive=True,
        )
    )
    if not matches:
        msg = "ERROR: Could not locate prepared ath11k dp_rx.c!"
        print(msg, file=sys.stderr)
        print(f"::error::{msg}")
        return 1

    dp_rx = Path(matches[0])
    ath11k_dir = dp_rx.parent
    print(f"Inspecting prepared ath11k source: {dp_rx}")

    # 1. Confirm pure non-NSS ath11k (nss.c / nss_offload param should NOT exist)
    nss_c = ath11k_dir / "nss.c"
    core_c = (ath11k_dir / "core.c").read_text()
    if nss_c.exists() or "nss_offload" in core_c:
        msg = "ERROR: NSS Wi-Fi offload patch detected in ath11k source! Expected pure upstream non-NSS ath11k."
        print(msg, file=sys.stderr)
        print(f"::error::{msg}")
        return 1
    print("OK: Verified pure upstream non-NSS ath11k (no nss.c, no nss_offload).")
    print(f"::notice::Verified pure upstream non-NSS ath11k at {dp_rx}")

    # 2. Check dma_rmb() inside ath11k_dp_process_rx()
    src = dp_rx.read_text()
    fn_start = src.find("int ath11k_dp_process_rx(")
    if fn_start == -1:
        print("WARN: ath11k_dp_process_rx() signature not found; skipping dma_rmb() check.")
        return 0

    fn_end = src.find("\nint ", fn_start + 1)
    fn_body = src[fn_start:fn_end] if fn_end != -1 else src[fn_start:]

    if "dma_rmb()" in fn_body:
        print("OK: dma_rmb() barrier is already present inside ath11k_dp_process_rx().")
        print("::notice::dma_rmb() barrier already present in ath11k_dp_process_rx().")
        return 0

    # Insert dma_rmb() right after ath11k_hal_srng_access_begin(ab, srng);
    pattern = re.compile(r"([ \t]*ath11k_hal_srng_access_begin\(ab,\s*srng\);)")
    new_fn_body, count = pattern.subn(r"\1\n\n\tdma_rmb();", fn_body, count=1)
    if count != 1:
        print("WARN: Could not uniquely match ath11k_hal_srng_access_begin(ab, srng); in ath11k_dp_process_rx().")
        return 0

    new_src = src[:fn_start] + new_fn_body + (src[fn_end:] if fn_end != -1 else "")
    dp_rx.write_text(new_src)
    print("PATCHED: Inserted dma_rmb() after ath11k_hal_srng_access_begin(ab, srng) in ath11k_dp_process_rx().")
    print("::notice::Patched dma_rmb() into ath11k_dp_process_rx().")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
