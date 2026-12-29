"""Generate a new sheet from a closed, local set of real devices and their pin IDs."""
import json
import copy
from .idea import ROOT, BUTTONS, SENSORS, pins, validate

CODES = {"U1":"C8734","U2":"C2757850","U3":"C615210","J1":"C7501582","J2":"C7501580","R1":"C17673",
         "R5":"C17513","C1":"C15850","C3":"C49678","LED1":"C94868","SW1":"C49234124"}
POSITIONS = {"U1":(240,245),"J2":(650,140),"J1":(650,245),"J3":(650,355),
             "R3":(975,140),"R4":(975,245),"C7":(975,355),
             "C1":(210,540),"C3":(510,540),"C4":(810,540),"C5":(1110,540),
             "C6":(1110,670),"C2":(810,670),"R5":(210,670),"LED1":(510,670),
             "U2":(210,855),"R1":(510,855),"R2":(810,855),"C8":(1110,855),
             "R6":(210,855),"SW1":(510,855)}


def circuit(data):
    d=validate(data)
    comp={}
    def add(ref, device, *nets, mapping=None):
        mapping=mapping or {str(i):v for i,v in enumerate(nets,1)}
        comp[ref]={"props":{"Designator":ref,"Supplier Part":CODES[device]},
                   "pinInfoMap":{k:{"net":v} for k,v in mapping.items()}}
    cpu={str(i):"" for i in range(1,49)}
    for n in (1,9,24,36,48):
        cpu[str(n)]="3V3"
    for n in (8,23,35,47):
        cpu[str(n)]="GND"
    cpu.update({"7":"NRST","44":"BOOT0"})
    for p in pins(d):
        k=str(p["number"])
        if cpu[k]:
            raise ValueError("重复引脚 "+k)
        cpu[k]=p["net"]
    add("U1","U1",mapping=cpu)
    add("J1","J1","3V3","SWDIO","SWCLK","GND")
    add("J2","J2","3V3","GND")
    add("R3","R1","BOOT0","GND")
    add("R4","R1","3V3","NRST")
    add("C7","C3","NRST","GND")
    for i in range(1,7):
        add("C"+str(i),"C1" if i<=2 else "C3","3V3","GND")
    add("R5","R5","LED_RUN","LED_A")
    add("LED1","LED1","GND","LED_A")
    if d["uart"]:
        add("J3","J1","3V3","USART1_TX","USART1_RX","GND")
    if d["mode"] in BUTTONS:
        add("SW1","SW1","KEY1","GND")
        add("R6","R1","3V3","KEY1")
    if d["mode"] in SENSORS:
        add("U2","U2","","3V3","I2C1_SCL","I2C1_SDA","GND","")
        add("R1","R1","3V3","I2C1_SCL")
        add("R2","R1","3V3","I2C1_SDA")
        add("C8","C3","3V3","GND")
    return {"components":comp}


def load_library(lib, *, extended=False):
    source=ROOT/"examples/design-demo-complex/EDA/DeepLoop/sch/Circuit/P1.esch2"
    library, sheet=[],[]
    target=library
    for line in source.read_text(encoding="utf8").splitlines():
        if not line.strip() or line.endswith("|||"):
            continue
        h,b=map(json.loads,line.removesuffix("|").split("||",1))
        if h["type"]=="DOCHEAD" and b["docType"]=="SCH_PAGE":
            target=sheet
        target.append([h,b])
    catalog={}
    for h,b in sheet:
        if h["type"]!="COMPONENT":
            continue
        attrs=[v for a,v in sheet if a["type"]=="ATTR" and v.get("parentId")==h["id"]]
        props={e["key"]:e["value"] for e in attrs}
        code=CODES.get(props.get("Designator"))
        if not code:
            continue
        # Two old library entries used non-retail part numbers. Create local
        # device variants, keeping the symbol and land pattern for review.
        if code in ("C15850","C94868"):
            from .eda_source import _uid
            mpn,brand=("CL21A106KAYNNNE","Samsung") if code=="C15850" else ("LTST-C170KRKT","LITEON")
            fields={"LCSC Part Name":mpn,"Manufacturer Part":mpn,"Manufacturer":brand,
                    "Supplier Part":code,"Supplier Footprint":"0805","Name":"={Manufacturer Part}"}
            uid=_uid()
            for j,(head,doc) in enumerate(library):
                if head["type"]=="DOCHEAD" and doc["uuid"]==props["Device"]:
                    meta=library[j+1][1]
                    doc["uuid"]=uid
                    meta.update(source="",title=mpn)
                    meta["attributes"].update(fields)
                    break
            else:
                raise ValueError("缺少器件文档 "+code)
            for a in attrs:
                if a["key"]=="Device":
                    a["value"]=uid
                if a["key"] in fields:
                    a["value"]=None
        for a in attrs:
            for axis in ("x","y"):
                if a.get(axis) is not None:
                    a[axis]-=b[axis]
            if a["key"]=="Name" and code in ("C15850","C2757850"):
                a.update(value=None if code=="C15850" else "AHT20",valueVisible=True,
                         x=15 if code=="C15850" else -25,y=-12 if code=="C15850" else -32)
            if code=="C94868" and a["key"]=="Designator":
                a.update(x=-12,y=22)
        labels={v["parentId"]:str(v["value"]) for a,v in library if a["type"]=="ATTR"
                and v.get("key")=="Pin Number" and v.get("partId")==b["partId"]}
        locations=[(labels[a["id"]],a["id"],v["x"],v["y"]) for a,v in library
                   if a["type"]=="PIN" and v.get("partId")==b["partId"] and a["id"] in labels]
        catalog[code]={"component":b,"attrs":attrs,"locations":locations}
    if extended:
        for src,code,mpn in (("C94868","C125090","LTST-C170GKT"),("C8734","C8304","STM32F103CBT6")):
            variant=copy.deepcopy(catalog[src])
            attrs=variant["attrs"]
            device=next(a for a in attrs if a["key"]=="Device")
            start=next(j for j,(h,v) in enumerate(library) if h["type"]=="DOCHEAD" and v["uuid"]==device["value"])
            end=next((k for k in range(start+1,len(library)) if library[k][0]["type"]=="DOCHEAD"),len(library))
            docs=copy.deepcopy(library[start:end])
            uid=_uid()
            docs[0][1]["uuid"]=uid
            docs[1][1].update(title=mpn,source="")
            fields={"Supplier Part":code,"Manufacturer Part":mpn,"LCSC Part Name":mpn,"Datasheet":"","Description":""}
            docs[1][1]["attributes"].update(fields)
            device["value"]=uid
            for a in attrs:
                if a["key"] in fields:
                    a["value"]=fields[a["key"]]
            library.extend(docs)
            catalog[code]=variant
    lib.update(catalog=catalog,library=library)
    if extended:
        layout={**POSITIONS,"U3":(520,1060),"C9":(815,1060),"J4":(1150,1060),
                "J5":(1390,170),"J6":(1390,340),
                "R6":(210,1260),"SW1":(510,1260)}
        for i in range(4):
            layout["R"+str(i+7)]=(1460,220+i*220)
            layout["LED"+str(i+1)]=(1760,220+i*220)
        return {key:(x,-y) for key,(x,y) in layout.items()}
    return {key:(x,-y) for key,(x,y) in POSITIONS.items()}
