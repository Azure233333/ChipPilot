"""Build an F103 image with local Arm Compiler 6 and an external CubeF1 tree."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chippilot.board import HEADER, NETLIST, PINMAP, PROFILE, read_board, require
from chippilot.engine import Firmware


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cube", type=Path, default=os.getenv("CHIPPILOT_CUBE_F1"))
    ap.add_argument("--arm-bin", type=Path, default=os.getenv("CHIPPILOT_ARM_BIN"))
    ap.add_argument("--map", type=Path, default=HEADER)
    ap.add_argument("--pinmap", type=Path, default=PINMAP)
    ap.add_argument("--netlist", type=Path, default=NETLIST)
    ap.add_argument("--profile", type=Path, default=PROFILE)
    ap.add_argument("--out", type=Path, required=True, help="new output directory")
    ap.add_argument("--i2c", action="store_true", help="opt-in PB6/PB7 address checks after GPIO")
    args = ap.parse_args()
    if not args.cube or not args.arm_bin:
        ap.error("set --cube and --arm-bin or CHIPPILOT_CUBE_F1 and CHIPPILOT_ARM_BIN")
    board = read_board(args.netlist, args.pinmap, args.profile)
    fw = Firmware.read(args.map)
    require(fw.wiring() == Firmware.from_board(board, "1-2").wiring(),
            "固件的初始化引脚与当前底板配置不一致")
    out = args.out.resolve()
    tools = args.arm_bin.resolve()
    ext = ".exe" if os.name == "nt" else ""
    drv = args.cube.resolve() / "Drivers"
    hal = drv / "STM32F1xx_HAL_Driver"
    cmsis = drv / "CMSIS"
    device = cmsis / "Device/ST/STM32F1xx"
    templates = device / "Source/Templates"
    start = templates / "arm/startup_stm32f103xb.s"
    src = ROOT / "firmware/src"
    target = ROOT / "firmware/standalone"
    includes = [out, ROOT / "firmware/include", target, hal / "Inc",
                device / "Include", cmsis / "Include"]
    modules = ["", "_gpio", "_cortex", "_rcc", "_rcc_ex", "_pwr", "_flash", "_flash_ex"]
    sources = [target / "main.c", src / "cp_probe.c", src / "cp_link.c",
               templates / "system_stm32f1xx.c"]
    if args.i2c:
        sources.append(src / "cp_i2c.c")
        modules += ["_i2c", "_dma"]
    sources += [hal / "Src" / ("stm32f1xx_hal" + mod + ".c") for mod in modules]
    for path in [start, *sources, *(tools / (t + ext) for t in ("armclang", "armasm", "armlink", "fromelf"))]:
        require(path.is_file(), f"缺少构建依赖 {path}")
    out.mkdir(parents=True, exist_ok=False)
    (out / "cp_map.h").write_text(fw.render(), encoding="ascii")
    if args.i2c:
        a, b = board.cfg["oled_candidates_7bit"]
        sensor = board.cfg["sensor_7bit"]
        (out / "cp_addresses.h").write_text(
            f"#define CP_OLED_A {a}U\n#define CP_OLED_B {b}U\n#define CP_AHT20 {sensor}U\n",
            encoding="ascii")

    def run(tool, *args):
        subprocess.run([str(tools / (tool + ext)), *map(str, args)], cwd=out, check=True)

    run("armclang", "--version")
    opts = ["--target=arm-arm-none-eabi", "-mcpu=cortex-m3", "-mthumb", "-std=c99",
            "-ffunction-sections", "-fdata-sections", "-Oz", "-g", "-DSTM32F103xB",
            "-DUSE_HAL_DRIVER", *["-I" + str(path) for path in includes]]
    if args.i2c:
        opts.append("-DCP_ENABLE_I2C")
    run("armasm", "--cpu=Cortex-M3", "-g", "-o", "startup.o", start)
    objects = ["startup.o"]
    for path in sources:
        obj = path.stem + ".o"
        flags = ["-Wall", "-Wextra", "-Werror"] if path.parent in (src, target) else []
        run("armclang", *opts, *flags, "-c", path, "-o", obj)
        objects.append(obj)
    run("armlink", "--cpu=Cortex-M3", "--scatter", target / "f103c8.sct", "--map",
        "--symbols", "--list=firmware.map", "--info=sizes", "--summary_stderr",
        "--entry=Reset_Handler", *objects, "-o", "firmware.axf")
    run("fromelf", "--i32combined", "--output=firmware.hex", "firmware.axf")
    run("fromelf", "--bin", "--output=firmware.bin", "firmware.axf")
    raw = (out / "firmware.bin").read_bytes()
    sp, reset = struct.unpack_from("<II", raw)
    require(64 <= len(raw) <= 65536 and 0x20000000 < sp <= 0x20005000 and sp % 8 == 0,
            "镜像长度或栈顶异常")
    require(reset & 1 and 0x08000000 <= reset - 1 < 0x08000000 + len(raw), "复位向量异常")
    print(f"BUILT {fw.output} -> {fw.active}  I2C={args.i2c}  {len(raw)} bytes"
          f"  SP=0x{sp:08X} RESET=0x{reset:08X}  no flashing")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(f"build failed: {err}")
