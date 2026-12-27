await openDoc(board.pcb);
const C=eda.pcb_PrimitiveComponent;
const cs=await C.getAll();
if (!cs.length || cs.length!==Object.keys(cfg.positions).length)
    throw Error("封装测量结果与布局不一致");
const bounds = cfg.bounds;
const box = eda.pcb_MathPolygon.createPolygon([0,0,"L",bounds[0],0,bounds[0],-bounds[1],0,-bounds[1],0,0]);
if (!await eda.pcb_PrimitivePolyline.create("",11,box,10,false)) throw Error("板框创建失败");
for (const c of cs) {
    const target = cfg.positions[c.getState_Designator()];
    if (!target) throw Error("未分配位置 "+c.getState_Designator());
    const rotation=cfg.rotations[c.getState_Designator()] || 0;
    const change={x:target[0],y:-target[1]};
    if (rotation) change.rotation=(c.getState_Rotation()+rotation)%360;
    if (!await C.modify(c.getState_PrimitiveId(),change))
        throw Error("元件定位失败 "+c.getState_Designator());
}
const pads = [];
for (const c of await C.getAll()) {
    const ref = c.getState_Designator();
    const [x,y] = cfg.positions[ref];
    if (Math.abs(x-c.getState_X())>.5 || Math.abs(y+c.getState_Y())>.5)
        throw Error("坐标回读不符 "+ref);
    for (const p of await C.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) {
        const t=JSON.parse(JSON.stringify(p));
        pads.push({ref,pin:String(t.padNumber), x:t.x,y:-t.y,net:t.net,layer:t.layer,
                   shape:t.pad,rotation:t.rotation});
    }
}
// Keep designators horizontal. Try anchors around the footprint's pad envelope.
const texts=eda.pcb_PrimitiveAttribute;
const labels=(await texts.getAll()).map(a=>JSON.parse(JSON.stringify(a)))
    .filter(a=>a.key==="Designator" && a.valueVisible && a.layer===3);
const padRects=pads.filter(p=>p.layer!==2).map(p=>{
    const swap=Math.abs(Math.round(p.rotation/90))%2;
    const w=p.shape[1+swap]/2,h=p.shape[2-swap]/2;
    return [p.x-w,p.y-h,p.x+w,p.y+h,p.ref];
});
const occupied=padRects.slice();
const gap=9;
const overlaps=(a,b)=>!(a[2]+gap<=b[0] || a[0]>=b[2]+gap || a[3]+gap<=b[1] || a[1]>=b[3]+gap);
for (const a of labels.sort((a,b)=>a.value.localeCompare(b.value))) {
    const rects=padRects.filter(r=>r[4]===a.value);
    if (!rects.length) continue;
    const left=Math.min(...rects.map(r=>r[0])),top=Math.min(...rects.map(r=>r[1]));
    const right=Math.max(...rects.map(r=>r[2])), bottom=Math.max(...rects.map(r=>r[3]));
    const w=Math.ceil(a.value.length*35+6),h=48;
    const anchors=[];
    if (cfg.silk?.[a.value]) anchors.push(cfg.silk[a.value]);
    const snap=t=>Math.round(t/5)*5;
    for (const offset of [28,55,85,125]) {
        anchors.push([snap(left-8),snap(top-offset)],[snap(left-8),snap(bottom+offset+h)],
                     [snap(left-offset-w),snap((top+bottom+h)/2)],[snap(right+offset),snap((top+bottom+h)/2)]);
    }
    const at=anchors.find(([x,y])=>x>=25 && y-h>=25 && x+w<=bounds[0]-25 && y<=bounds[1]-25 &&
        !occupied.some(r=>overlaps([x,y-h,x+w,y],r)));
    if (!at) throw Error("找不到清晰的丝印位置 "+a.value);
    const [x,y]=at;
    if (!await texts.modify(a.primitiveId,{x,y:-y,fontSize:40,rotation:0,alignMode:3}))
        throw Error("位号丝印定位失败 "+a.value);
    occupied.push([x,y-h,x+w,y]);
}
if (!await eda.pcb_Document.save()) throw Error("PCB 布局保存失败");
return {count:cs.length,pads};
