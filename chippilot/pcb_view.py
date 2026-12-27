"""Offline copper detail viewer driven entirely by the reopened PCB."""
import json
from pathlib import Path


def board(title,pcb,report,bounds):
    return dict(title=title,tracks=pcb["tracks"],bevels=pcb["bevels"],
                drops=pcb["teardrops"],pads=pcb["padGeometry"],bounds=bounds,
                vias=pcb["drills"],corners=report["layoutAudit"]["corners"],
                top=report["screening"]["routing"]["topSignalPercent"],
                nets=report["nets"],drc=len(report["pcbDRC"]),unrouted=report["unrouted"])


def save(dest,boards):
    data=json.dumps(boards,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    template=Path(__file__).with_name("pcb_view.html").read_text(encoding="utf8")
    dest.write_text(template.replace("=DATA;", "="+data+";"),encoding="utf8")

