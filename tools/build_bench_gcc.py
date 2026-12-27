"""Build the F103 + 4-pin OLED bench-test firmware with arm-none-eabi-gcc.

This image is independent of the v0.3 ChipPilot serial firmware and of HAL:
it only needs the GNU Arm embedded toolchain.  It drives the OLED, toggles
PC13 and checks PB0 -> PB1 / PA7 loopback so the board can be verified with
just an ST-Link and the 4-pin OLED (no USB-TTL required).

Usage:
    python -B tools/build_bench_gcc.py --gcc-bin <dir-with-arm-none-eabi-gcc>
    python -B tools/build_bench_gcc.py --variant ssd1306
    python -B tools/build_bench_gcc.py --variant all

The default output directory is firmware/bench_oled/prebuilt; *.hex and *.bin
are written there.  Set CHIPPILOT_ARM_GCC instead of --gcc-bin if preferred.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "firmware" / "bench_oled"
LD = BENCH / "stm32f103c8.ld"
SOURCES = [BENCH / "bench_main.c", BENCH / "oled.c"]
VARIANTS = {"ssd1306": 0, "sh1106": 1}


def find_gcc(gcc_bin=None):
    if gcc_bin is None:
        gcc_bin = os.environ.get("CHIPPILOT_ARM_GCC")
    candidates = []
    if gcc_bin:
        p = Path(gcc_bin)
        candidates.append(p / "arm-none-eabi-gcc.exe" if p.is_dir() else p)
    found = shutil.which("arm-none-eabi-gcc")
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit("未找到 arm-none-eabi-gcc。请安装 GNU Arm 嵌入式工具链，"
                     "或用 --gcc-bin / CHIPPILOT_ARM_GCC 指向 bin 目录。")


def run(cmd, cwd=None):
    env = os.environ.copy()
    if cwd:
        # Keep GCC's own temporary files beside the output; this also works on
        # machines where the user's TEMP directory is not writable.
        env["TMP"] = str(cwd)
        env["TEMP"] = str(cwd)
    proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout)
        sys.stderr.write(proc.stderr)
        raise SystemExit("构建失败（退出码 %s）：%s" % (proc.returncode, " ".join(str(c) for c in cmd)))
    return proc


def build_variant(gcc, variant, out_dir, keep_elf=False):
    elf = out_dir / ("chippilot-bench-%s.elf" % variant)
    ld_map = out_dir / ("chippilot-bench-%s.map" % variant)
    common = [gcc, "-mcpu=cortex-m3", "-mthumb", "-std=gnu99", "-Os", "-g",
              "-ffreestanding", "-fno-builtin", "-fno-common", "-ffunction-sections",
              "-fdata-sections", "-Wall", "-Wextra", "-Werror",
              "-I", str(BENCH), "-DOLED_SH1106=%d" % VARIANTS[variant],
              *SOURCES, "-T", str(LD), "-nostdlib",
              "-Wl,--gc-sections", "-Wl,--build-id=none", "-Wl,-Map=" + str(ld_map),
              "-lgcc", "-o", str(elf)]
    proc = run(common, cwd=out_dir)
    suffix = ".exe" if gcc.suffix.lower() == ".exe" else ""
    size = run([gcc.with_name("arm-none-eabi-size" + suffix), str(elf)])
    objcopy = gcc.with_name("arm-none-eabi-objcopy" + suffix)
    hex_path = out_dir / ("chippilot-bench-%s.hex" % variant)
    bin_path = out_dir / ("chippilot-bench-%s.bin" % variant)
    run([objcopy, "-O", "ihex", str(elf), str(hex_path)])
    run([objcopy, "-O", "binary", str(elf), str(bin_path)])
    if not keep_elf:
        for extra in (elf, ld_map):
            try:
                extra.unlink()
            except OSError:
                pass
    print("== chippilot-bench-%s ==" % variant)
    print(size.stdout.strip())
    print("HEX %s (%d bytes)" % (hex_path, hex_path.stat().st_size))
    print("BIN %s (%d bytes)" % (bin_path, bin_path.stat().st_size))
    return hex_path, bin_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gcc-bin", help="directory containing arm-none-eabi-gcc(.exe), or the compiler path")
    parser.add_argument("--variant", choices=["all", "ssd1306", "sh1106"], default="all")
    parser.add_argument("--out", type=Path, default=BENCH / "prebuilt")
    parser.add_argument("--keep-elf", action="store_true")
    args = parser.parse_args(argv)
    gcc = find_gcc(args.gcc_bin)
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    variants = list(VARIANTS) if args.variant == "all" else [args.variant]
    for variant in variants:
        build_variant(gcc, variant, out_dir, keep_elf=args.keep_elf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
