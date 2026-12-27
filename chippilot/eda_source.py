"""Build a local, unwired EPRJ3 component sheet from an explicit netlist."""
from __future__ import annotations

import copy
import json
import re
import secrets
import time
import zipfile
from pathlib import Path

from .reconcile import parse_protel_netlist, _decode_netlist_bytes

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "hardware" / "ChipPilot-netlist.json"
PARTS = ROOT / "hardware" / "r1-parts.json"
NET = re.compile(r"[\w.+/-]{1,48}")
# Sheet coordinates in 10 mil. Group I2C, sensor and loopback separately.
R1 = {
    "J1":(210,190), "U2":(480,190), "R1":(660,190), "R2":(800,190),
    "C1":(980,190), "C2":(1120,190), "JP2":(210,435), "JP3":(480,435),
    "U3":(800,435), "C3":(1120,435), "J2":(210,680), "R3":(520,680), "JP1":(920,680),
}


def parse_input(path, catalog):
    if path.stat().st_size > 8*1024*1024:
        raise ValueError("网表超过 8 MiB")
    text = _decode_netlist_bytes(path.read_bytes())
    parts, pins = {}, {}
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        if not isinstance(data, dict) or not isinstance(data.get("components"), dict):
            raise ValueError("请选择含 components 的嘉立创 JSON 网表")
        items = []
        for component in data["components"].values():
            props = component["props"]
            nets = {}
            for key, pin in component["pinInfoMap"].items():
                num = str(pin.get("number", key))
                if num in nets:
                    raise ValueError("重复脚号 " + num)
                nets[num] = pin.get("net") or ""
            items.append((props["Designator"], props.get("Supplier Part"), nets))
    else:
        raw = parse_protel_netlist(text)
        if raw["conflicts"]:
            raise ValueError("一个管脚属于多个网络，请先消除冲突")
        aliases = {"HEADER4":"C7501582", "HEADER3":"C7501581", "HEADER2":"C7501580"}
        for key, lib in catalog.items():
            for attr in lib["attrs"]:
                if attr["key"] == "Manufacturer Part":
                    aliases[attr["value"].upper()] = key
        items = [(p["designator"], p["fields"].get("Supplier Part") or
                  aliases.get(p["parttype"].upper(), p["parttype"]),
                  raw["pin_index"].get(p["designator"].upper(), {})) for p in raw["components"]]
        if set(raw["pin_index"]) - {i[0].upper() for i in items}:
            raise ValueError("网表存在未定义器件")
    for ref, code, nets in items:
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,15}", ref) or ref in parts:
            raise ValueError(f"位号 {ref} 无效或重复")
        if code not in catalog:
            raise ValueError(f"{ref} 的物料 {code} 未收录，请使用已含符号与封装的 EDA 工程副本模式")
        for num, net in nets.items():
            if not re.fullmatch(r"\d{1,4}",num) or (net and not NET.fullmatch(net)):
                raise ValueError(f"不支持的引脚或网络 {ref}.{num} {net}")
        parts[ref] = code
        pins[ref] = nets
    if not 1 <= len(parts) <= 32 or not any(v for p in pins.values() for v in p.values()):
        raise ValueError("需要 1–32 个已知器件和有效网络")
    return parts, pins


def _uid():
    return secrets.token_hex(8)


def _stream(rows):
    def dump(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",",":"), allow_nan=False)
    return "".join(dump(h)+"||"+dump(t)+"|\n" for h,t in rows)


def complete_text_style(folder):
    """4.1.128 omits the required strikeout flag on newly created canvas text."""
    for sheet in folder.rglob("*.esch2"):
        records = sheet.read_bytes().splitlines(keepends=True)
        changed = False
        for i, row in enumerate(records):
            head, sep, body = row.partition(b"||")
            if not sep or json.loads(head).get("type") != "TEXT":
                continue
            content = body.rstrip(b"|\r\n")
            if "strikeout" not in json.loads(content):
                end = content.rindex(b"}")
                records[i] = head + sep + body[:end] + b',"strikeout":false' + body[end:]
                changed = True
        if changed:
            sheet.write_bytes(b"".join(records))


