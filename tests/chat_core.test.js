// Dialogue core tests for ChipPilot v0.5 (Node 18+; no dependencies).
// Run from the project root:  node --test tests/chat_core.test.js
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..");
const core = require(path.join(ROOT, "chippilot", "chat_core.js"));
const data = JSON.parse(fs.readFileSync(path.join(ROOT, "examples", "chat", "chat-data.json"), "utf8"));
const FW = { old: "旧固件", new: "新固件" };
const POS = { "1-2": "1-2", "2-3": "2-3", "open": "open" };

function engine() { return core.createEngine(data); }

test("only explicit hardware commands start a scan or loopback", () => {
  for (const text of ["重新检测", "请帮我检测实物", "再检测一次", "扫描串口", "detect hardware"]) {
    assert.equal(core.hardwareIntent(text), "detect", text);
  }
  for (const text of ["运行实测", "实测一下", "请帮我测一下板子", "run measurement"]) {
    assert.equal(core.hardwareIntent(text), "measure", text);
  }
  assert.equal(core.hardwareIntent("连接诊断"), "diagnose");
  assert.equal(core.hardwareIntent("下一步怎么实测？"), null);
  assert.equal(core.hardwareIntent("JP1 改到 2-3"), null);
});

test("asking about a reading, wiring or status does not drive PB0", () => {
  for (const text of ["读取实测", "上次实测", "实测结果", "实测了吗？"]) {
    assert.equal(core.hardwareIntent(text), "last", text);
  }
  for (const text of ["板子在线吗", "实物状态", "上次检测", "实物接好了"]) {
    assert.equal(core.hardwareIntent(text), "status", text);
  }
  for (const text of ["如何运行实测？", "请不要检测实物", "没让你运行实测", "为什么检测硬件失败", "do not scan hardware", "实测？"]) {
    assert.ok(!["measure", "detect"].includes(core.hardwareIntent(text)), text);
  }
});

test("simulation commands cannot start real hardware", () => {
  assert.equal(core.hardwareIntent("运行模拟回环", true), "measure");
  assert.equal(core.hardwareIntent("检测模拟设备", true), "detect");
  assert.equal(core.hardwareIntent("运行模拟回环", false), "skip");
  assert.equal(core.hardwareIntent("检测模拟设备", false), "skip");
});

function cards(reply) {
  return (reply.replies || []).reduce((all, m) => all.concat(m.cards || []), []);
}

function allText(reply) {
  return (reply.replies || []).map((m) => m.text || "").join("\n");
}

function findCard(reply, kind) {
  return cards(reply).find((c) => c.kind === kind);
}

function viewOf(eng) {
  const v = eng.getView();
  return { jp1: v.jp1, firmware: v.firmware, state: v.state, result: v.result, checks: v.checks, pending: v.pending, exported: v.exported, lastExport: v.lastExport };
}

test("bundle covers the six declarations and matches the v0.1 outcomes", () => {
  assert.equal(data.meta.version, "v0.5");
  assert.equal(data.schema, "chippilot.chat/1");
  const expected = {
    "1-2|old": ["MATCH", "CP_PASS", 10],
    "1-2|new": ["CHANGE", "CP_HIGH_MISMATCH", 2],
    "2-3|old": ["CHANGE", "CP_HIGH_MISMATCH", 2],
    "2-3|new": ["MATCH", "CP_PASS", 10],
    "open|old": ["OPEN", "CP_HIGH_MISMATCH", 2],
    "open|new": ["OPEN", "CP_HIGH_MISMATCH", 2],
  };
  for (const [key, want] of Object.entries(expected)) {
    const a = data.analysis[key];
    assert.equal(a.state, want[0], key);
    assert.equal(a.prediction.result, want[1], key);
    assert.equal(a.prediction.checks, want[2], key);
    assert.equal(a.firmware, key.split("|")[1], key);
  }
  assert.equal(Object.keys(data.analysis).length, 6);
  assert.equal(Object.keys(data.exports).length, 2);
  assert.deepEqual(Object.keys(data.exports).sort(), ["1-2|new", "2-3|old"]);
  const demo = data.demo.steps.map((s) => [s.position, s.reads, s.state, s.prediction.result, s.prediction.checks]);
  assert.deepEqual(demo, [
    ["1-2", "PB1", "MATCH", "CP_PASS", 10],
    ["open", "PB1", "OPEN", "CP_HIGH_MISMATCH", 2],
    ["2-3", "PB1", "CHANGE", "CP_HIGH_MISMATCH", 2],
    ["2-3", "PA7", "MATCH", "CP_PASS", 10],
  ]);
  assert.equal(data.demo.steps.length, 4);
});

