"""One hardware graph drives netlist, BOM validation, placement and routing."""
from . import compose, outline

def circuit(data):
    d=compose.validate(data)
    comp={}
    def add(ref,code,*nets,mapping=None):
        mapping=mapping or {str(i):v for i,v in enumerate(nets,1)}
        comp[ref]={"props":{"Designator":ref,"Supplier Part":code},"pinInfoMap":{k:{"net":v} for k,v in mapping.items()}}
    cpu={str(i):"" for i in range(1,49)}
    for n in (1,9,24,36,48):
        cpu[str(n)]="3V3"
    for n in (8,23,35,47):
        cpu[str(n)]="GND"
    cpu.update({"7":"NRST","44":"BOOT0"})
    for p in compose.pins(d):
        k=str(p["number"])
        if cpu[k]:
            raise ValueError("重复引脚 "+k)
        cpu[k]=p["net"]
    add("U1",d["mcu"],mapping=cpu)
    add("J1","C7501582","3V3","SWDIO","SWCLK","GND")
    add("J2","C7501580","3V3","GND")
    if d.get("profile")=="core":
        for ref,ports in compose.BREAKOUT.items():
            add(ref,"C7501582",*("EXT_"+p for p in ports))
    add("R3","C17673","BOOT0","GND")
    add("R4","C17673","3V3","NRST")
    add("C7","C49678","NRST","GND")
    for i in range(1,7):
        add("C"+str(i),"C15850" if i<=2 else "C49678","3V3","GND")
    if d["uart"]:
        add("J3","C7501582","3V3","USART1_TX","USART1_RX","GND")
    if d["key"]:
        add("SW1","C49234124","KEY1","GND")
        add("R6","C17673","3V3","KEY1")
    if compose.i2c(d):
        add("R1","C17673","3V3","I2C1_SCL")
        add("R2","C17673","3V3","I2C1_SDA")
    if d["sensor"]:
        add("U2","C2757850","","3V3","I2C1_SCL","I2C1_SDA","GND","")
        add("C8","C49678","3V3","GND")
    if d["memory"]:
        add("U3","C615210","GND","GND","GND","GND","I2C1_SDA","I2C1_SCL","GND","3V3")
        add("C9","C49678","3V3","GND")
    if d["display"]:
        add("J4","C7501582","GND","3V3","I2C1_SCL","I2C1_SDA")
    for i,l in enumerate(d["lights"],1):
        add("R"+str(i+6),"C17513",f"LIGHT{i}",f"ANODE{i}")
        add(f"LED{i}",compose.COLORS[l["color"]][0],"GND",f"ANODE{i}")
    return {"components":comp}


def dimensions(data):
    return rules(data,details=True)


def rules(d,variant=0,*,details=False,legacy=False):
    # Coordinates are generated relative to the controller. Leave the left
    # channel for I2C, east for output banks, north for debug & serial.
    refs=circuit(d)["components"]
    wide=d["memory"] or d["display"]
    cx=1510 if wide else 1130 if d["sensor"] else 760
    cy=930
    positions={}
    rotations={}
    zones={}
    def put(group,r,x,y,a=0):
        if r in refs:
            positions[r]=[cx+x,cy+y]
            rotations[r]=a
            zones.setdefault(group,[]).append(r)
    core="主控与去耦"
    put(core,"U1",0,0)
    put(core,"C3",310,-125,0)
    put(core,"C4",-110,-310,90)
    put(core,"C5",-315,130,180)
    put(core,"C6",120,300,0)
    put(core,"C2",-220,275,180)
    put(core,"R3",-470,155,270)
    put(core,"R4",-75,500,180)
    put(core,"C7",-60,300,180)
    for r,x,y,a in [("J1",-320,-760,180),("J3",100 if "J6" in refs else 285,-760,180)]:
        put("下载与串口",r,x,y,a)
    put("GPIO 扩展","J5",625,75,90)
    put("GPIO 扩展","J6",390,-550,180)
    put("电源输入","J2",260,690)
    put("电源输入","C1",245,550)
    put("用户输入","SW1",700,-335)
    put("用户输入","R6",490,-310,270)
    dense=len(d["lights"])>=4
    for i in range(1,len(d["lights"])+1):
        y=(-60+(i-1)*115 if dense else 15+(i-1)*150)
        y+=variant*10
        put("独立指示灯","R"+str(i+6),530 if dense else 490,y)
        put("独立指示灯","LED"+str(i),760 if dense else 720,y,180)
    put("共享总线","R1",-540,-225,270)
    put("共享总线","R2",-645,215,90)
    put("环境采集","U2",-905,0,90)
    put("环境采集","C8",-910,-175,0)
    put("非易失存储","U3",-1050,-440,180)
    put("非易失存储","C9",-815,-375)
    put("屏幕接口","J4",-1280,10,270)
    if legacy:
        bounds=[cx+(790 if "J5" in refs else 1060 if dense else 990),cy+845]
    else:
        if "J5" in refs:
            # Bring the debug and expansion headers towards the MCU while
            # leaving a separate north channel for an optional serial port.
            if "J3" not in refs:
                positions["J1"]=[cx-320,cy-620]
                positions["J6"]=[cx+270,cy-470]
            positions["J5"]=[cx+530,cy+75]
        size=outline.fit(d,positions,rotations)
        if details:
            return size
        bounds=size["bounds"]
    dec={"C1":"J2.1","C2":"U1.1","C3":"U1.24","C4":"U1.36","C5":"U1.48","C6":"U1.9",
         "C8":"U2.2","C9":"U3.8"}
    classes={k:{"width":6,"branch":6,"gap":6} for k in ("signal","bus","clock","sensitive","highSpeed")}
    classes.update(power=dict(width=20,branch=12,gap=6),ground=dict(width=18,branch=12,gap=6))
    nets={"3V3":{"root":"J2.1","trunkEnd":"U1.9"},
          "SWCLK":{"class":"clock","maxVias":0,"maxLength":1350},
          "SWDIO":{"class":"highSpeed","maxVias":0}}
    if len(d["lights"])>=3:
        for i in range(1,len(d["lights"])+1):
            nets[f"LIGHT{i}"]={"priority":5-i}
    nets["BOOT0"]={"class":"bus","priority":0}
    if d["key"]:
        nets["KEY1"]={"priority":0}
    if compose.i2c(d):
        nets.update(I2C1_SCL={"priority":1,"root":"U1.42","trunkEnd":"U2.3" if d["sensor"] else "R1.2"},
                    I2C1_SDA={"priority":2,"root":"U1.43","trunkEnd":"U2.4" if d["sensor"] else "R2.2"})
    return dict(positions=positions,rotations=rotations,zones=zones,decoupling={k:v for k,v in dec.items() if k in refs},
                bounds=bounds,criticalRefs=["U1"],nets=nets,classes=classes,passes=3,
                reference="GND",groundMode="drops",gap=6,referenceOnly=True,strictSignals=True,antipadClearance=20,
                order=["ground","clock","highSpeed","pair","sensitive","power","bus","signal"])

