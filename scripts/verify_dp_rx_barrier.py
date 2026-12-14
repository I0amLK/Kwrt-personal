#!/usr/bin/env python3
"""
Strictly verify the exact compiled ath11k source in mac80211-regular:
  1. Confirm NO Qualcomm NSS Wi-Fi offload files or nss_offload symbols exist.
  2. Verify (or insert deterministically) the dma_rmb() barrier inside
     ath11k_dp_process_rx() in drivers/net/wireless/ath/ath11k/dp_rx.c
     (OpenWrt Issue #24416, upstream ab52e3e44fe9b6).
  3. Never treat ambiguity or missing symbols as warnings — fail loudly (exit 1).
"""
import difflib
import glob
import re
import sys
from pathlib import Path


def fail(msg: str) -> int:
    print(msg, file=sys.stderr)
    print(f"::error::{msg}")
    return 1


def extract_function_span(src: str, signature: str) -> tuple[int, int]:
    """Return (start_idx, end_idx) for the brace-delimited C function body."""
    fn_start = src.find(signature)
    if fn_start == -1:
        raise ValueError(f"Function signature not found: {signature}")

    # Require unique match for the function definition
    if src.find(signature, fn_start + 1) != -1:
        raise ValueError(f"Multiple occurrences of function signature: {signature}")

    brace_open = src.find("{", fn_start)
    if brace_open == -1:
        raise ValueError(f"Opening brace not found for: {signature}")

    depth = 0
    in_line_comment = False
    in_block_comment = False
    in_str = False
    in_char = False
    i = brace_open
    n = len(src)

    while i < n:
        ch = src[i]
        nxt = src[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 1
        elif in_str:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_str = False
        elif in_char:
            if ch == "\\":
                i += 1
            elif ch == "'":
                in_char = False
        else:
            if ch == "/" and nxt == "/":
                in_line_comment = True
                i += 1
            elif ch == "/" and nxt == "*":
                in_block_comment = True
                i += 1
            elif ch == '"':
                in_str = True
            elif ch == "'":
                in_char = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return fn_start, i + 1
        i += 1

    raise ValueError(f"Unbalanced braces while parsing: {signature}")


def main() -> int:
    diff_out = Path(sys.argv[1]) if len(sys.argv) > 1 else None

    matches = sorted(
        glob.glob(
            "build_dir/target-*/linux-qualcommax_ipq60xx/mac80211-regular/backports-*/drivers/net/wireless/ath/ath11k/dp_rx.c"
        )
    )
    if len(matches) != 1:
        return fail(
            f"ERROR: Expected exactly 1 prepared mac80211-regular ath11k dp_rx.c, found {len(matches)}: {matches}"
        )

    dp_rx = Path(matches[0])
    ath11k_dir = dp_rx.parent
    print(f"Inspecting prepared ath11k source: {dp_rx}")

    # 1. Confirm pure non-NSS ath11k (no nss.c, no nss_offload in core.c or Makefile)
    nss_c = ath11k_dir / "nss.c"
    core_c = (ath11k_dir / "core.c").read_text()
    ath11k_mk = (ath11k_dir / "Makefile").read_text()
    if nss_c.exists() or "nss_offload" in core_c or "nss.o" in ath11k_mk:
        return fail(
            "ERROR: NSS Wi-Fi offload code detected in ath11k source! Expected pure upstream non-NSS ath11k."
        )
    print("OK: Verified pure upstream non-NSS ath11k (no nss.c, no nss_offload, no nss.o).")
    print(f"::notice::Verified pure upstream non-NSS ath11k at {dp_rx}")

    # 2. Strictly locate ath11k_dp_process_rx() and verify/insert dma_rmb()
    src = dp_rx.read_text()
    try:
        fn_start, fn_end = extract_function_span(src, "int ath11k_dp_process_rx(")
    except ValueError as exc:
        return fail(f"ERROR: {exc}")

    fn_body = src[fn_start:fn_end]

    if re.search(r"\b(?:dma_)?rmb\s*\(\s*\)", fn_body):
        print("OK: dma_rmb()/rmb() barrier is already present inside ath11k_dp_process_rx().")
        print("::notice::dma_rmb()/rmb() already present in ath11k_dp_process_rx().")
        if diff_out:
            diff_out.parent.mkdir(parents=True, exist_ok=True)
            diff_out.write_text("# Already present upstream; no patch applied.\n")
        return 0

    pattern = re.compile(r"([ \t]*ath11k_hal_srng_access_begin\(ab,\s*srng\);)")
    all_hits = pattern.findall(fn_body)
    if len(all_hits) != 1:
        return fail(
            f"ERROR: Expected exactly 1 'ath11k_hal_srng_access_begin(ab, srng);' inside ath11k_dp_process_rx(), found {len(all_hits)}."
        )

    new_fn_body, count = pattern.subn(r"\1\n\n\tdma_rmb();", fn_body, count=1)
    if count != 1:
        return fail("ERROR: Replacement count != 1 when inserting dma_rmb().")

    new_src = src[:fn_start] + new_fn_body + src[fn_end:]
    dp_rx.write_text(new_src)

    # Strict post-write verification
    recheck_src = dp_rx.read_text()
    r_start, r_end = extract_function_span(recheck_src, "int ath11k_dp_process_rx(")
    if "dma_rmb();" not in recheck_src[r_start:r_end]:
        return fail("ERROR: Post-write check failed — dma_rmb(); not found inside ath11k_dp_process_rx().")

    diff_text = "".join(
        difflib.unified_diff(
            src.splitlines(keepends=True),
            recheck_src.splitlines(keepends=True),
            fromfile=f"a/{dp_rx}",
            tofile=f"b/{dp_rx}",
            n=3,
        )
    )
    print("PATCHED: Inserted dma_rmb() inside ath11k_dp_process_rx():")
    print(diff_text)
    print("::notice::Patched dma_rmb() into ath11k_dp_process_rx() (verified post-write).")
    if diff_out:
        diff_out.parent.mkdir(parents=True, exist_ok=True)
        diff_out.write_text(diff_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
