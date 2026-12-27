await openDoc(pages[0]);
const result = {sch:await schematic()};
if (cfg.board) {
    await openDoc(board.pcb);
    const drc = await eda.pcb_Drc.check(true,false,true);
    const rat = await eda.pcb_Document.getRatlines();
    if (!Array.isArray(drc) || !Number.isInteger(rat?.total) || rat.total < 0)
        throw Error("PCB 规则检查或飞线数据缺失");
    const lines = await eda.pcb_PrimitiveLine.getAll();
    const vias = await eda.pcb_PrimitiveVia.getAll();
    const pads=[], padGeometry=[];
    const C=eda.pcb_PrimitiveComponent;
    for (const c of await C.getAll()) {
        for (const p of await C.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) {
            const row=JSON.parse(JSON.stringify(p));
            pads.push([c.getState_Designator(),String(row.padNumber),row.net]);
            padGeometry.push({ref:c.getState_Designator(),pin:String(row.padNumber),net:row.net,
                x:row.x,y:-row.y,layer:row.layer,shape:row.pad,rotation:row.rotation});
        }
    }
    const raw = primitive => JSON.parse(JSON.stringify(primitive));
    const tracks=lines.map(raw).map(l=>[l.net,l.layer,l.startX,-l.startY,l.endX,-l.endY,l.lineWidth]);
    const drills=vias.map(raw).map(v=>[v.net,v.x,-v.y,v.holeDiameter,v.diameter]);
    const copperFills=(await eda.pcb_PrimitiveFill.getAll()).map(raw).map(f=>{
        const pts=f.complexPolygon?.polygon;
        if (f.fillMode!==0 || Math.abs(f.lineWidth-0.2)>1e-6 || !Array.isArray(pts))
            throw Error("接点填充类型异常");
        const xy=pts.filter(v=>v!=="L");
        if (xy[0]===xy[xy.length-2] && xy[1]===xy[xy.length-1]) xy.length-=2;
        if (![6,12].includes(xy.length) || !xy.every(Number.isFinite))
            throw Error("接点倒角或泪滴轮廓异常");
        return [f.net,f.layer,Array.from({length:xy.length/2},(_,i)=>[xy[2*i],-xy[2*i+1]])];
    });
    const bevels=copperFills.filter(row=>row[2].length===3);
    const teardrops=copperFills.filter(row=>row[2].length===6);
    const attrs=(await eda.pcb_PrimitiveAttribute.getAll()).map(raw);
    const silk=attrs.filter(a=>a.valueVisible && a.key==="Designator" && [3,4].includes(a.layer))
         .map(a=>[a.value,a.x,-a.y,a.fontSize,a.rotation,a.alignMode,a.layer]);
    const pours=(await eda.pcb_PrimitivePour.getAll()).map(raw);
    const fill=(await eda.pcb_PrimitivePoured.getAll()).map(raw);
    const planes=pours.map(p=>({net:p.net,layer:p.layer,style:p.pourFillMethod,outline:p.complexPolygon,
        regions:fill.filter(f=>f.pourPrimitiveId===p.primitiveId)
                    .flatMap(f=>f.pourFills.filter(t=>t.fill).map(t=>t.path.complexPolygon))}));
    result.pcb={pads,teardrops,bevels,padGeometry,drc,tracks,drills,silk,planes,unrouted:rat.total,lines:lines.length,vias:vias.length,
        lineNets:[...new Set(lines.map(v=>v.getState_Net()))]};
}
return result;
