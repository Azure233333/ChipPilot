await openDoc(pages[0]);
const wire = eda.sch_PrimitiveWire, component = eda.sch_PrimitiveComponent;
const existing = await wire.getAll();
const symbols = await component.getAll();
if (cfg.pins) {
    if (existing.length || symbols.length !== Object.keys(cfg.pins).length)
        throw Error("新图页与器件清单不符，停止绘制");
    const lines = [], contacts = new Map();
    for (const c of symbols) {
        const ref = c.getState_Designator(), map = cfg.pins[ref];
        if (!map) throw Error("未匹配位号 " + ref);
        const pins = await component.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
        const known = new Set();
        for (const pin of pins) {
            const number = String(pin.getState_PinNumber());
            known.add(number);
            const net = map[number];
            if (!net) continue;
            const x = pin.getState_X(), y = pin.getState_Y();
            const rot = (pin.getState_Rotation()+360)%360;
            const [dx,dy] = {0:[100,0],90:[0,45],180:[-100,0],270:[0,-45]}[rot];
            contacts.set(ref+"."+number, {x,y,dx,dy,net});
        }
        for (const k of Object.keys(map))
            if (!known.has(k)) throw Error(ref+" 符号没有引脚 "+k);
    }
    // Connect aligned groups explicitly; separated blocks use named nets.
    function pair(a,b,join) {
        const p=contacts.get(a), q=contacts.get(b);
        if (!p || !q || p.net!==q.net) return;
        lines.push([[p.x,p.y,...join(p,q),q.x,q.y],p.net]);
        contacts.delete(a);
        contacts.delete(b);
    }
    if (cfg.r1) {
        pair("R3.2","JP1.2",()=>[]);
        pair("J2.1","R3.1",(p,q)=>[p.x-50,p.y,p.x-50,p.y+40,q.x-50,p.y+40,q.x-50,q.y]);
        for (const [a,b,offset] of [["C1.1","C2.1",40],["C1.2","C2.2",-40],["R1.1","R2.1",40]])
            pair(a,b,(p,q)=>[p.x,p.y+offset,q.x,q.y+offset]);
    }
    for (const p of contacts.values()) lines.push([[p.x,p.y,p.x+p.dx,p.y+p.dy],p.net]);
    for (const [line,net] of lines) {
        if (!await wire.create(line,net)) throw Error("绘制网络失败 "+net);
    }
    if (cfg.idea==="system") {
        const labels=[[55,48,"01   STM32F103   /   SWD"],[500,48,"02   POWER & DATA"],[850,48,"03   BOOT & RESET"],
          [55,450,"04   VDD BYPASS"],[680,607,"05   VDDA"],[225,571,"10 uF"],[825,701,"10 uF"]];
                  if(cfg.pins.J5) labels.push([1250,48,"06   GPIO   /   PA4-PA7   +   PB12-PB15"]);
if(cfg.pins.LED1) labels.push([1340,48,"OUTPUTS    /    INDEPENDENT CHANNELS"]);
        if(cfg.pins.R1)labels.push([55,770,"06   I2C1    /   100 kHz"]);
        if(cfg.pins.U2)labels.push([55,940,"AHT20    /    0x38"]);
        if(cfg.pins.U3)labels.push([390,966,"EEPROM    /    0x50"]);
        if(cfg.pins.J4)labels.push([1030,966,"OLED    /    0x3C"]);
        if(cfg.pins.SW1)labels.push([55,1180,"07    KEY    /    ACTIVE LOW"]);
        for(const [x,y,label] of labels)
            await eda.sch_PrimitiveText.create(x,-y,label,0,"#245C85","Arial",14,true,false,false,1);
    }
    if (cfg.idea===true) {
        const sections=[[55,48,"01    STM32F103C8T6    /    HSI 8 MHz"],[510,48,"02    3V3 IN    /    SWD"+(cfg.pins.J3?"    /    UART":"")],[855,48,"03    BOOT    /    RESET"],
            [55,450,"04    INPUT CAP    /    VDD DECOUPLING"],[55,605,"05    STATUS LED"],[680,605,"06    VDDA FILTER"]];
        sections.push([225,571,"10 uF"],[825,701,"10 uF"]);
        if(cfg.pins.U2)sections.push([55,772,"07    AHT20    /    I2C1    /    3V3"]);
        if(cfg.pins.SW1)sections.push([55,772,"07    USER KEY    /    ACTIVE LOW"]);
        for (const [x,y,label] of sections)
            await eda.sch_PrimitiveText.create(x,-y,label,0,"#245C85","Arial",14,true,false,false,1);
    }
    if (cfg.r1) {
        for (const [y,label] of [[-72,"01   I2C  /  DISPLAY & PULL-UPS"],[-324,"02   SENSOR  /  ISOLATION"],[-572,"03   LOOPBACK  /  PB0 - R3 - JP1"]])
            await eda.sch_PrimitiveText.create(92,y,label,0,"#245C85","Arial",14,true,false,false,1);
    }
}
if (cfg.rename) {
    const [from,to] = cfg.rename;
    const all = await wire.getAll();
    const targets = all.filter(w=>w.getState_Net()===from);
    if (!targets.length || all.some(w=>w.getState_Net()===to)) throw Error("网络不存在或新名称已占用");
    // Each edit can regroup the remaining segments. Refresh handles before continuing.
    for (let i=0; i<targets.length+2; i++) {
        const next=(await wire.getAll()).find(w=>w.getState_Net()===from);
        if (!next) break;
        if (!await wire.modify(next.getState_PrimitiveId(),{net:to})) throw Error("网络改名失败");
        await new Promise(resolve=>eda.sys_Timer.setTimeoutTimer("cp-rename-"+i, 200, resolve));
    }
}

if (cfg.moves) {
    for (const m of cfg.moves) {
        const c=symbols.find(s=>s.getState_Designator().toUpperCase()===m.ref);
        const pins=await component.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
        const pos=n=>pins.find(p=>String(p.getState_PinNumber())===n);
        const a=pos(m.fromPin), b=pos(m.toPin);
        if (!a || !b) throw Error("无法确认主控符号引脚");
        const x=a.getState_X(),y=a.getState_Y(), nx=b.getState_X(),ny=b.getState_Y();
        const matches=(await wire.getAll()).filter(w=>{
            const l=w.getState_Line();
            return w.getState_Net()===m.net && l.length===4 &&
                ((l[0]===x && l[1]===y) || (l[2]===x && l[3]===y));
        });
        if(matches.length!==1) throw Error(m.net+" 仅支持独立的单段网络引线，复杂分支请人工复核");
        const [dx,dy]={0:[100,0],90:[0,45],180:[-100,0],270:[0,-45]}[(b.getState_Rotation()+360)%360];
        if (!await wire.delete(matches[0].getState_PrimitiveId())) throw Error("无法移除旧引线");
        if (!await wire.create([nx,ny,nx+dx,ny+dy],m.net)) throw Error("无法建立新引线");
    }
}
if ((cfg.pins || cfg.rename || cfg.moves) && !await eda.sch_Document.save()) throw Error("原理图保存失败");
return await schematic();
