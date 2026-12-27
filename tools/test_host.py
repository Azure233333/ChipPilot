"""Compile and run the production modules on a host with cl, gcc or clang."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chippilot.board import read_board, require
from chippilot.engine import Firmware


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cc", help="compiler path, by default cl/gcc/clang on PATH")
    cc = ap.parse_args().cc or shutil.which("cl") or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        sys.exit("No C compiler. With MSVC, run in the x64 Native Tools Command Prompt.")
    msvc = Path(cc).stem.lower() == "cl"
    board = read_board()
    base = Firmware.read()
    require(base == Firmware.from_board(board, "1-2"), "主机测试需要基准头文件")
    host = ROOT / "tests/host"
    fw = ROOT / "firmware"
    src = [fw / "src/cp_probe.c", fw / "src/cp_i2c.c", host / "test_probe.c"]
    for alt, pos in enumerate(("1-2", "2-3")):
        with tempfile.TemporaryDirectory(prefix="cp-host-") as tmp:
            variant = Firmware.from_board(board, pos)
            print(f"Host mock HAL / read {variant.active}", flush=True)
            (Path(tmp) / "cp_map.h").write_text(variant.render(), encoding="ascii")
            inc = [tmp, host, fw / "include"]
            exe = "host.exe" if os.name == "nt" else "host"
            if msvc:
                opts = ["/nologo", "/W4", "/WX", "/std:c11", f"/DEXPECT_ALT={alt}",
                        *["/I" + str(p) for p in inc], "/Fe:" + exe]
            else:
                opts = ["-std=c11", "-Wall", "-Wextra", "-Werror", f"-DEXPECT_ALT={alt}",
                        *["-I" + str(p) for p in inc], "-o", exe]
            subprocess.run([cc, *opts, *map(str, src)], cwd=tmp, check=True)
            subprocess.run([str(Path(tmp) / exe)], cwd=tmp, check=True)


if __name__ == "__main__":
    main()
