"""Closed loop between a bounded planner, the local router and editor readback."""
from __future__ import annotations

from math import hypot

from . import route_ai, tidy
from .route_rules import FAST
from .junctions import _spans
from .signoff import parallel_risks


def dimensions(plan):
    a=plan["audit"]
    # Penalise clusters of tiny runs even above the 15 mil reporting threshold.
    rough=sum(max(0,40-size*hypot(dx,dy))**2 for _,_,(_,_,dx,dy,size,_) in _spans(plan["lines"]))
    return dict(turns=a["corners"]["turns45"],shortSpans=a["shortSpans"],
                mil=a["length"],vias=len(plan["vias"]),irregularity=round(rough/100,2))


def facts(path,inspection):
    """Only counts and bounded numeric metrics leave the process."""
    screen=inspection.get("screen",{})
    ref=screen.get("reference",{})
    out=dimensions(path)
    out.update(checked=True,drc=len(inspection["drc"]),unrouted=inspection["unrouted"],
               rejectedByReference="error" in inspection,regions=ref.get("regions"),
               gaps=sum(ref.get("uncovered",{}).values()) if ref else None,
               corridorFailures=sum(c["violations"] for c in ref.get("criticalCorridors",{}).values()) if ref else None,
               parallelRisks=len(screen.get("parallelRisks",[])) if screen else None,
               silk=len(screen.get("silkscreen",{}).get("issues",[])) if screen else None)
    counts={}
    for item in inspection["drc"]:
        name=str(item.get("rule") or item.get("name") or "").upper()
        key=next((s for s in ("CLEARANCE","SPACE","WIDTH","SHORT","UNROUT","VIA","DRILL","EDGE","SILK","LENGTH")
                  if s in name),"OTHER")
        counts[key]=counts.get(key,0)+1
    margins=[c.get("minimumMarginMil") for c in ref.get("criticalCorridors",{}).values()]
    out["minReturnMil"]=min((v for v in margins if v is not None),default=None)
    out["drcGroups"]=counts
    return out


def value(metrics):
    return (metrics["mil"]+metrics["turns"]*28+metrics["shortSpans"]*24+
            metrics["irregularity"]*2+metrics["vias"]*300)


def improves(best,trial,before,after):
    """Independent regression guards before cosmetic preferences."""
    if not trial or after["drc"] or after["unrouted"] or after["rejectedByReference"]:
        return False
    if any(trial[0][:2]):
        return False
    if not best or any(best[0][:2]):
        return True
    if any(y>x for x,y in zip(best[0],trial[0])):
        return False
    if any(after[k]>before[k] for k in ("vias","shortSpans","turns")):
        return False
    if after["mil"]>before["mil"]+.01:
        return False
    if (after.get("corridorFailures") or 0)>(before.get("corridorFailures") or 0):
        return False
    if before.get("minReturnMil") is not None and (
            after.get("minReturnMil") is None or after["minReturnMil"]<before["minReturnMil"]):
        return False
    for n,r in best[3]["rules"].items():
        if r["class"] not in FAST and "impedanceOhm" not in r and r["class"]!="power":
            continue
        prior=best[3]["audit"]["stats"][n]
        current=trial[3]["audit"]["stats"][n]
        if any(current[k]>prior[k]+1e-4 for k in ("length","vias","lower")):
            return False
    return trial[0]<best[0] or value(after)<value(before)-.001


def opportunities(router,path,aliases,rows):
    initial=dimensions(path)
    for row in rows:
        n=aliases[row["id"]]
        if row["class"] not in ("signal","bus"):
            continue
        try:
            test=tidy.refine(router,path,{n:"straight"})
        except ValueError:
            continue
        if test:
            end=dimensions(test)
            if value(end)<value(initial):
                row["cleanUp"]={k:round(initial[k]-end[k],3)
                                for k in ("turns","shortSpans","mil","irregularity")}


def propose(factory,path,focus,seed,clean):
    """Try in-place tidying on a detached path, else re-search an entire candidate."""
    if clean and any(mode in ("straight","short") for mode in focus.values()):
        targeted={n:m for n,m in focus.items() if m in ("straight","short")}
        local=tidy.refine(factory(),path,targeted)
        if local:
            return local,"tidy"
    router=factory()
    router.bias={n:route_ai.COST[m] for n,m in focus.items()}
    router.tie_rank={n:i for i,n in enumerate(focus)}
    return router.candidate(seed),"search"


