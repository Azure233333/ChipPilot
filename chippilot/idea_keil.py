"""Build only a trusted generated project with Keil ARM Compiler 5, without UV4."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

def find_tool(name, paths):
    for base in [os.getenv(name), *paths]:
        if base and Path(base).is_file():
            return Path(base).resolve()
    return None


def arm_exe():
    return find_tool("CHIPPILOT_ARMCC", [shutil.which("armcc.exe"), *[Path(d)/"ARM/ARMCC/bin/armcc.exe"
        for d in ("C:/Keil_v5","C:/Keil","D:/Keil_v5","D:/Keil","E:/Keil","E:/Keil_v5")]])


def run(cmd, directory, log, timeout=60):
    result=subprocess.run([str(x) for x in cmd],cwd=directory,stdin=subprocess.DEVNULL,
        stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=timeout)
    if result.returncode:
        raise ValueError(f"{Path(cmd[0]).name} 失败，返回码 {result.returncode}，请检查 {log.name}")


SCATTER="""LR_IROM1 0x08000000 0x10000 {
  ER_IROM1 0x08000000 0x10000 {
    *.o (RESET, +First)
    *(InRoot$$Sections)
    .ANY (+RO)
  }
  RW_IRAM1 0x20000000 0x5000 {
    .ANY (+RW +ZI)
  }
}
"""


def build_keil(d):
    cc=arm_exe()
    if not cc:
        return {"compiled":False,"note":"未找到 Keil ARMCC 5，请在 µVision 中手动重新编译"}
    project=d/"MDK-ARM/ChipIdea.uvprojx"
    tree=ET.parse(project)
    sources=[]
    for item in tree.findall(".//FilePath"):
        path=(project.parent/item.text).resolve(strict=True)
        if not path.is_relative_to(d.resolve()) or path.suffix.lower() not in (".c",".s"):
            raise ValueError("Keil 源文件超出工程范围")
        sources.append(path.relative_to(d.resolve()))
    includes=["Inc","Drivers/STM32F1xx_HAL_Driver/Inc","Drivers/STM32F1xx_HAL_Driver/Inc/Legacy",
              "Drivers/CMSIS/Device/ST/STM32F1xx/Include","Drivers/CMSIS/Include"]
    if Path("Src/main.c") not in sources or sum(p.suffix.lower()==".s" for p in sources)!=1:
        raise ValueError("Keil 工程缺失主程序或启动文件")
    with (d.parent/"compile.log").open("wb") as log, tempfile.TemporaryDirectory(dir=d.parent) as tmp:
        scratch=Path(tmp)
        objects=[]
        for index,src in enumerate(sources):
            obj=scratch/f"src{index}.o"
            if src.suffix.lower()==".s":
                cmd=[cc.with_name("armasm.exe"),"--cpu=Cortex-M3","--pd","__MICROLIB SETA 1"]
            else:
                cmd=[cc,"--cpu=Cortex-M3","--c99","--split_sections","-O1","--apcs=interwork",
                     "--library_type=microlib","-DUSE_HAL_DRIVER","-DSTM32F103xB","-c",*["-I"+inc for inc in includes]]
            run([*cmd,src,"-o",obj],d,log)
            objects.append(obj)
        scatter=scratch/"ChipIdea.sct"
        target_model=tree.findtext(".//Device")
        if target_model not in ("STM32F103CB","STM32F103C8"):
            raise ValueError("Keil 目标芯片不支持")
        linker=SCATTER.replace("0x10000","0x20000") if target_model=="STM32F103CB" else SCATTER
        scatter.write_text(linker,encoding="ascii")
        axf=scratch/"ChipIdea.axf"
        run([cc.with_name("armlink.exe"),"--cpu=Cortex-M3","--library_type=microlib",
             "--scatter="+str(scatter),"--info=sizes",*objects,"-o",axf],d,log)
        target=d/"MDK-ARM/ChipIdea.hex"
        run([cc.with_name("fromelf.exe"),"--i32combined","--output="+str(target),axf],d,log)
        if not target.read_bytes().strip().endswith(b":00000001FF"):
            raise ValueError("HEX 尾记录缺失")
    return {"compiled":True,"sources":len(sources),"note":"Keil ARMCC 5 已编译、链接并导出 HEX，尚未上板"}


if __name__ == "__main__":
    root=Path(__file__).resolve().parent
    if not (root/"MDK-ARM/ChipIdea.uvprojx").is_file():
        raise SystemExit("Run this from a generated ChipIdea folder.")
    try:
        result=build_keil(root)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(error)
        raise SystemExit("Build failed. See compile.log in the project root.") from None
    if not result["compiled"]:
        raise SystemExit("Set CHIPPILOT_ARMCC to the full path to ArmCC.exe and try again.")
    print("Build OK - MDK-ARM/ChipIdea.hex")
