"""Size a rectangular board for the installed parts, in millimetres and mil."""
import math
import re

from .placement import turn

MIL_MM = 0.0254
# Conservative half-width and half-height (mil), rounded up from the local
# Pro library's measured pad envelopes. Include the body when it extends further.
HALF = {"U1":(197,197),"U2":(60,60),"U3":(100,138),"J2":(86,50),
        "J":(184,50),"C":(68,28),"R":(62,28),"LED":(60,28),"SW":(111,60)}
SIZE = re.compile(r"(?<![\d.\-])(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米)?\s*[×xX*＊乘]\s*"
                  r"(\d+(?:\.\d+)?)\s*(mm|cm|毫米|厘米)?(?![\d.])",re.I)


def request(text):
    """Extract explicit board dimensions without mistaking an OLED resolution for a PCB."""
    matches=[]
    for m in SIZE.finditer(text):
        before=text[max(0,m.start()-16):m.start()]
        board=re.search(r"(?:板框|板子|板卡|板尺寸|开发板|核心板|pcb|外形|尺寸|大小|长宽)[为约是限定在：:\s]*$",before,re.I)
        if re.search(r"(?:oled|屏幕|分辨率|点阵|显示屏|屏)(?:尺寸|大小|分辨率)?[为约是：:\s]*$",before,re.I):
            continue
        if not board and re.search(r"oled|屏幕|分辨率|点阵|显示屏",before,re.I):
            continue
        if not board and not (m[2] or m[4]):
            continue
        if re.match(r"\s*(?:像素|px|点阵)",text[m.end():],re.I):
            continue
        if re.match(r"\s*(?:mil|英寸|inch|in\b)",text[m.end():],re.I):
            raise ValueError("请用毫米或厘米表示板框宽度和高度")
        def to_mm(n,unit):
            return round(float(n)*(10 if unit.lower() in ("cm","厘米") else 1),4)
        dims=[to_mm(m[1],m[2] or m[4] or "mm"),to_mm(m[3],m[4] or m[2] or "mm")]
        validate_size(dims)
        if dims not in matches:
            matches.append(dims)
    if len(matches)>1:
        raise ValueError("出现多组不同板框尺寸，请只指定一组宽 × 高")
    if matches:
        return matches[0]
    if re.search(r"(?:板框|板尺寸|pcb尺寸|板子大小).{0,6}\d+\s*(?:mm|cm|毫米|厘米|mil|英寸)",text,re.I):
        raise ValueError("固定板框请同时写宽和高，例如 40 × 50 mm")
    return None


def validate_size(size):
    if (type(size) is not list or len(size)!=2 or
            any(type(v) not in (int,float) or not 5<=v<=120 for v in size)):
        raise ValueError("固定尺寸应为两个 5 至 120 mm 的数值")


def _extent(ref,angle):
    typ=ref if ref in HALF else ref.rstrip("0123456789")
    w,h=HALF[typ]
    return (h,w) if angle%180 else (w,h)


def fit(data,positions,rotations):
    """Choose a board for this placement. Keep net order and 10 mil routing phase."""
    target=data.get("sizeMm")
    if target is not None:
        validate_size(target)
    density=len(positions)
    dense="LED4" in positions
    compact=data.get("profile")=="core"
    margin=85 if compact else 95 if density<20 else 110 if density<26 else 125
    if "J4" in positions:
        margin=max(margin,115)
    width,height=(v/MIL_MM for v in target) if target else (0,0)
    def option(angle):
        points={}
        boxes=[]
        for r,pos in positions.items():
            x,y=turn(*pos,angle)
            points[r]=(x,y)
            w,h=_extent(r,rotations[r]+angle)
            boxes.append((x-w,y-h,x+w,y+h))
            if dense and r.startswith("LED"):
                boxes.append((x+85,y-24,x+231,y+24))
        xmin=min(b[0] for b in boxes)
        ymin=min(b[1] for b in boxes)
        xmax=max(b[2] for b in boxes)
        ymax=max(b[3] for b in boxes)
        # At least 65 mil around bodies per the floorplanner plus routing
        # reserve and enough room to snap translations to 10 mil.
        need=[xmax-xmin+2*margin+10,ymax-ymin+2*margin+10]
        mm=[math.ceil(v*MIL_MM) for v in need]
        if target and (width<need[0] or height<need[1]):
            return None,mm
        bounds=[round(v/MIL_MM,4) for v in (target or mm)]
        dx=10*round((bounds[0]-xmax-xmin)/20)
        dy=10*round((bounds[1]-ymax-ymin)/20)
        for ref,(x,y) in points.items():
            positions[ref]=[x+dx,y+dy]
            rotations[ref]=(rotations[ref]+angle)%360
        clearance=min(xmin+dx,ymin+dy,bounds[0]-xmax-dx,bounds[1]-ymax-dy)
        if clearance+0.001<margin:
            raise ValueError("板边空间不足")
        return dict(bounds=bounds,mm=list(target or mm),minimumMm=mm,rotation=angle,
                    mode="fixed" if target else "auto",count=density,
                    reserveMil=margin,clearanceMm=round(clearance*MIL_MM,2)),mm
    chosen,minimum=option(0)
    if not chosen and not dense:
        chosen,_=option(90)
    if not chosen:
        raise ValueError(f"指定尺寸放不下当前分区与净距。建议采用 {minimum[0]} × {minimum[1]} mm 或去掉尺寸让程序自动定板框")
    return chosen
