"""Coordinate real local tools, reject mismatches and prepare a portable project."""
from __future__ import annotations

import csv
import html
import os
import stat
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

from . import design, idea, system_board, compose, idea_tools
from .reconcile import parse_protel_netlist

OUTPUT=idea.ROOT/"idea-runs"
PARTS={"C8304":("STM32F103CBT6","128 KB 主控，与 C8 封装兼容，复核器件映射"),
       "C125090":("LTST-C170GKT","黄绿灯，核对 1 脚为阴极"),
       "C615210":("24LC256-E/SN","32 KiB EEPROM，I²C 地址 0x50"),
       "C8734":("STM32F103C8T6","主控，LQFP48"),"C2757850":("AHT20","温湿度传感器，检查开孔与禁涂区"),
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
    pcb=info["board"]
    size=info["outline"]
    width,height=size["mm"]
    size_mode={"auto":"自动确定","fixed":"按需求指定","legacy":"沿用原版"}[size["mode"]]
    if info["stage"]=="layout":
        status=f"""<h2>已布局 · 尚未布线，禁止投板</h2>
<p>当前有 {pcb['unrouted']} 条飞线，待完成走线、铺铜与最终 DRC。已保存 CubeMX、Keil、原理图、PCB 布局及采购清单。</p>
<p>在“想法建工程”点击“开始自动布线”，或在 ChipPilot 源码目录执行 <code>python -B -m chippilot.idea_cli --route "底稿所在的完整目录"</code>，路径指向本页所在文件夹。程序将创建新的副本。</p>"""
    else:
        status=f"""<p>ChipPilot 本地 A* 双层布线 · PCB DRC {pcb['drc']} · 飞线 {pcb['unrouted']} · 原理图与 PCB 焊盘网络逐脚一致。</p>
<p>顶层信号 {pcb['top']}% · {pcb['vias']} 个过孔 · 底层地铜 {pcb['regions']} 个连通区 · {pcb['mm']} mm 铜线。<a href="copper.html">放大走线</a> · <a href="engineering.json">电气检查</a></p>
"""
    board_pic='<a href="board.png"><img src="board.png" alt="实际 PCB"></a>' if pcb["image"] else ""
    measured=" · ".join(esc(x) for x in pcb["warnings"]) or "无其他预检提示"
    selection="".join(f"<tr><td>{x['name']}</td><td>{x['code']}</td><td>{esc(x['reason'])}</td></tr>" for x in info["selected"])
    oled=("<p>J4 的 1 至 4 脚依次为 GND、3V3、SCL、SDA。用线缆外接 0x3C OLED，先检查模块引脚顺序与 I²C 上拉。屏幕单独计入采购表，不占用板上封装位置。</p>" if info["plan"]["display"] else "")
    memory=("<p>U3 保存每次稳定按键后的计数。新器件从零开始，写入后回读。请实际测试掉电恢复与写入寿命。显示 ERR 时请检查供电和总线。</p>" if info["plan"]["memory"] else "")
    core=("<p>J5 的 1 至 4 脚依次为 PA4、PA5、PA6、PA7，J6 为 PB12、PB13、PB14、PB15，均为 3.3 V 输入上拉。排针没有电源脚，请从 J2 共地。J1 用于 SWD。"
          "固件运行后在 Keil Watch 观察 cp_heartbeat 每秒递增，cp_inputs 的低四位对应 J5，高四位对应 J6。无外接负载时预期为 0xFF。</p>"
          if info["plan"].get("profile")=="core" else "")
    serial=("<p>J3 为 3.3 V TTL 串口。2 脚 TX 接转换器 RX，4 脚共地，仅看输出无需连接 1、3 脚。"
            "打开 115200 8N1，复位后应出现 ChipPilot 1.2 ready。</p>" if info["plan"]["uart"] else "")
    sensor=("<p>遇到温湿度 ERR 时先确认 U2 的电源、方向、0x38 地址和两颗上拉电阻。检查校准、忙标志和 CRC。"
            "留意通信异常，熄灯本身不能证明环境正常。请勿将演示板用于安全报警。</p>" if info["plan"]["sensor"] else "")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChipIdea · {esc(info['title'])}</title><style>
body{{background:#eff5fc;color:#142d50;margin:0;font:16px/1.7 'Microsoft YaHei',sans-serif}}main{{max-width:1010px;margin:auto;padding:4vw}}
section,header{{padding:22px 30px;background:white;border-radius:18px;margin:18px 0;overflow:auto}}header{{background:#083477;color:white}}
small{{letter-spacing:.12em;color:#7ee4ff}}h1,h2{{margin:6px 0}}h2,a{{color:#154fc4}}b{{color:#864408}}
table{{border-collapse:collapse;font-size:14px;width:100%}}td,th{{text-align:left;padding:9px;border-bottom:1px solid #dee8f4}}
th{{background:#f0f6ff;white-space:nowrap}}img{{width:100%;margin-top:14px}}code{{overflow-wrap:anywhere}}</style>
<main><header><small>CHIPPILOT  /  1.2　·　{info['mcu']}</small><h1>{esc(info['title'])}</h1>
<p>{esc(info.get("summary",""))}</p>
<p>PCB 板框　{width:g} × {height:g} mm　·　{size_mode}　·　已核对实际板框。矩形双层板，未包含外壳与安装孔。</p>{esc(info['behavior'])}。<p>{info['nets']} 个网络　 /　{info['connections']} 个接点　 /　{info['parts']} 件物料</p></header>
<section><h2>01　先看核验结果</h2><p>CubeMX 文件、用户引脚和嘉立创回读网表已核对。{info['build']['note']}。</p>
<b>{esc(info['review'])}。仍须复核器件映射、极性、封装和电流预算，尚未打样或实测。</b>
<p>完整解压后打开 <a href="ChipPilot/ChipPilot.eprj3">嘉立创工程</a>，请保留 sch 与 pcb 目录。原理图使用同名网络连接。<a href="schematic.net">网表</a> · <a href="checks.json">检查记录</a></p>
{status}
<b>{measured}</b>{board_pic}{img}</section>
<section><h2>器件选型</h2><table><tr><th>器件</th><th>编号</th><th>用途</th></tr>{selection}</table></section>
<section><h2>02　准备器件</h2><p>下表按一块板统计。先核实型号和库存，再将 <a href="LCSC.csv">商城导入表</a> 中的商品编号、数量映射到立创商城 BOM 配单。<a href="BOM.csv">含位号的采购明细</a> 供装配复核。未查询实时价格、起订量或下单。</p>
<table><tr><th>立创编号</th><th>型号</th><th>件数</th><th>位号</th><th>封装</th><th>说明</th></tr>{rows}</table>
<p>另备稳压 3.3 V 电源、SWD 下载器与连接线{('、3.3 V USB 转串口' if serial else '')}。贴片器件需焊接或贴装。</p></section>
<section><h2>03　核对接线与供电</h2><p>J2 的 1 脚为稳压 3.3 V，2 脚为 GND。没有板载稳压和反接保护。断电检查方向和短路，请勿输入 5 V。J1 的 1 至 4 脚依次为目标电压参考、SWDIO、SWCLK、GND。先确认下载器参考脚方向，避免双路供电。</p>
<p>布局时 C3 至 C5 各贴近一个 VDD，C2 为 VBAT 旁路，C6 靠近 VDDA，C1 靠近电源入口，C7 接复位脚。保留连续地回路。</p>
<table><tr><th>端口</th><th>封装脚</th><th>网络</th><th>用途</th></tr>{pins}</table>{core}{serial}{oled}{memory}</section>
<section><h2>04　打开工程，验证现象</h2><p>用 STM32CubeMX 打开 <a href="ChipIdea/ChipIdea.ioc">ChipIdea.ioc</a> 检查配置。工程已含初始化代码，可直接用 Keil 5 打开
<a href="ChipIdea/MDK-ARM/ChipIdea.uvprojx">ChipIdea.uvprojx</a>，安装 STM32F1xx_DFP 与 ARM Compiler 5 后按 F7 编译。
<a href="ChipIdea/Src/main.c">应用代码</a> 在 USER CODE 区域。修改前请另存副本。</p>
<p>仅在实物接线与本图一致、供电正常时手动选择 SWD 下载。预期现象为{esc(info['behavior'])}。</p>{sensor}
<p>若连接失败，检查共地、参考电压和 SWD 顺序。若 µVision 提示找不到编译器，请确认设备包与编译器路径。也可双击 ChipIdea 文件夹内的 <code>rebuild.cmd</code>，用 Python 3.10+ 直接调用本机 Keil ARMCC 5。成功时会显示 Build OK，并更新 MDK-ARM 下的 HEX。失败后请勿使用旧 HEX。</p></section></main></html>"""


def verify_board(report,base,net):
    if (report.get("status") not in ("checked","review") or report.get("pcbDRC")!=[] or
            report.get("unrouted")!=0 or report.get("netlistVerified") is not True or
            report.get("geometryVerified") is not True or report.get("originalUnchanged") is not True):
        raise ValueError("PCB 未通过 DRC、飞线或回读核查，已停止交付")
    board=json.loads((base/"pcb-check.json").read_text(encoding="utf8"))
    if board["drc"] or board["unrouted"] or design.pcb_map(board["pads"])!=design.sch_map({"net":net}):
        raise ValueError("PCB 回读网络与最终原理图不一致")
    audit=report["layoutAudit"]
    inspection=report["screening"]
    ref=inspection["reference"]
    if (ref["status"]!="screened" or ref["regions"]!=1 or ref["bottomSignals"] or
            ref["uncovered"] or any(row["violations"] for row in ref["criticalCorridors"].values())
            or audit["topology"]!="connected" or inspection["silkscreen"]["issues"]):
        raise ValueError("PCB 回流、连通或丝印检查不通过")
    warnings=list(inspection["warnings"])
    if inspection["unbudgeted"]:
        warnings.append("请复核实际负载电流与压降预算")
    return dict(drc=0,unrouted=0,matched=True,top=inspection["routing"]["topSignalPercent"],
                lines=report["lines"],vias=report["vias"],regions=ref["regions"],
                mm=round(audit["length"]*.0254,2),image=(base/"board.png").is_file(),
                reference=ref,corners=audit["corners"],zones=report["zones"],
                warnings=warnings,productionApproved=False)


def copy_software(job,dest):
    shutil.copytree(job/"ChipIdea",dest/"ChipIdea",ignore=shutil.ignore_patterns(".mxproject","*.log","*.bak","*.uvguix.*"))
    shutil.copyfile(Path(__file__).with_name("idea_keil.py"),dest/"ChipIdea/rebuild.py")
    (dest/"ChipIdea/rebuild.cmd").write_text(
        '@echo off\npython -B "%~dp0rebuild.py"\nset status=%errorlevel%\npause\nexit /b %status%\n',encoding="ascii")
    fw=Path.home()/"STM32Cube/Repository/STM32Cube_FW_F1_V1.8.7"
    for rel in ("License.md","Package_license.md","Drivers/CMSIS/LICENSE.txt","Drivers/CMSIS/Device/ST/STM32F1xx/LICENSE.txt","Drivers/STM32F1xx_HAL_Driver/LICENSE.txt"):
        if (fw/rel).is_file():
            shutil.copyfile(fw/rel,dest/"ChipIdea"/rel)


def deliver(job,info,report,build,*,layout=None):
    pending=report.get("status")=="layout"
    base=Path(report["directory"])
    net=(base/"schematic.net").read_text(encoding="utf-8-sig")
    if pending:
        if layout is not None or not report.get("netlistVerified") or not report.get("originalUnchanged"):
            raise ValueError("底稿回读未完成")
        board=dict(drc=None,unrouted=report["unrouted"],matched=True,lines=0,vias=0,
                   warnings=["尚未布线，未完成最终 DRC 与参考地检查"],productionApproved=False,
                   image=(base/"board.png").is_file(),zones=report["zones"])
    else:
        board=verify_board(report,base,net)
    board["measuredMm"]=report["measuredMm"]
    if any(abs(a-b)>.001 for a,b in zip(board["measuredMm"],info["outline"]["mm"])):
        raise ValueError("保存后的板框尺寸与选型方案不一致")
    bom=collect(net,system_board.circuit(info["plan"]))
    if info["plan"]["display"]:
        bom.append(dict(code="C5248080",model="HS96L03W2C03",package="外接模块",
                        count=1,refs="J4 外接",note="I²C OLED 128×64，另备连接线"))
    drc=report["schematicDRC"]
    if any(item.get("type") not in ("warn","info") for item in drc):
        raise ValueError("原理图 DRC 有错误，保留工作目录供检查")
    details=["%s（%s）"%(item["rule"],"、".join(p.get("name","").split("(")[0] for p in item.get("primitives",[]))) for item in drc]
    review="原理图 DRC 需复核 "+"，".join(details) if drc else "本次原理图 DRC 无报项"
    info=dict(info,build=build,review=review,connections=report["pins"],nets=report["nets"],parts=sum(p["count"] for p in bom),
              groups=len(bom),drc=drc,board=board,stage="layout" if pending else "routed")
    if layout is not None:
        original=json.loads((layout/"checks.json").read_text(encoding="utf8"))
        info["routing"]=dict(engine="ChipPilot A*",initialUnrouted=original["board"]["unrouted"],
                             finalUnrouted=board["unrouted"],passes=len(report["attempts"]),
                             selected=report["selected"],layoutSHA256=design.digest(layout/"layout-manifest.json"))
    dest=job/"Project"
    dest.mkdir()
    shutil.copytree(Path(report["project"]).parent,dest/"ChipPilot")
    if layout is None:
        copy_software(job,dest)
    else:
        shutil.copytree(layout/"ChipIdea",dest/"ChipIdea")
    artifacts=("layout-check.json",) if pending else ("engineering.json","copper.html","routes.json","pcb-check.json")
    for name in ("schematic.net","constraints.json","placement.json",*artifacts):
        shutil.copyfile(base/name,dest/name)
    if board["image"]:
        shutil.copyfile(base/"board.png",dest/"board.png")
    preview=(base/"schematic.png").is_file()
    if preview:
        shutil.copyfile(base/"schematic.png",dest/"schematic.png")
    make_csv(dest/"LCSC.csv",["商品编号","数量"],[(p["code"],p["count"]) for p in bom])
    make_csv(dest/"BOM.csv",["商品编号","数量","位号","型号","封装","说明"],[list(p[k] for k in ("code","count","refs","model","package","note")) for p in bom])
    if layout is not None:
        for name in ("BOM.csv","LCSC.csv"):
            def rows(root):
                with (root/name).open(encoding="utf-8-sig",newline="") as f:
                    return sorted(csv.reader(f))
            if rows(layout)!=rows(dest):
                raise ValueError("布线前后的采购清单不一致")
            shutil.copyfile(layout/name,dest/name)
    (dest/"checks.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")
    (dest/"START.html").write_text(guide(info,bom,preview),encoding="utf8")
    if pending:
        design.store(dest/"layout-manifest.json",layout_files(dest))
    archive=job/"ChipIdea.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for path in sorted(dest.rglob("*")):
            if path.is_file():
                z.write(path,"ChipIdea-Project/"+path.relative_to(dest).as_posix())
    with zipfile.ZipFile(archive) as z:
        if z.testzip():
            raise ValueError("压缩包校验失败")
    return dict(info,directory=str(dest),project=str(dest/"ChipPilot/ChipPilot.eprj3"),preview=preview)


def layout_files(directory):
    """Digest the complete generated layout, excluding the inventory itself."""
    files={}
    for base,dirs,names in os.walk(directory):
        for path in [Path(base)]+[Path(base)/name for name in dirs+names]:
            if path.is_symlink() or getattr(path.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("底稿目录不能包含链接")
        for name in names:
            f=Path(base)/name
            rel=f.relative_to(directory).as_posix()
            if rel!="layout-manifest.json":
                files[rel]=design.digest(f)
    return files


def load_layout(directory,expected_digest=None):
    manifest=directory/"layout-manifest.json"
    if not manifest.is_file():
        raise ValueError("请选择 v1.2 的未布线底稿，不能覆盖已布线工程")
    files=layout_files(directory)
    if ((expected_digest is not None and design.digest(manifest)!=expected_digest) or
            files!=json.loads(manifest.read_text(encoding="utf8"))):
        raise ValueError("底稿内容已改变。请从原底稿 ZIP 重新解压或重新生成，原文件未覆盖")
    required={"checks.json","placement.json","ChipPilot/ChipPilot.eprj3","schematic.net",
              "ChipIdea/ChipIdea.ioc","ChipIdea/MDK-ARM/ChipIdea.uvprojx","ChipIdea/Src/main.c",
              "BOM.csv","LCSC.csv","layout-check.json"}
    if not required.issubset(files):
        raise ValueError("底稿缺少必要的图纸、代码或采购清单")
    def get(name):
        return json.loads((directory/name).read_text(encoding="utf8"))
    saved=get("checks.json")
    if saved.get("stage")!="layout":
        raise ValueError("需要未布线的原始底稿")
    plan=saved["plan"]
    info=compose.describe(plan)
    net=(directory/"schematic.net").read_text(encoding="utf-8-sig")
    collect(net,system_board.circuit(plan))
    placed=get("placement.json")
    legacy="outline" not in saved
    rules=system_board.rules(plan,legacy=legacy)
    if legacy:
        info["outline"]=dict(mode="legacy",mm=[round(v*.0254,3) for v in placed["bounds"]],bounds=placed["bounds"])
    elif saved["outline"]!=info["outline"]:
        raise ValueError("板框计算与原始底稿不一致")
    if any(placed[k]!=rules[k] for k in ("bounds","positions","rotations","decoupling")):
        raise ValueError("布局与选型方案不一致")
    design.unwired_layout(get("layout-check.json"),placed,design.sch_map({"net":net}))
    return info,placed,saved["build"]


def route_layout(directory,progress=lambda msg:None,output=OUTPUT,*,expected_digest=None):
    """Route a fresh copy of a complete layout. Never regenerate its software."""
    layout=Path(directory).absolute()
    progress("5/6　检查底稿和采购清单，准备独立布线副本")
    info,placed,compiled=load_layout(layout,expected_digest)
    output=Path(output).resolve()
    if output.is_relative_to(layout.resolve()):
        raise ValueError("输出目录不能位于底稿中")
    output.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix="Routed-",dir=output))
    stamp=design.digest(layout/"layout-manifest.json")
    try:
        rules=job/"routing.json"
        design.store(rules,system_board.rules(info["plan"],legacy=info["outline"]["mode"]=="legacy"))
        report=design.build(layout/"ChipPilot/ChipPilot.eprj3",route=True,rules=rules,output=job/"EDA",
                            idea="system",resume=placed,progress=lambda msg:progress("5/6　ChipPilot 自主布线 · "+msg))
        progress("6/6　复核焊盘网表、DRC、飞线、回流和采购清单，打包成品工程")
        load_layout(layout,stamp)
        result=deliver(job,info,report,compiled,layout=layout)
        result["layoutDirectory"]=str(layout)
        return result
    except Exception as exc:
        raise ValueError(f"{str(exc)[:350]}。布线未完成，可从底稿重新布线。记录位于 {job}") from exc


def build(data,progress=lambda msg:None,output=OUTPUT,*,auto_route=True,on_layout=None):
    if type(auto_route) is not bool:
        raise ValueError("自动布线选项应为布尔值")
    info=compose.describe(data)
    output.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix="Idea-",dir=output)).resolve()
    try:
        progress("1/6　STM32CubeMX 配置引脚、时钟与外设，生成 MDK5 工程")
        d=job/"ChipIdea"
        idea_tools.generate_cube(d,data)
        idea_tools.check_cube(d,data)
        progress("2/6　写入应用程序，调用 Keil ARMCC 5 编译、链接")
        compiled=idea_tools.build_keil(d)
        source=job/"circuit.json"
        source.write_text(json.dumps(system_board.circuit(data),indent=2),encoding="utf8")
        rules=job/"routing.json"
        rules.write_text(json.dumps(system_board.rules(data),ensure_ascii=False,indent=2),encoding="utf8")
        report=design.build(source,route=True,rules=rules,output=job/"EDA",idea="system",layout_only=True,
                            progress=lambda msg:progress("3/6　原理图与 PCB 布局 · "+msg))
        progress("4/6　核对网表，生成立创采购清单和未布线底稿")
        draft=deliver(job,info,report,compiled)
    except Exception as exc:
        raise ValueError(f"{str(exc)[:410]}。工作记录位于 {job}") from exc
    if on_layout:
        on_layout(draft)
    if not auto_route:
        return draft
    return route_layout(draft["directory"],progress,output)
