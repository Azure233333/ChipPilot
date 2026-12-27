"""Coordinate real local tools, reject mismatches and prepare a portable project."""
from __future__ import annotations

import csv
import html
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from . import design, idea, idea_board, idea_tools
from .reconcile import parse_protel_netlist

OUTPUT=idea.ROOT/"idea-runs"
PARTS={"C8734":("STM32F103C8T6","主控，LQFP48"),"C2757850":("AHT20","温湿度传感器，检查开孔与禁涂区"),
       "C7501582":("PH2.54-01-04PZD","四针排针，核对第 1 脚"),"C7501580":("PH2.54-01-02PZD","两针电源输入"),
       "C17673":("0805W8F4701T5E","4.7 kΩ，上拉或下拉"),"C17513":("0805W8F1001T5E","1 kΩ，限流"),
       "C15850":("CL21A106KAYNNNE","10 µF，复核直流偏置下有效容量"),
       "C49678":("CC0805KRX7R9BB104","100 nF，去耦或复位"),
       "C94868":("LTST-C170KRKT","红灯，确认焊盘与极性，1 为阴极"),
       "C49234124":("HX 3x4x2-2P-1.6N TACTILE SWITCH","常开按键，核对焊盘尺寸")}


def collect(net_text,expected):
    parsed=parse_protel_netlist(net_text)
    refs=expected["components"]
    if parsed["conflicts"] or len(parsed["components"])!=len(refs):
        raise ValueError("回读网表含冲突或物料数量不符")
    target={(r,k):v["net"] for r,c in refs.items() for k,v in c["pinInfoMap"].items() if v["net"]}
    if design.sch_map({"net":net_text})!=target:
        raise ValueError("实图网络与方案引脚不一致，停止交付")
    groups={}
    seen=set()
    for c in parsed["components"]:
        ref=c["designator"]
        code=c["fields"].get("Supplier Part")
        if (ref in seen or ref not in refs or code!=refs[ref]["props"]["Supplier Part"] or
                code not in PARTS or PARTS[code][0].upper()!=c["parttype"].upper() or not c["footprint"]):
            raise ValueError(f"{ref} 回读物料与器件表不符，停止生成采购单")
        seen.add(ref)
        groups.setdefault((code,c["parttype"],c["footprint"]),[]).append(ref)
    return [dict(code=code,model=model,package=fp,count=len(items),refs=" ".join(sorted(items)),
                 note=PARTS[code][1]) for (code,model,fp),items in groups.items()]


