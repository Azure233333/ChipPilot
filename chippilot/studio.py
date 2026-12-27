"""Portable, self-contained reviews and local handoff of verified PCB jobs."""
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import zipfile

HERE=Path(__file__).resolve().parent
RUN=re.compile(r"CP-\d{8}-\d{6}-[A-Za-z0-9_-]{8}")
REPORTS=("report.json","engineering.json","schematic.net","before.net","constraints.json",
         "pcb-check.json","routes.json","placement.json","board.png","schematic.png","review.html","copper.html")
DESIGN={".eprj3",".eprj2",".ecfg",".esch2",".epcb2",".epnl2"}
LIMIT=200*1024*1024


def safe(p):
    if p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("不读取链接或目录联接")
    return p


def load(path,limit=32*1024*1024):
    if safe(path).stat().st_size>limit:
        raise ValueError("工程记录过大")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def snapshot(job,report=None):
    r=report or load(job/"report.json")
    if r.get("mode")=="inspect":
        return load(job/"inspection.json")
    if r["status"] not in ("checked","review") or not r.get("geometryVerified") or not r.get("netlistVerified"):
        raise ValueError("任务没有通过铜线与网表回读")
    pcb=load(job/"pcb-check.json")
    routes=load(job/"routes.json")
    a=r["layoutAudit"]
    from .signoff import contour
    planes=[[contour(h) for h in region] for plane in pcb.get("planes",[]) for region in plane["regions"]]
    from .findings import issues
    return dict(aiRouting=r.get("aiRouting"),restored=r.get("restored"),baseline=r.get("baseline"),findings=issues(pcb,[],r["screening"]["routing"]),netlistVerified=True,id=job.name,name=Path(r["source"]).stem,status=r["status"],bounds=routes["bounds"],
                tracks=pcb["tracks"],vias=pcb["drills"],pads=pcb["padGeometry"],planes=planes,
                bevels=pcb["bevels"],drops=pcb["teardrops"],stats=a["stats"],rules=r["ruleSummary"],
                corners=a["corners"],length=a["length"],short=a.get("shortSpans"),caps=a["decoupling"],
                priority=a["priority"],order=a["order"],pins=r["pins"],selected=r["selected"],
                drc=r["pcbDRC"],sch=r["schematicDRC"],unrouted=r["unrouted"],screen=r["screening"],
                moves=r.get("moves",[]),attempts=r["attempts"])


def page(boards,token=None):
    tpl=(HERE/"studio.html").read_text(encoding="utf8")
    payload=json.dumps(dict(boards=boards,token=token),ensure_ascii=True,allow_nan=False,
                       separators=(",",":")).replace("<",r"\u003c")
    return tpl.replace("/*STUDIO_JS*/",(HERE/"studio.js").read_text(encoding="utf8")).replace("/*BOARDS*/",payload)


def save_review(path,board):
    path.write_text(page([board]),encoding="utf8")


def resolve_job(root,key):
    if not RUN.fullmatch(key) or not safe(root/key).is_dir():
        raise ValueError("任务不存在")
    return root/key


def history(root):
    if not root.is_dir():
        return []
    jobs=[]
    for job in sorted(root.iterdir(),reverse=True):
        if not RUN.fullmatch(job.name):
            continue
        try:
            r=load(safe(job)/"report.json",8*1024*1024)
            jobs.append(dict(id=job.name,name=r["source"],mode=r.get("mode"),canRestore=not bool(r.get("pcbDRC") or r.get("unrouted") or r.get("mode")=="inspect"),status=r["status"],error=r.get("error",""),
                             available=bool((r.get("geometryVerified") or r.get("mode")=="inspect")
                             and r.get("status") in ("checked","review") and (job/"manifest.json").is_file())))
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            continue
        if len(jobs)>=80:
            break
    return jobs


