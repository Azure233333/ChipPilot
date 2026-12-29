"""ChipPilot command line. All engineering data is read-only."""
import argparse
import http.client
import json
from pathlib import Path
import sys

from .board import NETLIST, PINMAP, PROFILE, HEADER, compare, read_board, require, snapshot
from .engine import Firmware, report
from .report import html
from .reviewer import explain


def new_file(path, body):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(body)


def output_folder(path):
    path.mkdir(parents=True, exist_ok=False)
    return path


def show(data):
    print("ChipPilot 芯航 v1.2 | STM32 软硬件工程对账 | R1 离线推演 | 实物检测用 python -m chippilot.hardware")
    print(f"底板 {len(data['components'])} 个器件，U1 引脚表来自外接开发板参考")
    for pin in data["pins"]:
        if pin["role"] != "on_dev_board_power_reference":
            print(f"  {pin['header']}  {pin['net']:12}  U1.{pin['pin']}  {pin['name']}")
    if data["sensor_lines_open"]:
        print("警告 | 传感器线路未闭合", ", ".join(data["sensor_lines_open"]))
    case = data["current"]
    for item in data["steps"] or [case]:
        pred = item["prediction"]
        print(f"{item.get('title', item['state'])} | JP1 {item['position']} | "
              f"{item['output']} -> {item['connected'] or '断开'} | 读取 {item['reads']} | "
              f"{pred['result']} ({pred['checks']})")
    print(case["advice"])
    if case["patch"]:
        print(case["patch"], end="")
    if "review" in data:
        print("本机模型意见（仅供审阅）", data["review"]["comment"])


def arguments(argv):
    parser = argparse.ArgumentParser(prog="python -m chippilot",
                                     description="芯航 R1 原理图网表与 HAL 引脚核对")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, summary in [("demo", "四步回环推演"), ("check", "检查声明接线与固件"),
                          ("export", "确认后在新目录生成头文件"), ("diff", "比较两版工程数据")]:
        p = sub.add_parser(name, help=summary)
        p.add_argument("--netlist", type=Path, default=NETLIST, help="新网表")
        p.add_argument("--pinmap", type=Path, default=PINMAP, help="新 U1 引脚表")
        p.add_argument("--out", type=Path, required=name == "export", help="不存在的新目录")
        if name == "diff":
            p.add_argument("--old-netlist", type=Path, default=NETLIST)
            p.add_argument("--old-pinmap", type=Path, default=PINMAP)
            continue
        p.add_argument("--profile", type=Path, default=PROFILE)
        p.add_argument("--firmware", type=Path, default=HEADER, help="基准 cp_map.h")
        if name != "demo":
            p.add_argument("--jp1", required=True, choices=["1-2", "2-3", "open"])
        if name == "export":
            p.add_argument("--confirm", action="store_true", required=True,
                           help="已核对差异，允许导出到新目录")
        if name == "check":
            p.add_argument("--local-model", help="可选，仅请求本机模型解释检查结果")
            p.add_argument("--port", type=int, default=11434)
    return parser.parse_args(argv)


def main(argv=None):
    args = arguments(argv)
    if args.command == "diff":
        changes = compare(snapshot(args.old_netlist, args.old_pinmap), snapshot(args.netlist, args.pinmap))
        text = json.dumps(changes, indent=2, ensure_ascii=False)
        print(text if changes else "未发现已比较字段的差异")
        if args.out:
            new_file(output_folder(args.out) / "changes.json", text + "\n")
        return 0

    board = read_board(args.netlist, args.pinmap, args.profile)
    fw = Firmware.read(args.firmware)
    demo = args.command == "demo"
    position = "2-3" if demo else args.jp1
    data = report(board, fw, position, demo)
    case = data["current"]
    if args.command == "check" and args.local_model:
        data["review"] = explain(case, args.local_model, args.port)
    show(data)
    if args.command == "export":
        require(case["state"] != "OPEN", "JP1 断开，禁止导出")
    if args.out:
        dest = output_folder(args.out)
        new_file(dest / "report.json", json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        new_file(dest / "report.html", html(data))
        if case["patch"]:
            new_file(dest / "cp_map.diff", case["patch"])
        if args.command == "export":
            new_file(dest / "cp_map.h", Firmware.from_board(board, position).render())
            print("已导出 cp_map.h，原文件保持不变")
        print("报告目录", dest)
    return int(args.command == "check" and case["state"] != "MATCH")


def cli():
    try:
        return main()
    except FileExistsError:
        print("输出目录已存在，请指定新目录以保留历史记录。", file=sys.stderr)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError,
            http.client.HTTPException, RecursionError) as err:
        print(f"未完成，请核对输入或本机服务。{err}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(cli())
