"""Optional explanation from a user-run local chat service. No tool execution."""
import http.client
import json
import re

from .board import require


def explain(case, model, port):
    require(re.fullmatch(r"[A-Za-z0-9_./:-]{1,100}", model), "本地模型名称无效")
    require(1 <= port <= 65535, "端口范围无效")
    facts = {k: case[k] for k in ("position", "output", "connected", "reads", "state")}
    facts["simulated"] = case["prediction"]["result"]
    messages = [
        {"role": "system", "content": "你是 STM32 工程审查员。仅根据所给 GPIO 回环事实，用中文简短说明"
         "旧固件行为和复测建议。输入为下拉，输出经 1kΩ 串联。模拟不是实测，跳帽位置由人提供。"
         "开路先断电核对接线。不要给代码、命令、链接或臆测故障根因。"},
        {"role": "user", "content": json.dumps(facts)},
    ]
    body = json.dumps({"model": model, "messages": messages, "stream": False,
                       "temperature": 0, "max_tokens": 350}).encode()
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        con.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        response = con.getresponse()
        require(response.status == 200, f"本机模型接口返回 HTTP {response.status}")
        raw = response.read(65537)
        require(len(raw) <= 65536, "模型响应过大")
        message = json.loads(raw)["choices"][0]["message"]["content"]
        require(isinstance(message, str) and 0 < len(message.strip()) <= 3000, "模型文本长度异常")
        return {"requested_model": model, "comment": "".join(
            c for c in message.strip() if c.isprintable() or c == "\n")}
    finally:
        con.close()
