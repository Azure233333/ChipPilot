await openDoc(board.pcb);
const C = eda.pcb_PrimitiveComponent;
const existing = await C.getAll();
if (existing.length || (await eda.pcb_PrimitiveLine.getAll()).length ||
    (await eda.pcb_PrimitiveVia.getAll()).length || (await eda.pcb_PrimitivePolyline.getAll()).length ||
    (await eda.pcb_PrimitivePad.getAll()).length || (await eda.pcb_PrimitiveFill.getAll()).length ||
    (await eda.pcb_PrimitivePour.getAll()).length || (await eda.pcb_PrimitiveRegion.getAll()).length ||
    (await eda.pcb_PrimitiveArc.getAll()).length || (await eda.pcb_PrimitivePoured.getAll()).length)
    throw Error("仅在空白 PCB 上生成新布局，现有 PCB 请使用原理图副本模式");
if (!await eda.pcb_Document.importChanges(undefined,true)) throw Error("原理图器件同步失败");
const cs = await C.getAll();
if (!cs.length || cs.length > 32) throw Error("PCB 需要 1–32 个具有封装的器件");
// Measure relative to each footprint origin before choosing a floorplan.
const pads=[];
for (const c of cs) {
    for (const pin of await C.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) {
        const p=JSON.parse(JSON.stringify(pin));
        pads.push({ref:c.getState_Designator(),pin:String(p.padNumber),
            x:p.x-c.getState_X(),y:c.getState_Y()-p.y,net:p.net,layer:p.layer,
            shape:p.pad,rotation:p.rotation});
    }
}
return {pads};
