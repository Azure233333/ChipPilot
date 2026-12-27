await openDoc(board.pcb);
const L=eda.pcb_PrimitiveLine, V=eda.pcb_PrimitiveVia;
if ((await L.getAll()).length || (await V.getAll()).length) throw Error("PCB 中已存在走线或过孔");
for (const [net,x,y,hole,diameter] of cfg.vias) {
    if (!await V.create(net,x,-y,hole,diameter)) throw Error("过孔写入失败 "+net);
}
for (const [net,layer,x1,y1,x2,y2,width] of cfg.lines) {
    if (!await L.create(net,layer,x1,-y1,x2,-y2,width)) throw Error("线段写入失败 "+net);
}
// Same-net, same-layer solid copper bevels at tee and cross junctions.
const F=eda.pcb_PrimitiveFill;
if ((await F.getAll()).length) throw Error("布局副本含未规划的填充");
for (const [net,layer,pts] of [...cfg.bevels,...cfg.teardrops]) {
    const [x,y]=pts[0];
    const path=[x,-y,"L",...pts.slice(1).flatMap(([a,b])=>[a,-b]),x,-y];
    const polygon=eda.pcb_MathPolygon.createPolygon(path);
    if (!await F.create(layer,polygon,net,0,0.2,false)) throw Error("接点倒角或泪滴写入失败 "+net);
}
if (cfg.reference) {
    const [w,h]=cfg.bounds, e=cfg.edge+6;
    const polygon=eda.pcb_MathPolygon.createPolygon([e,-e,"L",w-e,-e,w-e,-h+e,e,-h+e,e,-e]);
    const p=await eda.pcb_PrimitivePour.create(cfg.reference,2,polygon,"solid",false,"CP_REFERENCE",0,10,false);
    if (!p) throw Error("底层参考铜区写入失败");
    await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
    await new Promise(resolve=>eda.sys_Timer.setTimeoutTimer("cp-plane",1200,resolve));
}
if (!await eda.pcb_Document.save()) throw Error("PCB 走线保存失败");
return {lines:(await L.getAll()).length,vias:(await V.getAll()).length};
