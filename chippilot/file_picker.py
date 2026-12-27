"""Opt-in local file dialog. Keep Tk on its own process's main thread."""
import json
from pathlib import Path
import subprocess
import sys
import threading

TYPES={"file":("选择网表或嘉立创工程",(".json",".net",".netlist",".eprj2",".eprj3",".epro2")),
       "ioc":("选择 STM32CubeMX 配置",(".ioc",)),
       "rules":("选择 PCB 规则",(".json",))}
_LOCK=threading.Lock()


def pick(kind):
    if kind not in TYPES:
        raise ValueError("不支持的文件选择类型")
    if not _LOCK.acquire(blocking=False):
        raise ValueError("已有选择窗口，请先完成选取")
    try:
        result=subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),kind],
                              capture_output=True,timeout=180)
        if result.returncode:
            raise ValueError("本机无法显示文件选择窗口，可粘贴完整路径")
        selected=json.loads(result.stdout)
        if selected and (selected.replace("\\","/").startswith("//") or
                         Path(selected).suffix.lower() not in TYPES[kind][1] or
                         not Path(selected).is_absolute() or not Path(selected).is_file()):
            raise ValueError("请选择本机支持的文件")
        return selected
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ValueError("选择窗口已超时或不可用，请重试或输入文件路径") from exc
    finally:
        _LOCK.release()


if __name__=="__main__":
    from tkinter import Tk,filedialog
    title,extensions=TYPES[sys.argv[1]]
    root=Tk()
    root.withdraw()
    try:
        root.attributes("-topmost",True)
        path=filedialog.askopenfilename(parent=root,title=title,
            filetypes=[("ChipPilot",tuple("*"+ext for ext in extensions))])
        print(json.dumps(str(path) if path else ""))
    finally:
        root.destroy()