def cycle(factory,request,evaluate,report,step,checkpoint):
    replay=isinstance(request,route_ai.Replay)
    limit=request.rounds
    router=factory()
    base=router.candidates(step)
    attempts=base[0]["attempts"]
    for a in attempts:
        a.update(origin="local",seed=a["passNumber"])
    meta=report["aiRouting"]
    cycles=[]
    meta.update(source="replay" if replay else "api",cycles=cycles,limit=limit,requests=0,
                feasible=0,unique=0,focus=[],selectedFocus=[])
    if not replay:
        meta.update(provider=request.config.provider,model=request.config.model,goal=request.goal)
    incumbent=None
    seen=[]
    reference=None
    # Establish a real DRC reference before the first call. Keep the best
    # defective board as feedback only when no clean baseline exists.
    for path in base:
        step("迭代基准 · 写入本地候选并读取嘉立创 PCB DRC")
        trial=evaluate(len(seen),path)
        seen.append(path)
        data=facts(path,report["iterations"][-1])
        if trial and (not incumbent or trial[0]<incumbent[0]):
            incumbent=trial
            reference=data
        if trial and not any(trial[0]):
            break
    best=incumbent[3] if incumbent else base[0]
    if reference is None:
        reference=facts(seen[-1],report["iterations"][-1])
        best=seen[-1]
    meta.update(baseline=best["selected"],initial=reference)
    seed=best["selected"]-1
    stale=0
    history=[]
    suggestions={}
    adopted={}
    for i in range(limit):
        step(f"反馈迭代 {i+1}/{limit} · 检查可整理的转角、短段与等距约束")
        data,aliases=route_ai.brief(router,best,request)
        scope=route_ai.signature(router,aliases)
        meta.update(scope=scope,eligible=len(aliases))
        if reference["drc"]==0 and not reference["unrouted"]:
            opportunities(factory(),best,aliases,data["nets"])
        data["feedback"]=dict(round=i+1,budget=limit,best=reference,history=history)
        if replay:
            step(f"离线复用第 {i+1} 轮建议 · 本机重新检查")
            focus,model=request.load(scope,aliases,cycle=i)
            if len(focus)>2:
                raise ValueError("每轮复用最多两个重点网络")
            meta.update(model)
        else:
            step(f"{request.config.model} 第 {i+1}/{limit} 轮 · 提交上轮 DRC 与回流统计")
            meta["requests"]+=1
            try:
                focus=route_ai.ask(request.config,data,aliases)
                if len(focus)>2:
                    raise ValueError("反馈模式每轮最多两个重点网络")
            except ValueError as exc:
                if not cycles or not incumbent or any(incumbent[0][:2]):
                    raise
                meta["stopped"]="接口异常，保留已验证方案。"+str(exc)
                step(meta["stopped"])
                break
        reverse={n:k for k,n in aliases.items()}
        selected=len(attempts)+1
        action=[dict(id=reverse[n],mode=m) for n,m in focus.items()]
        record=dict(number=i+1,passNumber=selected,basePass=best["selected"],accepted=False,
                    focus=[dict(net=n,mode=m) for n,m in focus.items()])
        cycles.append(record)
        suggestions.update(focus)
        row=dict(origin="ai",passNumber=selected,seed=seed+1,focus=list(focus))
        attempts.append(row)
        result=dict(checked=False)
        step(f"第 {i+1} 轮 · 优化 "+ "、".join(focus))
        try:
            candidate,method=propose(factory,best,focus,seed,incumbent and not any(incumbent[0][:2]))
        except ValueError as exc:
            row.update(error=str(exc))
            reason=str(exc)
            result["failure"]=next((label for term,label in (
                ("间距","clearance"),("转角","corner"),("直角","corner"),("分支","branch"),
                ("平行","pitch"),("长度","length"),("过孔","via")) if term in reason),"noPath")
            result["blocked"]=[k for k,n in aliases.items() if n in reason][:3]
            record.update(status="寻路约束未通过")
        else:
            record["method"]=method
            candidate.update(attempts=attempts,selected=selected)
            a=candidate["audit"]
            risks=len(parallel_risks(candidate,{"tracks":candidate["lines"]}))
            a.update(longParallel=risks,score=a["score"]+1500*risks)
            row.update(score=a["score"],vias=len(candidate["vias"]),length=a["length"],
                       segments=len(candidate["lines"]),corners=a["corners"],parallelRisks=risks)
            meta["feasible"]+=1
            duplicate=next((p for p in seen if p["lines"]==candidate["lines"] and p["vias"]==candidate["vias"]),None)
            if duplicate:
                row["duplicateOf"]=duplicate["selected"]
                result.update(failure="duplicate",sameAs=duplicate["selected"])
                record.update(status="走线重复，未重跑 DRC")
            else:
                trial=evaluate(len(seen),candidate)
                seen.append(candidate)
                meta["unique"]+=1
                result=facts(candidate,report["iterations"][-1])
                if improves(incumbent,trial,reference,result):
                    incumbent,best,reference=trial,candidate,result
                    record.update(status="采用",accepted=True)
                    if method=="search":
                        adopted.clear()
                    adopted.update(focus)
                    meta["selectedFocus"]=list(adopted)
                else:
                    if not trial or result["corridorFailures"] or result["gaps"]:
                        record["status"]="回流检查未通过"
                    elif result["drc"] or result["unrouted"]:
                        record["status"]="DRC 或飞线未通过"
                    else:
                        record["status"]="未改善，保留上轮方案"
        record.update(result=result,kept=best["selected"])
        history.append(dict(focus=action,result=result,accepted=record["accepted"]))
        stale=0 if record["accepted"] else stale+1
        meta.update(extraPasses=len(cycles),selectedPass=best["selected"],final=reference,
                    focus=[dict(net=n,mode=m) for n,m in suggestions.items()])
        checkpoint()
        step(f"反馈迭代 {i+1}/{limit} · "+record["status"])
        if not replay and stale>=2 and incumbent and not any(incumbent[0][:2]) and i+1<limit:
            meta["stopped"]="连续两轮未改进，提前结束"
            break
    if not incumbent or any(incumbent[0][:2]):
        raise ValueError("没有通过 PCB DRC、飞线与回流约束的候选，停止交付")
    meta["selected"]="ai" if meta["selectedPass"]!=meta["baseline"] else "local"
    meta["decision"]=f"反馈迭代 {len(cycles)} 轮，采用 {sum(r['accepted'] for r in cycles)} 轮改进"
    step(meta["decision"])
    checkpoint()
    return incumbent
