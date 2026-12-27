"use strict";
(()=>{
const $=id=>document.getElementById(id), svg=$("drawing"), data=JSON.parse($("payload").textContent);
const samples=data.boards, items=new Map(samples.map(b=>[b.id,b])), records=new Map(), isLive=!!data.token;
const kinds={power:"电源",ground:"地",clock:"时钟",sensitive:"敏感",highSpeed:"高速",pair:"差分",bus:"总线",signal:"普通信号"};
let b,base,net="",box,serial=0;
const mm=x=>(x*.0254).toFixed(3), pins=(o,n)=>o.pads.filter(p=>p.net===n).map(p=>p.ref+"."+p.pin).sort();
const make=(tag,text,parent,cls)=>{let e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;parent.append(e);return e};
const opt=(select,key,label)=>select.add(new Option(label,key));
function download(file,blob){
 const a=document.createElement("a");a.download=file;a.href=URL.createObjectURL(blob);a.click();setTimeout(()=>URL.revokeObjectURL(a.href),20000);
}
function message(text){$("msg").textContent=text}
function shape(tag,attrs,parent=svg){
 const node=document.createElementNS(svg.namespaceURI,tag);
 for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
 parent.append(node);return node;
}
function setBox(z){box=z;svg.setAttribute("viewBox",z.join(" "))}
function fit(){const [x,y]=b.origin||[0,0];setBox([x-35,y-35,b.bounds[0]+70,b.bounds[1]+70])}
function focus(){
 const pts=b.pads.filter(p=>p.net===net).map(p=>[p.x,p.y]);
 for(const [n,,x,y,u,v] of b.tracks)if(n===net)pts.push([x,y],[u,v]);
 if(!net||!pts.length)return fit();
 if(base&&layers["对照虚线"].checked)for(const [n,,x,y,u,v] of base.tracks)if(n===net)pts.push([x,y],[u,v]);
 const x=pts.map(p=>p[0]),y=pts.map(p=>p[1]);
 setBox([Math.min(...x)-120,Math.min(...y)-120,Math.max(...x)-Math.min(...x)+240,Math.max(...y)-Math.min(...y)+240]);
}
function zoom(k,x=box[0]+box[2]/2,y=box[1]+box[3]/2){
 if(box[2]*k<35||box[2]*k>b.bounds[0]*4)return;
 setBox([x+(box[0]-x)*k,y+(box[1]-y)*k,box[2]*k,box[3]*k]);
}
function point(e){return new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse())}
svg.onwheel=e=>{e.preventDefault();const p=point(e);zoom(e.deltaY>0?1.22:.82,p.x,p.y)};
let drag=null;
svg.onpointerdown=e=>{if(e.button!==0)return;drag={x:e.clientX,y:e.clientY,start:box,scale:svg.getScreenCTM().a,issue:e.target.dataset.issue,target:e.target.dataset.net};svg.setPointerCapture(e.pointerId)};
svg.onpointermove=e=>{
 if(!drag){$("tip").textContent=e.target.dataset.label||"滚轮缩放 · 拖动平移 · 点击走线或焊盘定位";return}
 const {x,y,start,scale}=drag,dx=(x-e.clientX)/scale,dy=(y-e.clientY)/scale;
 if(Math.hypot(x-e.clientX,y-e.clientY)>4)drag.moved=true;
 if(drag.moved)setBox([start[0]+dx,start[1]+dy,start[2],start[3]]);
};
svg.onpointerup=()=>{if(drag&&!drag.moved&&drag.issue!==undefined)locate(Number(drag.issue));else if(drag?.target&&!drag.moved)choose(drag.target);drag=null};svg.onpointercancel=()=>{drag=null};
$("fit").onclick=fit;$("focus").onclick=focus;$("plus").onclick=()=>zoom(.76);$("minus").onclick=()=>zoom(1.31);$("clear").onclick=()=>choose("");
const layers={};
for(const name of ["顶层","底层","地铜","焊盘","过孔","泪滴与倒角","飞线与问题","对照虚线"]){
 const l=make("label","",$("layers")),c=make("input","",l);c.type="checkbox";c.checked=true;c.onchange=draw;l.append(name);layers[name]=c;
}
let selectedIssue=-1;
const finds=()=>b.findings||[];
function locate(i){
 const issue=finds()[i];if(!issue)return;
 $("filter").value="all";$("search").value="";
 selectedIssue=i;
 for(const k of ["顶层","底层","焊盘","飞线与问题"])layers[k].checked=true;
 choose(issue.nets.find(n=>Object.hasOwn(b.stats,n))||"",true);
 if(issue.xy){
  const [x,y]=issue.xy;
  const size=issue.ends?.length?Math.max(360,Math.hypot(issue.ends[0][0]-issue.ends[1][0],issue.ends[0][1]-issue.ends[1][1])+240):380;
  setBox([x-size/2,y-size/2,size,size]);
 }else focus();
 $("problem").value=String(i);
 const active=$("list").querySelector('[aria-pressed="true"]');
 if(active)$("list").scrollTop=active.offsetTop-$("list").offsetTop-55;
}
function markers(){
 if(!layers["飞线与问题"].checked)return;
 for(const [i,item] of finds().entries()){
  if(!item.xy)continue;
  const active=i===selectedIssue, [x,y]=item.xy;
  const color=active?"#fff29a":item.level==="warn"?"#ffbd54":"#ff6977";
  if(item.ends?.length===2){
   const [[u,v],[r,s]]=item.ends;
   shape("line",{x1:u,y1:v,x2:r,y2:s,stroke:color,"stroke-width":5,"stroke-dasharray":"12 7","pointer-events":"none"});
  }
  if(!active&&selectedIssue!==-1)continue;
  shape("circle",{cx:x,cy:y,r:active?32:22,fill:"#fd343f","fill-opacity":.17,stroke:color,"stroke-width":4,
    "data-issue":i,"data-label":item.title+" · "+item.detail});
  if(active)shape("path",{d:"M"+(x-47)+" "+y+"h24 M"+(x+23)+" "+y+"h24 M"+x+" "+(y-47)+"v24 M"+x+" "+(y+23)+"v24",
    stroke:color,"stroke-width":3,"pointer-events":"none"});
 }
}
function renderIssues(){
 const rows=finds(), dropdown=$("problem");
 dropdown.replaceChildren();selectedIssue=-1;
 $("navigator").hidden=!b.inspection&&!rows.length;
 $("navigator").classList.toggle("empty",!rows.length);
 $("summary").textContent=rows.length?rows.length+" 条定位记录":"当前检查未检出定位项";
 for(const id of ["problem","back","forward","issueCsv"])$(id).hidden=!rows.length;
 $("diff").textContent=b.inspection?"逐脚差异 "+b.differences.length+" 处 · PCB DRC "+b.drc.length+" 组 · 飞线 "+b.unrouted+" 条":"";
 opt(dropdown,"","选择问题，跳到对应位置");
 rows.forEach((p,i)=>opt(dropdown,String(i),(i+1)+" · "+p.title+"　"+(p.pin||p.nets.join(" / ")||p.detail)));
 $("runs").closest("details").hidden=!!b.inspection||!!b.restored;
 for(const k of ["地铜","泪滴与倒角"])layers[k].parentNode.hidden=!!b.inspection;
 layers["飞线与问题"].parentNode.hidden=!rows.length;
 $("filter").firstElementChild.textContent=b.inspection?"按网络名称":"按布线顺序";
 $("export").textContent=b.inspection?"导出体检报告包":"导出工程包";
}
function issueCard(host){
 const item=finds()[selectedIssue];
 if(!item)return;
 const card=make("div","",host,"issue-card");
 make("strong",item.title,card);
 make("p",item.detail,card);
 if(item.xy)make("small","X "+mm(item.xy[0])+" mm · Y "+mm(item.xy[1])+" mm",card);
 else make("small","无精确坐标，请查看嘉立创 DRC 列表。",card);
 if(item.kind==="pin")make("p","核对原理图脚号和封装映射，确认后在工程副本中同步网络。",card);
 for(const n of item.nets)if(Object.hasOwn(b.stats,n)){
  const btn=make("button",n,card,"pin");btn.onclick=()=>{choose(n,true);focus()};
 }
}
$("problem").onchange=()=>{if($("problem").value===""){choose("");fit()}else locate(Number($("problem").value))};
$("back").onclick=()=>locate(selectedIssue<=0?finds().length-1:selectedIssue-1);
$("forward").onclick=()=>locate((selectedIssue+1)%finds().length);
$("issueCsv").onclick=()=>{
 const rows=[["类别","级别","问题","网络","说明","X(mm)","Y(mm)","位号引脚"]];
 for(const item of finds())rows.push([item.kind,item.level,item.title,item.nets.join(" / "),item.detail,
  item.xy?Number(mm(item.xy[0])):"",item.xy?Number(mm(item.xy[1])):"",item.pin||""]);
 download("issues-"+b.id+".csv",new Blob(["\ufeff",rows.map(r=>r.map(csv).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
};

function draw(){
 svg.replaceChildren();layers["对照虚线"].parentNode.hidden=!base;
 if(b.outlines?.length){
  for(const pts of b.outlines)shape("polygon",{points:pts.join(" "),fill:"#0b283e",stroke:"#75acda","stroke-width":3});
 }else shape("rect",{x:b.origin?.[0]||0,y:b.origin?.[1]||0,width:b.bounds[0],height:b.bounds[1],rx:8,fill:"#0a203c",stroke:"#72a7d3","stroke-width":3});
 if(layers["地铜"].checked)for(const region of b.planes)shape("path",{d:region.map(r=>"M"+r.join("L")+"Z").join(""),fill:"#104153","fill-rule":"evenodd"});
 const on=z=>layers[z===1?"顶层":"底层"].checked;
 function props(n,label,c){
  return {"data-net":n,"data-label":label,opacity:net&&net!==n ? 0.20 : 1,fill:net&&net===n?"#ffda56":c};
 }
 const color=(n,z)=>z===2?"#779cff":n===net?"#ffda56":b.rules[n]?.class==="power"?"#ff9377":b.screen.critical.includes(n)?"#7decee":"#8eb8df";
 function traces(o,ghost){
  for(const [n,z,x,y,u,v,w] of o.tracks){
   if(!on(z)||(ghost&&net&&n!==net))continue;
   const attrs=props(n,n+" · "+(z===1?"顶层":"底层")+" · "+w+" mil","");
   shape("line",{...attrs,x1:x,y1:y,x2:u,y2:v,stroke:ghost?"#ff92e2":color(n,z),"stroke-linecap":"round","stroke-width":ghost?4:w,"stroke-dasharray":ghost?"12 11":"none","pointer-events":ghost?"none":"stroke"});
  }
 }
 traces(b,false);
 if(layers["泪滴与倒角"].checked)for(const [n,z,p] of b.drops.concat(b.bevels))if(on(z))shape("polygon",{points:p.join(" "),...props(n,n+" · 附加铜区",color(n,z))});
 if(layers["焊盘"].checked)for(const p of b.pads){
  if(p.layer!==12&&!on(p.layer))continue;
  let [t,w,h]=p.shape;if(Math.round(p.rotation/90)%2)[w,h]=[h,w];
  shape("rect",{x:p.x-w/2,y:p.y-h/2,width:w,height:h,rx:t==="RECT"?0:Math.min(w,h)/2,...props(p.net,p.ref+"."+p.pin+" · "+(p.net||"未连接"),"#d9e9fa")});
 }
 if(layers["过孔"].checked)for(const [n,x,y,h,d] of b.vias)shape("circle",{cx:x,cy:y,r:(d+h)/4,stroke:"#4ce2b9","stroke-width":(d-h)/2,...props(n,n+" · 孔径 "+h+" mil","#07152b")});
 if(base&&layers["对照虚线"].checked)traces(base,true);
 markers();
}
const counts=o=>Object.keys(o.stats).length;
function delta(n){
 if(!base)return "";
 if(!Object.hasOwn(base.stats,n))return "新增";
 if(JSON.stringify(pins(base,n))!==JSON.stringify(pins(b,n)))return "引脚变化";
 const diff=b.stats[n].length-base.stats[n].length;
 return (diff>0?"+":"")+mm(diff)+" mm";
}
function changed(n){
 if(!base)return false;
 if(!Object.hasOwn(base.stats,n)||delta(n)==="引脚变化")return true;
 const geo=o=>JSON.stringify([...o.tracks,...o.vias,...(base.inspection||b.inspection?[]:o.drops),...(base.inspection||b.inspection?[]:o.bevels)].filter(t=>t[0]===n)
   .concat(o.pads.filter(p=>p.net===n).map(p=>[p.ref,p.pin,p.x,p.y,p.layer,p.shape,p.rotation])).map(t=>JSON.stringify(t)).sort());
 return geo(base)!==geo(b);
}
function list(){
 const q=$("search").value.toUpperCase().trim(),f=$("filter").value,wrap=$("list");
 const names=b.order.filter(n=>(!q||n.toUpperCase().includes(q)||pins(b,n).some(p=>(q.includes(".")?p.toUpperCase()===q:p.toUpperCase().includes(q))))&&
   (f==="critical"?b.screen.critical.includes(n):f==="power"?["power","ground"].includes(b.rules[n].class):f==="changes"?changed(n):true));
 if(f==="long")names.sort((a,c)=>b.stats[c].length-b.stats[a].length);
 wrap.replaceChildren();$("count").textContent=names.length+" / "+counts(b);
 for(const n of names){
  const btn=make("button","",wrap);btn.setAttribute("aria-pressed",String(n===net));btn.onclick=()=>choose(n);
  make("strong",n,btn);make("small",mm(b.stats[n].length),btn);
 }
 if(!names.length)make("p","无匹配网络，请更换关键词或筛选条件。",wrap,"muted");
}
function choose(n,keep=false){
 if(!keep){selectedIssue=-1;$("problem").value=""}
 net=n;list();draw();
 const s=$("details");s.replaceChildren();s.scrollTop=0;
 issueCard(s);
 make("h2",net||"整板概览",s);
 const dl=make("dl","",s),row=(k,v)=>{make("dt",k,dl);make("dd",v,dl)};
 if(!net){
  row("原理图引脚",b.pins);
  if(b.inspection){
   row("逐脚差异",b.differences.length+" 处");row("可见直线",b.tracks.length+" 段");
  }else{row("泪滴",b.drops.length);row("分支倒角",b.bevels.length)}
  if(b.corners){row("45° 转向",b.corners.turns45);row("直角 / 锐角",b.corners.rightAngles+" / "+b.corners.acuteAngles)}
  row("地铜区域",b.screen.reference.regions??"未检测");if(!b.inspection)row("去耦支路",b.caps.length);
  if(base){
   row("总线长变化",mm(b.length-base.length)+" mm");row("有变化的网络",b.order.filter(changed).length);
   const removed=base.order.filter(n=>!Object.hasOwn(b.stats,n));
   if(removed.length)make("p","已移除 "+removed.join("、"),s,"callout");
  }
  make("p","选择网络或点击焊盘查看相连引脚。金色显示所选网络，橙色为供电，青色为敏感信号。粉色虚线表示对照版本。",s,"muted");
 }else{
  const t=b.stats[n],rule=b.rules[n],c=b.screen.reference.criticalCorridors?.[n];
  const guide=b.aiRouting?.focus.find(f=>f.net===n);
  if(guide)row("AI 建议",({short:"缩短路径",straight:"减少转弯",quiet:"加强隔离",top:"顶层少过孔"})[guide.mode]);
  row("类别",kinds[rule.class]);row("走线长度",mm(t.length)+" mm");if(b.inspection)row("实际线宽",rule.widths?rule.widths.join(" / ")+" mil":"无直线");
  else row("主干 / 分支",rule.width+" / "+rule.branch+" mil");
  if(!b.inspection)row("线间距下限",rule.gap+" mil");row("过孔",t.vias);row("底层长度",mm(t.lower)+" mm");
  if(!b.inspection){row("规划顺序",b.order.indexOf(n)+1);row("最密引脚",b.priority[n]?.peakPin||"—")}
  if(base){
   if(Object.hasOwn(base.stats,n))row("对照长度",mm(base.stats[n].length)+" mm");
   row("线长变化",delta(n));
   if(delta(n)==="引脚变化"){
    const before=pins(base,n),after=pins(b,n);
    make("p","已移除 "+(before.filter(p=>!after.includes(p)).join("、")||"无")+" · 新接入 "+(after.filter(p=>!before.includes(p)).join("、")||"无"),s,"callout");
   }
  }
  if(c)make("p","回流检查 · "+c.segments+" 段中 "+c.violations+" 段需复核",s,"callout"+(c.violations?"":" good"));
  if(b.screen.unbudgeted.includes(n))make("p","缺少完整电流或压降预算，需复核线宽和温升。",s,"callout");
  for(const a of b.caps.filter(a=>a.net===n))make("p",a.capacitor+" ↔ "+a.powerPin+" · "+mm(a.lengthMil)+" mm",s,"muted");
  make("h3","连接引脚 · 点击放大",s);
  for(const p of b.pads.filter(p=>p.net===n)){const btn=make("button",p.ref+"."+p.pin,s,"pin");btn.onclick=()=>{layers["焊盘"].checked=true;draw();setBox([p.x-175,p.y-140,350,280])}}
 }
}
function comparison(){
 const el=$("compareBar");el.replaceChildren();el.hidden=!base&&!b.restored&&!b.aiRouting;
 if(b.aiRouting){
  const a=b.aiRouting;
  make("strong",(a.selected==="ai"?"已选 AI 引导方案":"保留本地方案")+" · "+a.model+(a.source==="replay"?" · 离线复用":""),el);
  const initial=b.attempts.find(x=>x.passNumber===a.baseline);
  const delta=initial?"　试布 → 最终　"+mm(initial.length)+" → "+mm(b.length)+" mm":"";
  make("span","AI 引导 "+a.extraPasses+" 轮 · 新增 "+a.unique+" 种走线"+delta,el);
  if(a.cycles){
   make("span","转弯 "+a.initial.turns+" → "+a.final.turns+"　短段 "+a.initial.shortSpans+" → "+a.final.shortSpans,el);
   const detail=make("details","",el,"loop-history");
   detail.open=true;
   make("summary","逐轮检查 · "+a.cycles.filter(c=>c.accepted).length+" 轮采用 · "+(a.source==="replay"?"离线复用":a.requests+" 次请求"),detail);
   const grid=make("div","",detail,"loop-cards");
   for(const c of a.cycles){
    const card=make("div","",grid,c.accepted?"kept":"");
    make("strong","第 "+c.number+" 轮 · "+c.status,card);
    const v=c.result;
    make("p",v.checked?"DRC "+v.drc+" · 飞线 "+v.unrouted+" · 回流缺口 "+(v.gaps??"待核")+" · 高速违规 "+(v.corridorFailures??"待核"):"此轮未运行编辑器检查",card);
    if(v.checked)make("p",mm(v.mil)+" mm · "+v.turns+" 转弯 · "+v.shortSpans+" 短段 · "+v.vias+" 过孔",card);
    for(const f of c.focus){
     const btn=make("button",f.net+" · "+({short:"缩短",straight:"少弯",quiet:"隔离",top:"顶层"})[f.mode],card);
     btn.title="定位最终版网络";
     btn.onclick=()=>{$("search").value="";$("filter").value="all";choose(f.net);focus()};
    }
   }
   if(a.stopped)make("p",a.stopped,detail);
  }
  for(const f of a.cycles?[]:a.focus){
   const tip=({short:"缩短",straight:"少弯",quiet:"隔离",top:"顶层"})[f.mode];
   make("button",(a.selectedFocus?.includes(f.net)?"✓ ":"")+tip+" · "+f.net,el).onclick=()=>{$("search").value="";$("filter").value="all";choose(f.net);focus()};
  }
 }
 if(b.restored){
  const [n,,x,y,u,v,w]=b.restored.segment;
  make("strong","已恢复 "+n+" · "+mm(b.restored.lengthMil)+" mm · "+w+" mil",el);
  make("button","定位补线",el).onclick=()=>{
   layers["顶层"].checked=true;choose(n);
   const a=Math.min(x,u),c=Math.min(y,v);
   setBox([a-120,c-120,Math.abs(x-u)+240,Math.abs(y-v)+240]);
   shape("line",{x1:x,y1:y,x2:u,y2:v,stroke:"#51ffba","stroke-width":w,"stroke-linecap":"round","pointer-events":"none"});
  };
 }
 if(base){
  make("strong","对照版 → 当前板",el);
  make("span","PCB DRC 组　"+base.drc.length+" → "+b.drc.length,el);
  make("span","飞线　"+base.unrouted+" → "+b.unrouted,el);
  const mismatch=o=>o.netlistVerified?0:o.differences?.length??"待核实";
  make("span","逐脚差异　"+mismatch(base)+" → "+mismatch(b),el);
  const total=b.order.filter(changed).length+base.order.filter(n=>!Object.hasOwn(b.stats,n)).length;
  const diff=make("button","网络变化 "+total+" 条",el);
  diff.onclick=()=>{$("search").value="";$("filter").value="changes";choose("");fit()};
 }
}
function render(){
 renderIssues();comparison();
 $("name").textContent=b.name;
 $("meta").textContent=b.id+"　·　"+(b.inspection?"已有板体检 · "+(b.outlines.length?"板框范围":"图元范围"):b.status==="checked"?"本地检查通过":"待复核")+"　·　"+mm(b.bounds[0])+" × "+mm(b.bounds[1])+" mm";
 const host=$("metrics");host.replaceChildren();
 for(const [k,v] of [["网络",counts(b)],["信号顶层占比",b.screen.routing.topSignalPercent==null?"—":b.screen.routing.topSignalPercent+"%"],[b.inspection?"直线长度 / mm":"走线总长 / mm",(b.length*.0254).toFixed(2)],["过孔",b.vias.length],["PCB DRC / 飞线",b.drc.length+" / "+b.unrouted],["原理图 DRC 组",b.sch.length]]){
  const card=make("div","",host,"metric");make("small",k,card);make("b",v,card);
 }
 const notes=$("notes");notes.replaceChildren();
 const note=v=>make("li",v,notes);
 for(const m of b.moves)note(m.net+" · "+m.ref+" 从 "+m.old+" 调整到 "+m.new+"，请确认固件配置。");
 for(const [title,issues] of [["原理图",b.sch],["PCB",b.drc]])for(const p of issues){
  const help={CHECKFLOATPIN:"确认引脚是否允许悬空",ATTRMATCHCODE:"检查器件属性和物料编码"}[p.rule]||"请回到编辑器定位";
  note(title+" · "+(p.rule||p.name||"规则")+ " · "+help+" · "+(p.primitives||[]).map(e=>e.name||e.primitiveId).slice(0,15).join("、"));
 }
 if(b.unrouted)note("未布通 "+b.unrouted+" 处");
 if(b.screen.unbudgeted.length)note("缺少完整电流与压降预算 · "+b.screen.unbudgeted.join("、"));
 b.screen.warnings.forEach(note);
 if(!notes.children.length)note("当前回读无额外提示。");
 const runs=$("runs");runs.replaceChildren();
 if(b.aiRouting)make("li",b.aiRouting.model+" · "+b.aiRouting.decision,runs);
 for(const a of b.attempts){
  const label=a.origin?("第 "+a.passNumber+" 轮 · "+(a.origin==="ai"?"AI 引导":"本地")+" · "):"";
  make("li",label+(a.error||(a.passNumber===b.selected?"选中 · ":"")+mm(a.length)+" mm · "+a.vias+" 个过孔 · 长平行风险 "+a.parallelRisks+" 处"+(a.duplicateOf?" · 与第 "+a.duplicateOf+" 轮相同":"")),runs);
 }
 $("filter").value="all";$("search").value="";$("filter").lastElementChild.disabled=!base;
 fit();choose("");
 if(b.inspection&&finds().length)locate(0);
}
$("search").oninput=list;$("filter").onchange=list;
$("search").onkeydown=e=>{if(e.key==="Enter")$("list").querySelector("button")?.click()};
function csv(v){let s=String(v);if(/^[\s=+@-]/.test(s)&&typeof v!=="number")s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
$("csv").onclick=()=>{
 const rows=[["网络","类别","长度(mm)","底层(mm)","过孔",b.inspection?"最大直线宽(mil)":"主干(mil)",b.inspection?"最小直线宽(mil)":"分支(mil)","对照差值","引脚"]];
 for(const n of b.order){const t=b.stats[n],r=b.rules[n];rows.push([n,kinds[r.class],mm(t.length),mm(t.lower),t.vias,r.width??"",r.branch??"",delta(n),pins(b,n).join(" ")])}
 download("nets-"+b.id+".csv",new Blob(["\ufeff",rows.map(r=>r.map(csv).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"}));
};
async function api(path,zip=false){
 const res=await fetch("/api/studio/"+path,{headers:{"X-ChipPilot-Token":data.token}});
 if(!res.ok)throw Error((await res.json()).error||"无法加载记录");
 return zip?res.blob():res.json();
}
async function load(id){
 if(!items.has(id))items.set(id,await api("board/"+id));
 return items.get(id);
}
function label(r){
 if(r.sample)return "示例 · "+r.name;
 const [,day,time]=r.id.split("-");
 return (r.mode==="inspect"?"体检 · ":r.mode==="restore"?"补线 · ":"")+r.name+" · "+day.slice(4,6)+"/"+day.slice(6)+" "+time.slice(0,2)+":"+time.slice(2,4)+":"+time.slice(4)+(r.available===false?" · 无复盘":"");
}
async function switchBoard(id){
 const ticket=++serial;
 try{
  message("");const rec=records.get(id);
  if(rec&&!rec.available)throw Error(rec.error||"该任务没有已验证的 PCB 记录");
  const next=await load(id);if(ticket!==serial)return;
  b=next;base=null;$("jobs").value=id;
  $("baseline").replaceChildren();opt($("baseline"),"","不对照");
  for(const o of [...samples,...records.values()])if(o.id!==id&&o.available!==false)opt($("baseline"),o.id,label(o));
  $("export").hidden=!records.has(id);render();
 }catch(e){message(e.message);$("jobs").value=b?.id||""}
}
$("baseline").onchange=async()=>{
 const ticket=++serial;
 try{
  message("");const x=$("baseline").value?await load($("baseline").value):null;
  if(ticket!==serial)return;
  if(x&&(String(x.bounds)!==String(b.bounds)||String(x.origin||[0,0])!==String(b.origin||[0,0])||!x.order.some(n=>Object.hasOwn(b.stats,n)&&pins(b,n).length&&JSON.stringify(pins(b,n))===JSON.stringify(pins(x,n)))))throw Error("板框或引脚不匹配，请选择同一工程的其他版本。");
  base=x;render();
 }catch(e){message(e.message);$("baseline").value=base?.id||""}
};
$("export").onclick=async()=>{
 const id=b.id;$("export").disabled=true;
 try{message("");download(id+".zip",await api("bundle/"+id,true))}
 catch(e){message(e.message)}finally{$("export").disabled=false}
};
async function init(){
 let latest="";
 if(isLive){
  try{const all=await api("history");records.clear();for(const r of all){records.set(r.id,r);items.delete(r.id);if(!latest&&r.available)latest=r.id}}
  catch(e){message(e.message);if(!samples.length)return}
 }
 $("jobs").replaceChildren();
 for(const r of records.values())opt($("jobs"),r.id,label(r));
 for(const s of samples)opt($("jobs"),s.id,(samples.length>1?"示例 · ":"")+s.name);
 const wanted=location.hash.slice(1);await switchBoard(records.get(wanted)?.available?wanted:latest||samples[0].id);
}
$("jobs").onchange=()=>switchBoard($("jobs").value);$("refresh").hidden=!isLive;$("refresh").onclick=init;
init();
})();
