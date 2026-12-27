// The Python driver injects cfg as JSON. No project text runs as source.
const ready = await eda.dmt_Project.waitForReady(undefined, 25000);
const info = ready && await eda.dmt_Project.getCurrentProjectInfo();
if (!info?.data?.length) throw Error("等待工程树");
const boards = info.data.filter(b => b.schematic || b.page || b.pcb || b.itemType === "PCB");
if (boards.length !== 1) throw Error("需要单板工程，请先导出单板副本");
const board = boards[0], sch = board.schematic || board;
const pages = sch.page || [];
if (pages.length !== 1) throw Error("需要一张原理图图页");
async function openDoc(doc) {
    if (!doc?.uuid) throw Error("未找到目标文档");
    const tab = await eda.dmt_EditorControl.openDocument(doc.uuid);
    if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab) ||
        !await eda.dmt_EditorControl.activateDocument(tab)) throw Error("无法激活目标文档");
}
async function schematic() {
    // The connectivity index can lag behind a just-saved drawing. Retry reads only.
    let previous=null;
    for (let i=0; i<8; i++) {
        if (i) await new Promise(resolve=>eda.sys_Timer.setTimeoutTimer("cp-net-read-"+i,400*i,resolve));
        const wires=(await eda.sch_PrimitiveWire.getAll()).length;
        const drc = await eda.sch_Drc.check(true, false, true);
        if (!Array.isArray(drc)) throw Error("未收到有效的原理图 DRC 数据");
        const file = await eda.sch_ManufactureData.getNetlistFile("net", "Protel2");
        if (!file || file.size > 8000000) throw Error("无法读取原理图网表");
        const net=await file.text();
        if (/^\s*\(\s*$/m.test(net)) {
            const groups=[];
            let group=null;
            for(const row of net.split(/\r?\n/)){
                const text=row.trim();
                if(text==="("){group=[];continue}
                if(!group)continue;
                if(text===")"){
                    if(group.length)groups.push([group[0],...group.slice(1).sort()]);
                    group=null;
                }else if(text)group.push(text);
            }
            const connectivity=JSON.stringify(groups.sort());
            if (previous===connectivity) return {net,drc,wires};
            previous=connectivity;
        } else previous=null;
    }
    throw Error("客户端未导出有效的网络段，请确认原理图已接线");
}