def files(job,r):
    # Only known reports and the chosen editor project, never sibling candidates.
    if r.get("mode")=="inspect":
        keys=("report.json","inspection.json","pcb-check.json","schematic.net","review.html")
        paths={k:safe(job/k) for k in keys}
        if sum(p.stat().st_size for p in paths.values())>LIMIT:
            raise ValueError("体检记录超过交付限制")
        return paths
    project=Path(r["project"])
    if project.is_absolute():
        # Archives and moved installations are always resolved inside this job.
        rel=project.relative_to(Path(r["directory"]))
    else:
        rel=project
    if ".." in rel.parts:
        raise ValueError("工程路径不能指向任务目录之外")
    project=job/rel
    if (len(rel.parts)!=3 or not re.fullmatch(r"route-\d+",rel.parts[0]) or
            rel.parts[1] not in ("Copy","ChipPilot") or project.suffix.lower() not in (".eprj3",".eprj2")):
        raise ValueError("工程路径与任务目录不一致")
    safe(job/rel.parts[0])
    folder=safe(project.parent)
    paths=[safe(job/name) for name in REPORTS if (job/name).is_file()]
    def walk(base):
        for f in base.iterdir():
            safe(f)
            if f.is_dir():
                yield from walk(f)
            elif f.suffix.lower() in DESIGN:
                yield f
    paths.extend(walk(folder))
    if any(":" in p.name for p in paths):
        raise ValueError("不支持的文件名")
    if project not in paths or len(paths)>1500 or sum(f.stat().st_size for f in paths)>LIMIT:
        raise ValueError("工程缺失或超出交付大小限制")
    return {p.relative_to(job).as_posix():p for p in paths}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def seal(job,report):
    from .design import digest
    records={k:digest(p) for k,p in files(job,report).items()}
    (job/"manifest.json").write_text(json.dumps(records,indent=2,ensure_ascii=False),encoding="utf8")


def verify(job,archive=None):
    job=safe(job)
    manifest=load(job/"manifest.json",1024*1024)
    r=load(job/"report.json")
    paths=files(job,r)
    if set(paths)!=set(manifest):
        raise ValueError("交付文件有增减，请重新生成并验证")
    if not r.get("originalUnchanged") or r["status"] not in ("checked","review") or (not r.get("geometryVerified") and r.get("mode")!="inspect"):
        raise ValueError("没有可交付的回读结果")
    hashes={}
    for key,path in paths.items():
        content=path.read_bytes()
        if sha(content)!=manifest[key]:
            raise ValueError("文件已变化，请重新验证后导出 · "+key)
        if archive is not None:
            if key=="report.json":
                r["directory"]="."
                r["project"]="review.html" if r.get("mode")=="inspect" else Path(*Path(r["project"]).parts[-3:]).as_posix()
                content=json.dumps(r,ensure_ascii=False,indent=2).encode()
            hashes[key]=sha(content)
            archive.writestr("ChipPilot/"+key,content)
    if archive is not None:
        archive.writestr("ChipPilot/manifest.json",json.dumps(hashes,ensure_ascii=False,indent=2))
        note=("ChipPilot v0.8 · "+r["status"]+"\n请完整解压，在嘉立创专业版打开 "+r["project"]+
              "\n双击 review.html 复盘，查看 report.json 中的警告。\n仅完成本地检查，未作生产签核。")
        if r.get("mode")=="inspect":
            note="ChipPilot v0.8 · 只读体检报告包。双击 review.html 检查网络差异和飞线。未包含工程原件，未作生产签核。"
        archive.writestr("ChipPilot/先读我.txt",note.encode("utf-8-sig"))
    return r


def bundle(job):
    data=io.BytesIO()
    with zipfile.ZipFile(data,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        verify(job,archive)
    return data.getvalue()



def main():
    import argparse
    parser=argparse.ArgumentParser(description="核对 ChipPilot 工程文件与导出清单")
    parser.add_argument("folder",type=Path,help="已解压的交付目录或本机 PCB 任务目录")
    args=parser.parse_args()
    try:
        report=verify(args.folder.resolve(strict=True))
    except (ValueError,OSError,KeyError,TypeError,AttributeError) as exc:
        print("校验失败",exc)
        return 1
    print("文件与清单一致",report["source"],report["status"])
    print("此操作不重跑 DRC，也不证明来源或生产条件。")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
