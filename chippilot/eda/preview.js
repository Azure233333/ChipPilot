const out = {};
async function snapshot(doc,key) {
    try {
        const ed=eda.dmt_EditorControl;
        const t=await ed.openDocument(doc.uuid);
        if (!t || !await ed.waitForDocumentReady(t) || !await ed.activateDocument(t)) return;
        await ed.zoomToAllPrimitives(t);
        await new Promise(resolve=>eda.sys_Timer.setTimeoutTimer("cp-snapshot-"+key,600,resolve));
        const image=key === "schematic" ? await eda.sch_ManufactureData.getPngFile("circuit",{width:1800}) : await ed.getCurrentRenderedAreaImage(t);
        if (!image || image.size>3000000) return;
        const bytes=new Uint8Array(await image.arrayBuffer());
        let s="";
        for (let i=0;i<bytes.length;i+=8192) s+=String.fromCharCode(...bytes.subarray(i,i+8192));
        out[key]={type:image.type,data:btoa(s)};
    } catch(err) {out[key]={error:String(err)}}
}
await snapshot(pages[0],"schematic");
if(cfg.board) await snapshot(board.pcb,"board");
return out;
