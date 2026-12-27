"""Local STM32CubeMX batch generation and compilation with the user's Keil ARMCC5 tools."""
from __future__ import annotations

import os
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from .idea_keil import build_keil, find_tool, run
from .idea import ROOT, SENSORS, pins, validate
from . import compose


def ioc(data):
    system='mcu' in data
    d=compose.validate(data) if system else validate(data)
    base=ROOT/"examples/design-demo-complex/CubeMX/DeepLoop/DeepLoop.ioc"
    lines=[]
    for line in base.read_text(encoding="utf8").splitlines():
        if re.match(r"(Mcu\.(IP|Pin)|P[AB]\d|SPI2|VP_SYS_VS_ND|ProjectManager.functionlistsort)",line):
            continue
        if not d["uart"] and line.startswith("USART1."):
            continue
        lines.append(line.replace("DeepLoop","ChipIdea").replace("AskForMigrate=true","AskForMigrate=false")
                     .replace("LastFirmware=true","LastFirmware=false").replace("LibraryCopy=0","LibraryCopy=1"))
    ips=["NVIC","RCC","SYS"]
    init=["MX_GPIO_Init-GPIO-false-HAL-true","SystemClock_Config-RCC-false-HAL-false"]
    if compose.i2c(d) if system else d["mode"] in SENSORS:
        ips.append("I2C1")
        init.append("MX_I2C1_Init-I2C1-false-HAL-true")
    if d["uart"]:
        ips.append("USART1")
        init.append("MX_USART1_UART_Init-USART1-false-HAL-true")
    lines.append("ProjectManager.functionlistsort="+",".join(f"{i}-{v}" for i,v in enumerate(init,1)))
    ports=[]
    for pin in sorted(compose.pins(d) if system else pins(d),key=lambda item:item["number"]):
        port,s=pin["port"],pin["signal"]
        ports.append(port)
        lines.extend([f"{port}.Signal={s}",f"{port}.Locked=true"])
        if s.startswith("GPIO"):
            opt="GPIO_PuPd," if s=="GPIO_Input" else ""
            lines.extend([f"{port}.GPIOParameters={opt}GPIO_Label",f"{port}.GPIO_Label={pin['net']}"])
            if opt:
                lines.append(f"{port}.GPIO_PuPd=GPIO_PULLUP")
        else:
            mode="Serial_Wire" if s.startswith("SYS") else "I2C" if s.startswith("I2C") else "Asynchronous"
            lines.append(f"{port}.Mode={mode}")
    ports.append("VP_SYS_VS_Systick")
    for kind,items in (("IP",sorted(ips)),("Pin",ports)):
        lines.extend(f"Mcu.{kind}{i}={item}" for i,item in enumerate(items))
        lines.append(f"Mcu.{kind}{'s' if kind=='Pin' else ''}Nb={len(items)}")
    result="\n".join(sorted(lines))+"\n"
    return result.replace("STM32F103C8Tx","STM32F103CBTx") if d.get("mcu")=="C8304" else result


def cube_exe():
    return find_tool("CHIPPILOT_CUBEMX", [Path(os.getenv("ProgramFiles","C:/Program Files")) /
        "STMicroelectronics/STM32Cube/STM32CubeMX/STM32CubeMX.exe",shutil.which("STM32CubeMX.exe")])


def generate_cube(directory, data):
    exe=cube_exe()
    if not exe:
        raise ValueError("未找到 STM32CubeMX，请安装或设置 CHIPPILOT_CUBEMX 指向程序文件")
    d=directory.resolve()
    if any(c in str(d) for c in '\r\n"'):
        raise ValueError("工程路径含不支持的字符")
    d.mkdir()
    src=d/"ChipIdea.ioc"
    src.write_text(ioc(data),encoding="ascii")
    script=d.parent/"generate.txt"
    script.write_text(f'config load "{src}"\nproject name ChipIdea\nproject path "{d}"\nproject generate\nexit\n',encoding="utf8")
    java=exe.parent/"jre/bin/java.exe"
    cmd=[java,"-jar",exe.name] if java.exists() else [exe]
    with (d.parent/"cubemx.log").open("wb") as log:
        run([*cmd,"-q",script],exe.parent,log,240)
    if not all((d/name).is_file() for name in ["Src/main.c","MDK-ARM/ChipIdea.uvprojx","Src/stm32f1xx_hal_msp.c"]):
        raise ValueError("CubeMX 未生成完整的 MDK5 工程，请检查 F1 固件包 1.8.7 和 cubemx.log")