def generate(path, folder, *, idea=False):
    lib = json.loads(PARTS.read_text(encoding="utf8"))
    if idea:
        from .idea_board import load_library
        positions=load_library(lib,extended=idea=="system")
    parts, pins = parse_input(path, lib["catalog"])
    page, sch, pcb = lib["page"], lib["sch"], lib["pcb"]
    is_r1 = set(parts) == set(R1)
    for i,(ref,code) in enumerate(parts.items()):
        symbol = copy.deepcopy(lib["catalog"][code])
        x,y = positions[ref] if idea else R1[ref] if is_r1 else (250+(i%3)*470,250+(i//3)*450)
        parent = _uid()
        prim = symbol["component"]
        prim.update(x=x,y=y,zIndex=i)
        page.append([dict(type="COMPONENT",ticket=len(page)+10,id=parent),prim])
        for attr in symbol["attrs"]:
            attr["parentId"]=parent
            if attr["key"]=="Designator":
                attr["value"]=ref
            if attr["key"]=="Unique ID":
                attr["value"]=f"gge{i+1}"
            for name, delta in (("x",x),("y",y)):
                if attr.get(name) is not None:
                    attr[name]+=delta
            page.append([dict(type="ATTR",ticket=len(page)+10,id=_uid()),attr])
        # Preserve explicit NC markers on the two unused AHT20 library pins.
        if idea or code=="C2757850":
            for num, suffix, dx, dy in symbol.get("locations",(("1","e5",-35,-10),("6","e25",35,-10))):
                if pins[ref].get(num)=="":
                    nc = dict(x=x+dx,y=y+dy,rotation=0,color=None,fontFamily=None,fontSize=None,
                              fontWeight=None,italic=None,underline=None,strikeout=None,align="LEFT_BOTTOM",
                              value="yes",keyVisible=False,valueVisible=True,key="NO_CONNECT",fillColor=None,
                              parentId=parent+"-"+suffix,zIndex=len(page),locked=False)
                    page.append([dict(type="ATTR",ticket=len(page)+10,id=_uid()),nc])
    page[0][0]["ticket"]=len(page)+20
    return _write_project(folder,page,sch,pcb,lib["library"]),pins


def _write_project(folder,page,sch,pcb,library,imported=False):
    now = int(time.time()*1000)
    board_id = sch[1][1].get("board") or _uid()
    index = {"boards":{board_id:{"uuid":board_id,"title":"Board1","zIndex":1}},
             "panels":{}, "blockSymbols":{}, "owner":{}, "simSchematics":{}, "simulations":{}}
    for group, data, title in (("schematics",sch,"Circuit"),("sheets",page,"P1"),("pcbs",pcb,"PCB1")):
        uid = data[0][1]["uuid"] if imported else _uid()
        data[0][1].update(uuid=uid, updateTime=now, version=str(now))
        meta = data[1][1]
        meta["title"] = title
        if group == "sheets":
            meta["schematic"] = sch[0][1]["uuid"]
        else:
            meta["board"] = board_id
        item = dict(uuid=uid,updateTime=now,version=str(now),source="",title=title)
        if group == "sheets":
            item.update(schematic_uuid=meta["schematic"],zIndex=1)
        else:
            item.update(board=board_id)
        if group == "schematics":
            item["name"] = item.pop("title")
        if group == "pcbs":
            item["parent_uuid"] = ""
        index[group] = {uid:item}
    sheet = folder / "sch" / "Circuit"
    sheet.mkdir(parents=True)
    (folder/"pcb").mkdir()
    project=folder/(folder.name+".eprj3")
    project.write_text(json.dumps({"title":folder.name,"profile":index},indent=2), encoding="utf8")
    (sheet/"P1.esch2").write_text(_stream(page + library),encoding="utf8",newline="\n")
    (sheet/"Circuit.ecfg").write_text(_stream(sch),encoding="utf8",newline="\n")
    (folder/"pcb/PCB1.epcb2").write_text(_stream(pcb),encoding="utf8",newline="\n")
    return project



def archive_parts(source):
    """Translate a single-board V3 archive into an independent EPRJ3 project.

    Only design record streams are read. ZIP entry names are never extracted.
    """
    docs = {}
    library = []
    with zipfile.ZipFile(source) as archive:
        entries = [e for e in archive.infolist() if e.filename.lower().endswith(".epru")]
        if len(entries)!=1 or entries[0].file_size > 32*1024*1024:
            raise ValueError("需要单个 32 MiB 以内的 V3 .epru 设计流")
        target = None
        for line in archive.read(entries[0]).decode("utf-8-sig").splitlines():
            if not line.strip():
                continue
            h,t = map(json.loads,line.removesuffix("|").split("||",1))
            if h["type"]=="DOCHEAD":
                kind=t["docType"]
                if kind in ("DEVICE","SYMBOL","FOOTPRINT"):
                    target=library
                elif kind in ("BOARD","SCH_PAGE","SCH","PCB"):
                    if kind in docs:
                        raise ValueError("暂限单板、单图页、单 PCB 工程")
                    target=docs[kind]=[]
                elif kind in ("CONFIG","PANEL"):
                    target=None
                elif kind=="BLOB":
                    raise ValueError("归档含 BLOB 附件，不能无损转为独立工程。请在嘉立创中打开原件，另存为本地 .eprj3 后选择新工程，保留同级 sch 和 pcb 文件夹。")
                else:
                    raise ValueError("不支持的归档文档 "+kind)
            if target is not None:
                target.append([h,t])
    if not all(k in docs for k in ("SCH_PAGE","SCH","PCB","BOARD")):
        raise ValueError("归档缺少完整原理图或 PCB 文档")
    return docs,library


def unpack_archive(source,folder):
    docs,library=archive_parts(source)
    return _write_project(folder,docs["SCH_PAGE"],docs["SCH"],docs["PCB"],library,True)
