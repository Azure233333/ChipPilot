"""Build the official v0.3 ChipPilot serial firmware with GNU Arm GCC + CubeF1.

This is an alternative to ``build_f103.py`` (which needs ARMCLANG).  It uses
the STM32CubeF1 HAL, the GCC startup file and ``stm32f103c8.ld``; no CubeIDE
or Keil installation is needed, only arm-none-eabi-gcc and an extracted
STM32CubeF1 tree (Installed e.g. under the STM32Cube Repository).

Output: firmware/standalone/prebuilt/chippilot-v0.3-pb1.hex and .bin.
The image speaks the v0.3 serial protocol on USART1 (PA9 TX, PA10 RX,
115200 8N1) and uses cp_map.h's PB1 input (PB0 -> 1k -> PB1).  It does NOT
drive the OLED and is not the bench_oled self-test image.

Usage:
    python -B tools/build_f103_gcc.py --cube <STM32Cube_FW_F1 dir> \
        --gcc-bin <dir containing arm-none-eabi-gcc>
    # or set CHIPPILOT_CUBE_F1 / CHIPPILOT_ARM_GCC
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDALONE = ROOT / "firmware" / "standalone"
PREBUILT = STANDALONE / "prebuilt"
LINKER = STANDALONE / "stm32f103c8.ld"
CUBE_DEFAULT = Path.home() / "STM32Cube" / "Repository" / "STM32Cube_FW_F1_V1.8.6"


def _tool(gcc, base):
    suffix = ".exe" if gcc.suffix.lower() == ".exe" else ""
    return gcc.with_name("arm-none-eabi-" + base + suffix)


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
    for c in candidates:
        if c.is_file():
            return c
    raise SystemExit("未找到 arm-none-eabi-gcc；请安装 GNU Arm 工具链，或用 --gcc-bin / CHIPPILOT_ARM_GCC 指定 bin 目录。")


def find_cube(cube=None):
    candidates = []
    if cube:
        candidates.append(Path(cube))
    env = os.environ.get("CHIPPILOT_CUBE_F1")
    if env:
        candidates.append(Path(env))
    repo = Path.home() / "STM32Cube" / "Repository"
    if repo.is_dir():
        candidates.extend(sorted(repo.glob("STM32Cube_FW_F1_*"), reverse=True))
    candidates.append(CUBE_DEFAULT)
    for c in candidates:
        if (c / "Drivers" / "STM32F1xx_HAL_Driver" / "Inc").is_dir() and (c / "Drivers" / "CMSIS" / "Device" / "ST" / "STM32F1xx").is_dir():
            return c
    raise SystemExit("未找到 STM32CubeF1。请下载 STM32CubeF1 并用 --cube / CHIPPILOT_CUBE_F1 指向其根目录。")


def run(cmd, cwd, env):
    proc = subprocess.run([str(c) for c in cmd], cwd=str(cwd), env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout[-4000:])
        sys.stderr.write(proc.stderr[-4000:])
        raise SystemExit("构建失败（退出码 %s）：%s" % (proc.returncode, " ".join(str(c) for c in cmd)))
    return proc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cube", help="STM32CubeF1 根目录（含 Drivers/）")
    parser.add_argument("--gcc-bin", help="arm-none-eabi-gcc 所在 bin 目录，或编译器完整路径")
    parser.add_argument("--map", type=Path, default=ROOT / "firmware" / "include" / "cp_map.h")
    parser.add_argument("--out", type=Path, default=PREBUILT)
    parser.add_argument("--keep-elf", action="store_true")
    args = parser.parse_args(argv)
    gcc = find_gcc(args.gcc_bin)
    cube = find_cube(args.cube)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    build = out / ".build"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)
    env = os.environ.copy()
    env["TMP"] = str(build)
    env["TEMP"] = str(build)

    hal = cube / "Drivers" / "STM32F1xx_HAL_Driver"
    cmsis = cube / "Drivers" / "CMSIS"
    device = cmsis / "Device" / "ST" / "STM32F1xx"
    templates = device / "Source" / "Templates"
    start = templates / "gcc" / "startup_stm32f103xb.s"
    includes = [build, ROOT / "firmware" / "include", STANDALONE, hal / "Inc",
                device / "Include", cmsis / "Include"]
    modules = ["", "_gpio", "_cortex", "_rcc", "_rcc_ex", "_pwr", "_flash", "_flash_ex"]
    sources = [STANDALONE / "main.c", ROOT / "firmware" / "src" / "cp_probe.c",
               ROOT / "firmware" / "src" / "cp_link.c", STANDALONE / "gcc_stubs.c",
               templates / "system_stm32f1xx.c", start] + [
                  hal / "Src" / ("stm32f1xx_hal" + m + ".c") for m in modules]
    for needed in [start, args.map, *sources]:
        if not Path(needed).is_file():
            raise SystemExit("缺少构建依赖：" + str(needed))
    (build / "cp_map.h").write_text(Path(args.map).read_text(encoding="utf-8"), encoding="utf-8")

    common = [gcc, "-mcpu=cortex-m3", "-mthumb", "-std=gnu11", "-Os", "-g",
              "-ffunction-sections", "-fdata-sections", "-DSTM32F103xB", "-DUSE_HAL_DRIVER",
              *["-I" + str(p) for p in includes]]
    objs = []
    for src in sources:
        obj = build / (src.stem + ".o")
        flags = ["-Wall", "-Wextra"] if src.parent in (STANDALONE, ROOT / "firmware" / "src") else []
        p = run(common + flags + ["-c", src, "-o", obj], build, env)
        if p.stderr.strip():
            print("WARN %s: %s" % (src.name, p.stderr.strip()[:600]))
        objs.append(obj)

    elf = out / "chippilot-v0.3-pb1.elf"
    ld_map = build / "chippilot-v0.3-pb1.map"
    link = [gcc, "-mcpu=cortex-m3", "-mthumb", *objs, "-T", LINKER, "-nostartfiles",
            "--specs=nano.specs", "--specs=nosys.specs", "-Wl,--gc-sections",
            "-Wl,--defsym=end=_ebss", "-Wl,-Map=" + str(ld_map),
            "-Wl,--print-memory-usage", "-o", elf]
    p = run(link, build, env)
    print(p.stdout[-1200:].strip())
    print(run([_tool(gcc, "size"), elf], build, env).stdout.strip())
    hexf = out / "chippilot-v0.3-pb1.hex"
    binf = out / "chippilot-v0.3-pb1.bin"
    run([_tool(gcc, "objcopy"), "-O", "ihex", elf, hexf], build, env)
    run([_tool(gcc, "objcopy"), "-O", "binary", elf, binf], build, env)
    print("HEX %s (%d bytes)" % (hexf, hexf.stat().st_size))
    print("BIN %s (%d bytes)" % (binf, binf.stat().st_size))
    if not args.keep_elf:
        for extra in (elf, ld_map):
            try:
                extra.unlink()
            except OSError:
                pass
    shutil.rmtree(build, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
