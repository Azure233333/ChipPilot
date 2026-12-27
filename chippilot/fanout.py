"""Symmetric, pitch-changing bus escapes on one layer. All ports are grid nodes."""


def centered_lanes(group, points, step):
    pairs = []
    for name in group["nets"]:
        ends = [next((p[:2] for p in ports if p[2] == 1), None) for ports in points[name]]
        if len(ends) != 2 or None in ends:
            raise ValueError(name + " 扇出组需两个可在顶层连接的端点")
        pairs.append(ends)
    # Find opposing pin rows, regardless of pad enumeration or travel direction.
    for axis in (0, 1):
        rows = [sorted(pair, key=lambda p: p[axis]) for pair in pairs]
        bounds = {tuple(p[axis] for p in pair) for pair in rows}
        if len(bounds) != 1:
            continue
        lo, hi = bounds.pop()
        if hi <= lo:
            continue
        start, end = ([pair[i][1-axis] for pair in rows] for i in (0, 1))
        if start[0]+start[-1] != end[0]+end[-1]:
            continue
        direction = 1 if start[1] > start[0] else -1
        def pitch(row, target):
            return all(abs((b-a)*direction*step-target) < 1e-6 for a,b in zip(row,row[1:]))
        if not any(pitch(start,a) and pitch(end,b) for a,b in
                   ((group["pitch"],group["endPitch"]),(group["endPitch"],group["pitch"]))):
            continue
        lanes = []
        for a,b in zip(start,end):
            run = abs(b-a)
            lead = (hi-lo-run)//2
            if lead < 1:
                raise ValueError("扇出通道太短，无法保留两端直线段")
            lane = []
            for t in range(hi-lo+1):
                offset = a + (1 if b>a else -1)*min(max(0,t-lead),run)
                lane.append((lo+t,offset,1) if axis==0 else (offset,lo+t,1))
            lanes.append(lane)
        return lanes
    raise ValueError("扇出组需要两排同向、中心对齐且符合指定节距的焊盘")