def make_csv(path,headers,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(["'"+str(v) if str(v).lstrip().startswith(("=","+","-","@")) else v for v in row])


def guide(info,bom,preview):
    esc=html.escape
    rows="".join(f'<tr><td><a href="https://www.lcsc.com/product-detail/{p["code"]}.html">{p["code"]}</a></td>'
        + "".join("<td>"+esc(str(p[key]))+"</td>" for key in ("model","count","refs","package","note"))+"</tr>" for p in bom)
    pins="".join(f'<tr><td>{p["port"]}</td><td>{p["number"]}</td><td>{p["net"]}</td><td>{p["use"]}</td></tr>' for p in info["pins"])
    img='<a href="schematic.png"><img src="schematic.png" alt="点击放大嘉立创原理图"></a>' if preview else ""
    serial=("<p>J3 为 3.3 V TTL 串口。2 脚 TX 接转换器 RX，4 脚共地，仅看输出无需连接 1、3 脚。"
            "打开 115200 8N1，复位后应出现 ChipIdea ready。</p>" if info["plan"]["uart"] else "")
    sensor=("<p>遇到 ERR AHT20 时先确认 U2 的电源、方向、0x38 地址和两颗上拉电阻。检查校准、忙标志和 CRC。"
            "错误会熄灯，熄灯本身不能证明环境正常。请勿将演示板用于安全报警。</p>" if info["plan"]["mode"] in idea.SENSORS else "")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChipIdea · {info['title']}</title><style>
body{{background:#eff5fc;color:#142d50;margin:0;font:16px/1.7 'Microsoft YaHei',sans-serif}}main{{max-width:1010px;margin:auto;padding:4vw}}
section,header{{padding:22px 30px;background:white;border-radius:18px;margin:18px 0;overflow:auto}}header{{background:#083477;color:white}}
small{{letter-spacing:.12em;color:#7ee4ff}}h1,h2{{margin:6px 0}}h2,a{{color:#154fc4}}b{{color:#864408}}
table{{border-collapse:collapse;font-size:14px;width:100%}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #dee8f4}}
th{{background:#f0f6ff;white-space:nowrap}}img{{width:100%;margin-top:14px}}code{{overflow-wrap:anywhere}}</style>
<main><header><small>CHIPPILOT  /  0.9　·　STM32F103C8T6</small><h1>{info['title']}</h1>
{info['behavior']}。<p>{info['nets']} 个网络　 /　{info['connections']} 个接点　 /　{info['parts']} 件物料</p></header>
<section><h2>01　先看核验结果</h2><p>CubeMX 文件、用户引脚和嘉立创回读网表已核对。{info['build']['note']}。</p>
<b>{esc(info['review'])}。仍须核对 C1、C2 的有效电容和 LED1 的极性及焊盘。未完成 PCB、打样和实物验证。</b>
<p>完整解压后打开 <a href="ChipPilot/ChipPilot.eprj3">嘉立创工程</a>，请保留 sch 与 pcb 目录。PCB 页留空，原理图使用同名网络连接。<a href="schematic.net">网表</a> · <a href="checks.json">检查记录</a></p>{img}</section>
<section><h2>02　准备器件</h2><p>下表按一块板统计。先核实型号和库存，再将 <a href="LCSC.csv">商城导入表</a> 中的商品编号、数量映射到立创商城 BOM 配单。<a href="BOM.csv">含位号的采购明细</a> 供装配复核。未查询实时价格、起订量或下单。</p>
<table><tr><th>立创编号</th><th>型号</th><th>件数</th><th>位号</th><th>封装</th><th>说明</th></tr>{rows}</table>
<p>另备稳压 3.3 V 电源、SWD 下载器与连接线{('、3.3 V USB 转串口' if serial else '')}。贴片器件需焊接或贴装。</p></section>
<section><h2>03　核对接线与供电</h2><p>J2 的 1 脚为稳压 3.3 V，2 脚为 GND。没有板载稳压和反接保护。断电检查方向和短路，请勿输入 5 V。J1 的 1 至 4 脚依次为目标电压参考、SWDIO、SWCLK、GND。先确认下载器参考脚方向，避免双路供电。</p>
<p>布局时 C3 至 C5 各贴近一个 VDD，C2 与 C6 靠近 VDDA，C1 靠近电源入口，C7 接复位脚。保留连续地回路。</p>
<table><tr><th>端口</th><th>封装脚</th><th>网络</th><th>用途</th></tr>{pins}</table>{serial}</section>
<section><h2>04　打开工程，验证现象</h2><p>用 STM32CubeMX 打开 <a href="ChipIdea/ChipIdea.ioc">ChipIdea.ioc</a> 检查配置。工程已含初始化代码，可直接用 Keil 5 打开
<a href="ChipIdea/MDK-ARM/ChipIdea.uvprojx">ChipIdea.uvprojx</a>，安装 STM32F1xx_DFP 与 ARM Compiler 5 后按 F7 编译。
<a href="ChipIdea/Src/main.c">应用代码</a> 在 USER CODE 区域。修改前请另存副本。</p>
<p>仅在实物接线与本图一致、供电正常时手动选择 SWD 下载。预期现象为{info['behavior']}。</p>{sensor}
<p>若连接失败，检查共地、参考电压和 SWD 顺序。若 µVision 提示找不到编译器，请确认设备包与编译器路径。也可双击 ChipIdea 文件夹内的 <code>rebuild.cmd</code>，用 Python 3.10+ 直接调用本机 Keil ARMCC 5。成功时会显示 Build OK，并更新 MDK-ARM 下的 HEX。失败后请勿使用旧 HEX。</p></section></main></html>"""


def deliver(job,info,report,build):
    base=Path(report["directory"])
    net=(base/"schematic.net").read_text(encoding="utf-8-sig")
    bom=collect(net,idea_board.circuit(info["plan"]))
    drc=report["schematicDRC"]
    if any(item.get("type") not in ("warn","info") for item in drc):
        raise ValueError("原理图 DRC 有错误，保留工作目录供检查")
    details=["%s（%s）"%(item["rule"],"、".join(p.get("name","").split("(")[0] for p in item.get("primitives",[]))) for item in drc]
    review="原理图 DRC 需复核 "+"，".join(details) if drc else "本次原理图 DRC 无报项"
    info=dict(info,build=build,review=review,connections=report["pins"],nets=report["nets"],parts=sum(p["count"] for p in bom),
              groups=len(bom),drc=drc)
    dest=job/"Project"
    dest.mkdir()
    shutil.copytree(Path(report["project"]).parent,dest/"ChipPilot")
    shutil.copytree(job/"ChipIdea",dest/"ChipIdea",ignore=shutil.ignore_patterns(".mxproject","*.log","*.bak","*.uvguix.*"))
    shutil.copyfile(Path(__file__).with_name("idea_keil.py"),dest/"ChipIdea/rebuild.py")
    (dest/"ChipIdea/rebuild.cmd").write_text(
        '@echo off\npython -B "%~dp0rebuild.py"\nset status=%errorlevel%\npause\nexit /b %status%\n',encoding="ascii")
    fw=Path.home()/"STM32Cube/Repository/STM32Cube_FW_F1_V1.8.7"
    for rel in ("License.md","Package_license.md","Drivers/CMSIS/LICENSE.txt","Drivers/CMSIS/Device/ST/STM32F1xx/LICENSE.txt","Drivers/STM32F1xx_HAL_Driver/LICENSE.txt"):
        if (fw/rel).is_file():
            shutil.copyfile(fw/rel,dest/"ChipIdea"/rel)
    shutil.copyfile(base/"schematic.net",dest/"schematic.net")
    preview=(base/"schematic.png").is_file()
    if preview:
        shutil.copyfile(base/"schematic.png",dest/"schematic.png")
    make_csv(dest/"LCSC.csv",["商品编号","数量"],[(p["code"],p["count"]) for p in bom])
    make_csv(dest/"BOM.csv",["商品编号","数量","位号","型号","封装","说明"],[list(p[k] for k in ("code","count","refs","model","package","note")) for p in bom])
    (dest/"checks.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")
    (dest/"START.html").write_text(guide(info,bom,preview),encoding="utf8")
    archive=job/"ChipIdea.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(dest.rglob("*")):
            if path.is_file():
                z.write(path,"ChipIdea-Project/"+path.relative_to(dest).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip():
            raise ValueError("压缩包校验失败")
    return dict(info,directory=str(dest),project=str(dest/"ChipPilot/ChipPilot.eprj3"),preview=preview)


def build(data,progress=lambda msg:None,output=OUTPUT):
    info=idea.describe(data)
    output.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix="Idea-",dir=output)).resolve()
    try:
        progress("1/4　STM32CubeMX 配置引脚、时钟与外设，生成 MDK5 工程")
        d=job/"ChipIdea"
        idea_tools.generate_cube(d,data)
        idea_tools.check_cube(d,data)
        progress("2/4　写入应用程序，调用 Keil ARMCC 5 编译、链接")
        compiled=idea_tools.build_keil(d)
        source=job/"circuit.json"
        source.write_text(json.dumps(idea_board.circuit(data),indent=2),encoding="utf8")
        report=design.build(source,route=False,output=job/"EDA",idea=True,
                            progress=lambda msg:progress("3/4　嘉立创 EDA · "+msg))
        progress("4/4　逐脚核对网表、汇总立创物料、打包与校验")
        return deliver(job,info,report,compiled)
    except Exception as exc:
        raise ValueError(f"{str(exc)[:410]}。工作记录位于 {job}") from exc
