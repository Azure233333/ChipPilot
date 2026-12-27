"""Flash a ChipPilot F103 image through ST-Link using pyOCD.

Default: firmware/bench_oled/prebuilt/chippilot-bench-<variant>.hex.
Use ``--image`` for the official v0.3 serial firmware (v03_flash.cmd wraps it).
It never touches project/case files.

Prerequisites: ST-Link/V2 wired to SWDIO=PA13, SWCLK=PA14, GND (3V3 optional),
the board powered, and ``python -m pip install pyocd``.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREBUILT = ROOT / "firmware" / "bench_oled" / "prebuilt"
PACK_NAME = "Keil.STM32F1xx_DFP.2.4.1.pack"
PACK_URL = "https://www.keil.com/pack/" + PACK_NAME


def find_pack(explicit=None, download=True):
    """Locate (or fetch once into tools/.cache) the STM32F1 CMSIS device pack.

    pyOCD 0.47's built-in target list only has stm32f103rc; the C8 target
    definition (same series, 64 KB flash) comes from Keil's STM32F1 DFP.
    """
    candidates = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env = os.environ.get("CHIPPILOT_STM32_DFP")
    if env:
        candidates.append(Path(env).expanduser())
    candidates.extend([
        ROOT / "tools" / "packs" / PACK_NAME,
        ROOT / "tools" / ".cache" / PACK_NAME,
        ROOT.parent / "chipwork" / "packs" / PACK_NAME,
        Path.home() / ".pyocd" / "packs" / PACK_NAME,
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    if not download:
        return None
    cache = ROOT / "tools" / ".cache" / PACK_NAME
    cache.parent.mkdir(parents=True, exist_ok=True)
    print("首次烧录需要 STM32F1 目标定义包，下载约 48 MB：" + PACK_URL)
    try:
        part = cache.with_suffix(".part")
        urllib.request.urlretrieve(PACK_URL, part)
        part.replace(cache)
        print("已缓存到:", cache)
        return cache
    except Exception as exc:
        print("目标定义包下载失败：%s" % exc, file=sys.stderr)
        print("请手动下载 %s 并用 --pack 指定，或设置 CHIPPILOT_STM32_DFP。" % PACK_URL,
              file=sys.stderr)
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=["ssd1306", "sh1106"], default="ssd1306")
    parser.add_argument("--image", help="要烧录的 .hex（默认按 --variant 选 bench 自检镜像）")
    parser.add_argument("--target", default="stm32f103c8")
    parser.add_argument("--pack", help="STM32F1 CMSIS DFP .pack 路径（默认自动查找/首次自动下载）")
    parser.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    args = parser.parse_args(argv)
    image = Path(args.image).expanduser().resolve() if args.image else PREBUILT / ("chippilot-bench-%s.hex" % args.variant)
    if not image.is_file():
        print("找不到固件镜像：%s" % image, file=sys.stderr)
        print("可先运行 python -B tools/build_bench_gcc.py --variant all", file=sys.stderr)
        return 2
    if importlib.util.find_spec("pyocd") is None:
        print("还没有安装 pyocd。请先运行：", file=sys.stderr)
        print("  python -m pip install pyocd", file=sys.stderr)
        print("或者用 STM32CubeProgrammer 图形界面烧录：", file=sys.stderr)
        print("  " + str(image), file=sys.stderr)
        return 2
    try:
        probe = subprocess.run([sys.executable, "-m", "pyocd", "list"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print("无法运行 pyocd list：%s" % exc, file=sys.stderr)
        return 2
    probe_text = (probe.stdout or "") + (probe.stderr or "")
    if ("No available debug probes" in probe_text or
            not re.search(r"ST-LINK|STLink|CMSIS-DAP|DAPLink|J-Link|ULINK", probe_text, re.I)):
        print("没有检测到 ST-Link/调试器（pyocd list）：", file=sys.stderr)
        print(probe_text.strip() or "（空输出）", file=sys.stderr)
        print("请检查 ST-Link 是否插好、SWDIO→PA13/SWCLK→PA14/GND 是否接好、板子是否上电；"
              "设备管理器应出现 STM32 STLink。", file=sys.stderr)
        return 2
    print("检测到调试器：", " ".join(probe_text.strip().splitlines())[:220])
    pack = find_pack(args.pack, download=not args.dry_run)
    if pack is None and not args.dry_run:
        return 2
    pack_args = ["--pack", str(pack)] if pack is not None else []
    if args.dry_run and pack is None:
        print("提示：首次实际烧录会自动下载 STM32F1 目标定义包（%s，约 48 MB）" % PACK_NAME)
    cmd = [sys.executable, "-m", "pyocd", "flash", "-t", args.target,
           *pack_args, "--format", "hex", str(image)]
    print("将烧录:", image)
    print("命令:", " ".join('"%s"' % c if " " in c else c for c in cmd))
    if args.dry_run:
        return 0
    print("请确认 ST-Link 已接好：SWDIO→PA13, SWCLK→PA14, GND；板子已上电。")
    try:
        return subprocess.run(cmd, timeout=180).returncode
    except subprocess.TimeoutExpired:
        print("pyocd flash 超时（180 s）；请检查 ST-Link 连接，必要时重新插拔。", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