test("export artifacts are complete and correspond to the declared wiring", () => {
  const a = data.exports["2-3|old"];
  assert.deepEqual(a.files.map((f) => f.name), ["cp_map.h", "cp_map.diff", "review.json"]);
  const header = a.files[0].content;
  assert.match(header, /ChipPilot v0\.3/);
  assert.match(header, /#define CP_IN_PORT GPIOA/);
  assert.match(header, /#define CP_IN_PIN GPIO_PIN_7/);
  assert.match(a.files[1].content, /-+#define CP_IN_PORT GPIOB/);
  assert.match(a.files[1].content, /\+#define CP_IN_PORT GPIOA/);
  const review = JSON.parse(a.files[2].content);
  assert.equal(review.mode, "check");
  assert.equal(review.current.state, "CHANGE");
  assert.equal(review.current.connected, "PA7");
  assert.equal(review.current.reads, "PB1");
  assert.equal(review.current.prediction.result, "CP_HIGH_MISMATCH");

  const b = data.exports["1-2|new"];
  const h2 = b.files[0].content;
  assert.match(h2, /#define CP_IN_PORT GPIOB/);
  assert.match(h2, /#define CP_IN_PIN GPIO_PIN_1/);
  assert.match(b.files[1].content, /-+#define CP_IN_PORT GPIOA/);
  assert.match(b.files[1].content, /\+#define CP_IN_PORT GPIOB/);
  assert.equal(JSON.parse(b.files[2].content).current.reads, "PA7");
  assert.equal(JSON.parse(b.files[2].content).current.connected, "PB1");
});

test("greeting asks for JP1 and does not guess", () => {
  const eng = engine();
  const g = eng.greeting();
  assert.match(g.text, /JP1/);
  assert.deepEqual(viewOf(eng), { jp1: null, firmware: "old", state: "IDLE", result: null, checks: 0, pending: false, exported: false, lastExport: null });
  const labels = g.suggestions.map((s) => s.label);
  assert.ok(labels.some((x) => x.includes("1-2")));
  assert.ok(labels.some((x) => x.includes("2-3")));
  assert.ok(labels.some((x) => x.includes("演示")));
});

test("checking before declaring JP1 asks for the jumper instead of checking", () => {
  const eng = engine();
  const r = eng.submit("检查一下");
  assert.match(allText(r), /JP1/);
  assert.equal(cards(r).length, 0);
  assert.equal(viewOf(eng).state, "IDLE");
});

test("1-2 with the baseline firmware matches and passes 10 samples", () => {
  const eng = engine();
  const r = eng.submit("JP1 接在 1-2");
  assert.deepEqual(viewOf(eng), { jp1: "1-2", firmware: "old", state: "MATCH", result: "CP_PASS", checks: 10, pending: false, exported: false, lastExport: null });
  assert.equal(findCard(r, "analysis").case.connected, "PB1");
  assert.equal(findCard(r, "analysis").case.reads, "PB1");
  assert.equal(findCard(r, "diff"), undefined);
  assert.match(allText(r), /10 次采样全部通过/);
  assert.ok(r.replies[0].suggestions.length >= 2);
});

test("moving JP1 to 2-3 with old firmware shows mismatch and a reviewable two-line diff", () => {
  const eng = engine();
  const r = eng.submit("JP1 改到 2-3 了");
  assert.deepEqual(viewOf(eng), { jp1: "2-3", firmware: "old", state: "CHANGE", result: "CP_HIGH_MISMATCH", checks: 2, pending: true, exported: false, lastExport: null });
  assert.equal(findCard(r, "analysis").case.connected, "PA7");
  assert.equal(findCard(r, "analysis").case.reads, "PB1");
  const d = findCard(r, "diff");
  assert.ok(d, "diff card exists");
  assert.equal(d.actions.length, 2);
  assert.equal(d.actions[0].send, "确认并导出 cp_map.h");
  assert.equal(d.actions[1].send, "先不导出");
  assert.match(allText(r), /CP_HIGH_MISMATCH/);
  assert.ok(r.replies[0].suggestions.some((s) => s.text === "为什么读不到？"));
  // Shipped JS never edits project files; the data bundle is immutable to the engine.
  assert.equal(d.case.patch.split("\n").filter((l) => l.startsWith("+#")).length, 2);
  assert.equal(d.case.patch.split("\n").filter((l) => l.startsWith("-#")).length, 2);
});

test("why explains the stale PB1 read and avoids repeating the same chip", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  const r = eng.submit("为什么读不到？");
  const text = allText(r);
  assert.match(text, /PB1/);
  assert.match(text, /PA7/);
  assert.match(text, /第 2 次/);
  assert.match(text, /CP_HIGH_MISMATCH/);
  assert.equal(viewOf(eng).state, "CHANGE");
  const labels = r.replies[0].suggestions.map((s) => s.label);
  assert.ok(!labels.includes("为什么读不到？"));
  assert.equal(new Set(labels).size, labels.length);
  assert.ok(labels.length >= 1);
});

test("confirmation after review exports cp_map.h, diff and review.json", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  const r = eng.submit("确认并导出 cp_map.h");
  const ex = findCard(r, "export");
  assert.ok(ex, "export card");
  assert.equal(ex.key, "2-3|old");
  assert.deepEqual(ex.files.map((f) => f.name), ["cp_map.h", "cp_map.diff", "review.json"]);
  assert.match(ex.files[0].content, /CP_IN_PORT GPIOA/);
  assert.match(allText(r), /原文件没有动/);
  assert.deepEqual(viewOf(eng), { jp1: "2-3", firmware: "old", state: "CHANGE", result: "CP_HIGH_MISMATCH", checks: 2, pending: false, exported: true, lastExport: "2-3|old" });
  // The follow-up chip changes only the declared firmware, never rewrites the board state.
  const r2 = eng.submit("我已改用新固件");
  assert.deepEqual(viewOf(eng), { jp1: "2-3", firmware: "new", state: "MATCH", result: "CP_PASS", checks: 10, pending: false, exported: false, lastExport: "2-3|old" });
  assert.equal(findCard(r2, "diff"), undefined);
  assert.match(allText(r2), /10 次采样全部通过/);
});

test("export intent previews the diff; cancel clears consent and a later confirmation re-reviews first", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  let r = eng.submit("先不导出");
  assert.equal(viewOf(eng).pending, false);
  assert.match(allText(r), /先不导出/);
  r = eng.submit("确认并导出 cp_map.h");
  // No pending review after cancel => the diff is shown again, no export yet.
  assert.ok(findCard(r, "diff"));
  assert.equal(findCard(r, "export"), undefined);
  assert.equal(viewOf(eng).exported, false);
  assert.equal(viewOf(eng).pending, true);
  r = eng.submit("确认并导出");
  assert.ok(findCard(r, "export"));
  assert.equal(viewOf(eng).exported, true);
});

test("a plain export request in CHANGE state asks for confirmation, never exports in the same turn", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  eng.submit("先不导出");
  const r = eng.submit("导出");
  assert.ok(findCard(r, "diff"));
  assert.equal(findCard(r, "export"), undefined);
  assert.equal(viewOf(eng).exported, false);
});

test("matching state has nothing to export", () => {
  const eng = engine();
  eng.submit("JP1 接在 1-2");
  const r = eng.submit("确认并导出 cp_map.h");
  assert.equal(findCard(r, "export"), undefined);
  assert.match(allText(r), /没有差异/);
  assert.equal(viewOf(eng).exported, false);
});

test("open JP1 blocks export and asks for a safe rewire", () => {
  const eng = engine();
  let r = eng.submit("拔掉跳帽");
  let s = viewOf(eng);
  assert.equal(s.jp1, "open");
  assert.equal(s.state, "OPEN");
  assert.equal(s.result, "CP_HIGH_MISMATCH");
  assert.equal(findCard(r, "diff"), undefined);
  assert.match(allText(r), /接不通断路/);
  r = eng.submit("导出");
  assert.equal(findCard(r, "export"), undefined);
  assert.match(allText(r), /不能导出/);
  r = eng.submit("确认导出");
  assert.equal(findCard(r, "export"), undefined);
  s = viewOf(eng);
  assert.equal(s.exported, false);
  assert.equal(s.jp1, "open");
  r = eng.submit("我接回 1-2 了");
  s = viewOf(eng);
  assert.equal(s.jp1, "1-2");
  assert.equal(s.state, "MATCH");
});

test("invalid or ambiguous JP1 statements never change state", () => {
  const eng = engine();
  for (const text of ["JP1 短接 1-3", "1-2 和 2-3 都短接", "两个都短接"]) {
    const r = eng.submit(text);
    assert.match(allText(r), /一次只能短接一对/, text);
    assert.equal(viewOf(eng).jp1, null, text);
  }
  const cmp = eng.submit("1-2 和 2-3 有什么区别？");
  assert.match(allText(cmp), /1-2.+2-3|2-3.+1-2/);
  assert.equal(viewOf(eng).jp1, null);
});

test("JP2/JP3 chatter stays I2C chatter and does not flip JP1", () => {
  const eng = engine();
  const r = eng.submit("JP2 断开可以吗？");
  assert.equal(viewOf(eng).jp1, null);
  assert.equal(viewOf(eng).state, "IDLE");
  assert.ok(findCard(r, "i2c"));
  assert.match(allText(r), /还没有实测/);
});

test("new firmware declared while JP1 is 1-2 is a CHANGE and can be reviewed/reverted", () => {
  const eng = engine();
  eng.submit("JP1 接在 1-2");
  let r = eng.submit("改用新固件（读 PA7）");
  let s = viewOf(eng);
  assert.equal(s.firmware, "new");
  assert.equal(s.state, "CHANGE");
  assert.equal(s.result, "CP_HIGH_MISMATCH");
  assert.ok(findCard(r, "diff"));
  assert.match(findCard(r, "diff").case.patch, /CP_IN_PORT GPIOA/);
  assert.match(findCard(r, "diff").case.patch, /\+#define CP_IN_PORT GPIOB/);
  r = eng.submit("确认并导出 cp_map.h");
  assert.ok(findCard(r, "export"));
  assert.equal(viewOf(eng).lastExport, "1-2|new");
  r = eng.submit("我已按导出的头文件重新编译");
  s = viewOf(eng);
  assert.equal(s.firmware, "old");
  assert.equal(s.state, "MATCH");
  assert.equal(s.result, "CP_PASS");
  assert.equal(findCard(r, "diff"), undefined);
});

test("follow-up 'recompiled with exported header' follows the actual last export position", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  eng.submit("确认并导出 cp_map.h");
  const r = eng.submit("我已按导出的头文件重新编译");
  assert.equal(viewOf(eng).firmware, "new");
  assert.equal(viewOf(eng).state, "MATCH");
  assert.match(allText(r), /10 次采样全部通过/);
});

test("the four-step demo is read-only and keeps experiment state", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  const before = viewOf(eng);
  const r = eng.submit("先看四步演示");
  const demo = findCard(r, "demo");
  assert.ok(demo);
  assert.equal(demo.steps.length, 4);
  assert.deepEqual(demo.steps.map((s) => s.prediction.result), ["CP_PASS", "CP_HIGH_MISMATCH", "CP_HIGH_MISMATCH", "CP_PASS"]);
  assert.deepEqual(viewOf(eng), before);
  assert.ok(r.replies[0].suggestions.some((s) => s.text === "下一步怎么实测？"));
  // The footer action (not a chip) can load step 3 as the current declaration.
  const r2 = eng.submit("JP1 改到 2-3 了，固件还是旧的");
  assert.equal(viewOf(eng).firmware, "old");
  assert.equal(viewOf(eng).state, "CHANGE");
  assert.ok(findCard(r2, "diff"));
});

test("how-to / I2C / limits / pins / AI and hardware boundaries answer with the right cards", () => {
  const eng = engine();
  let r = eng.submit("下一步怎么实测？");
  assert.ok(findCard(r, "checklist"));
  assert.match(allText(r), /断电/);

  r = eng.submit("I²C 和传感器呢？");
  assert.ok(findCard(r, "i2c"));
  assert.match(allText(r), /还没有实测/);
  assert.equal(viewOf(eng).jp1, null);

  r = eng.submit("哪些引脚不能用？");
  const text = allText(r);
  for (const p of ["PA13", "PA14", "PA15", "PB3", "PB4", "PB2", "PA11", "PA12"]) assert.match(text, new RegExp(p));
  assert.match(text, /busy_gpio/);
  assert.match(text, /R3/);

  r = eng.submit("排针速查");
  assert.ok(findCard(r, "pins"));
  assert.match(allText(r), /不是开发板排针位置/);

  r = eng.submit("能直接烧录吗？");
  assert.match(allText(r), /不自动烧录/);
  assert.equal(findCard(r, "export"), undefined);

  r = eng.submit("实物到货了吗？");
  assert.match(allText(r), /台架实测.*PB1.*CP_PASS/);
  assert.match(allText(r), /无法判断当前设备/);
  assert.match(allText(r), /还没有实测/);
  assert.match(allText(r), /PCB/);

  r = eng.submit("你能做什么？");
  assert.match(allText(r), /接线声明/);
  assert.match(allText(r), /确认后/);
});

test("unsupported pins and hardware edits are refused without changing state", () => {
  const eng = engine();
  eng.submit("JP1 接在 1-2");
  const before = viewOf(eng);
  let r = eng.submit("把 JP1 改到 PA6");
  assert.match(allText(r), /PA6/);
  assert.deepEqual(viewOf(eng), before);
  r = eng.submit("R3 换成 0Ω 吧");
  assert.match(allText(r), /R3/);
  assert.match(allText(r), /1 kΩ/);
  assert.deepEqual(viewOf(eng), before);
  r = eng.submit("换成 STM32G030C8T6 呢？");
  assert.match(allText(r), /STM32F103C8T6|G030/);
  assert.deepEqual(viewOf(eng), before);
});

test("greetings, thanks, small affirmations and unknown text stay useful", () => {
  const eng = engine();
  let r = eng.submit("你好");
  assert.match(allText(r), /JP1/);
  eng.submit("JP1 接在 1-2");
  r = eng.submit("谢谢");
  assert.match(allText(r), /不客气/);
  r = eng.submit("嗯嗯");
  assert.match(allText(r), /我在/);
  r = eng.submit("今天天气不错");
  assert.match(allText(r), /还没听懂/);
  assert.ok(r.replies[0].suggestions.length >= 2);
});

test("only the generic fallback reply is marked as an AI candidate", () => {
  const eng = engine();
  let r = eng.submit("今天天气不错");
  assert.equal(r.replies[0].aiCandidate, true);
  r = eng.submit("JP1 接在 1-2");
  assert.notEqual(r.replies[0].aiCandidate, true);
  r = eng.submit("为什么读不到？");
  assert.notEqual(r.replies[0].aiCandidate, true);
  r = eng.submit("今天天气不错");
  assert.equal(r.replies[0].aiCandidate, true);
});

test("reset starts from a clean slate and the reset reply is flagged for the UI", () => {
  const eng = engine();
  eng.submit("JP1 改到 2-3 了");
  eng.submit("确认并导出 cp_map.h");
  const r = eng.submit("重新开始");
  assert.equal(r.reset, true);
  assert.ok(findCard(r, "welcome"));
  assert.deepEqual(viewOf(eng), { jp1: null, firmware: "old", state: "IDLE", result: null, checks: 0, pending: false, exported: false, lastExport: null });
  assert.equal(eng.reset(), undefined);
  assert.equal(eng.getView().state, "IDLE");
});

test("all suggested chips produce a readable reply and never throw", () => {
  let count = 0;
  for (const jp1 of ["1-2", "2-3", "open"]) {
    for (const fw of ["old", "new"]) {
      const eng = engine();
      const r1 = eng.submit(jp1 === "1-2" ? "JP1 接在 1-2" : jp1 === "2-3" ? "JP1 改到 2-3 了" : "把跳帽拔掉，JP1 现在是 open");
      if (fw === "new") eng.submit("改用新固件（读 PA7）");
      const texts = new Set();
      (r1.replies[0].suggestions || []).forEach((s) => texts.add(s.text));
      // Include whatever the latest reply (after optional firmware change) offers.
      const state = eng.getView();
      if (state.state === "CHANGE") {
        // chip suggestions plus the two diff actions
        texts.add("先看四步演示");
        texts.add("下一步怎么实测？");
      }
      for (const text of texts) {
        if (text === "为什么读不到？" || text.startsWith("我接回") || text.startsWith("我改到") || text.startsWith("拔掉") || text.startsWith("改到") || text.startsWith("把 JP1")) continue;
        const eng2 = engine();
        if (state.jp1) eng2.submit(state.jp1 === "1-2" ? "JP1 接在 1-2" : state.jp1 === "2-3" ? "JP1 改到 2-3 了" : "把跳帽拔掉，JP1 现在是 open");
        if (state.firmware === "new") eng2.submit("改用新固件（读 PA7）");
        const reply = eng2.submit(text);
        assert.ok(reply.replies.length > 0, text);
        assert.ok(reply.replies[0].text.length > 0, text);
        count++;
      }
    }
  }
  assert.ok(count > 0);
});