def check_gpio(src, msp, data):
    """Check the actual HAL port, mask and electrical mode in every init block."""
    actual={}
    for text in (src,msp):
        for block, port in re.findall(r"GPIO_InitStruct\.Pin\s*=\s*([^;]+;[^{}]*?)HAL_GPIO_Init\(\s*(\w+)\s*,",text):
            mode=re.search(r"\.Mode\s*=\s*(\w+)",block)
            if not mode:
                raise ValueError("GPIO 初始化缺少方向")
            for token in block.split(";",1)[0].split("|"):
                key=(port,token.strip())
                if key in actual:
                    raise ValueError("固件重复配置 GPIO")
                pull=re.search(r"\.Pull\s*=\s*(\w+)",block)
                actual[key]=(mode[1],pull[1] if pull else None)
    for pin in (compose.pins(data) if "mcu" in data else pins(data)):
        signal,net,port=pin["signal"],pin["net"],pin["port"]
        if signal.startswith("SYS"):
            continue
        key=(net+"_GPIO_Port",net+"_Pin") if signal.startswith("GPIO") else ("GPIO"+port[1],"GPIO_PIN_"+port[2:])
        if signal.startswith("GPIO") and key not in actual:
            key=("GPIO"+port[1],net+"_Pin")
        mode,pull=actual.get(key,(None,None))
        expected={"GPIO_Output":"GPIO_MODE_OUTPUT_PP","GPIO_Input":"GPIO_MODE_INPUT",
                  "USART1_TX":"GPIO_MODE_AF_PP","USART1_RX":"GPIO_MODE_INPUT",
                  "I2C1_SCL":"GPIO_MODE_AF_OD","I2C1_SDA":"GPIO_MODE_AF_OD"}[signal]
        if mode!=expected or (signal=="GPIO_Input" and pull!="GPIO_PULLUP"):
            raise ValueError(f"HAL 端口、方向或上拉复核失败 {port}")


def check_cube(d,data):
    from .idea_firmware import inject
    ioc_text=(d/"ChipIdea.ioc").read_text(encoding="utf-8-sig")
    conf=dict(line.split("=",1) for line in ioc_text.splitlines() if "=" in line)
    main=d/"Src/main.c"
    src=main.read_text(encoding="utf8")
    hdr=(d/"Inc/main.h").read_text(encoding="utf8")
    msp=(d/"Src/stm32f1xx_hal_msp.c").read_text(encoding="utf8")
    model="STM32F103CBTx" if data.get("mcu")=="C8304" else "STM32F103C8Tx"
    if conf.get("Mcu.UserName")!=model or "SWJ_NOJTAG()" not in msp or "SWJ_DISABLE()" in msp:
        raise ValueError("MCU 型号或 SWD 调试配置不符")
    for row in (compose.pins(data) if "mcu" in data else pins(data)):
        p,s=row["port"],row["signal"]
        if conf.get(p+".Signal")!=s:
            raise ValueError(f"CubeMX 引脚复核失败 {p}")
        if s.startswith("GPIO"):
            name=row["net"]
            if (conf.get(p+".GPIO_Label")!=name or f"{name}_Pin GPIO_PIN_{p[2:]}" not in hdr
                    or f"{name}_GPIO_Port GPIO{p[1]}" not in hdr):
                raise ValueError(f"GPIO 标签或引脚复核失败 {p}")
    if data["uart"] and "huart1.Init.BaudRate = 115200;" not in src:
        raise ValueError("串口波特率不符")
    if (compose.i2c(data) if "mcu" in data else data["mode"] in SENSORS) and "hi2c1.Init.ClockSpeed = 100000;" not in src:
        raise ValueError("I2C 速率不符")
    check_gpio(src,msp,data)
    main.write_text(inject(src,data), encoding="utf8")
    # CMSIS Core and device headers are copied locally by CubeMX. Remove the obsolete
    # 4.3.0 RTE core dependency only for this self-contained generated project.
    project=d/"MDK-ARM/ChipIdea.uvprojx"
    tree=ET.parse(project)
    if tree.findtext(".//Device")!=model[:-2]:
        raise ValueError("Keil 目标芯片与 CubeMX 不一致")
    if (d/"Drivers/CMSIS/Include/core_cm3.h").is_file():
        for parent in tree.findall(".//RTE/components"):
            for component in parent.findall("component"):
                if component.get("Cclass")=="CMSIS" and component.get("Cgroup")=="CORE":
                    parent.remove(component)
    tree.write(project,encoding="utf-8",xml_declaration=True)
