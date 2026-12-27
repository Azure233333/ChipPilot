// A single approved primitive on a private copy. No editing or deleting existing lines.
await openDoc(board.pcb);
const [net,z,x,y,u,v,w]=cfg.segment;
if (z!==1 || ![x,y,u,v,w].every(Number.isFinite) || w<=0) throw Error("补线参数异常");
if (!await eda.pcb_PrimitiveLine.create(net,z,x,-y,u,-v,w)) throw Error("补线创建失败");
if (!await eda.pcb_Document.save()) throw Error("保存补线副本失败");
return {saved:true};
