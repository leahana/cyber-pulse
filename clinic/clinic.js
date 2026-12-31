"use strict";
const cfg = [/*CLINIC_DATA*/][0];
const $ = id => document.getElementById(id);
const signals = cfg.signals.map(s => ({ ...s, rx: new RegExp(s.match, "i") }));
const paths = cfg.paths.map(([tag, rx]) => [tag, new RegExp(rx, "i")]);
const examples = {
  space: "安装中断。Error 0x80070070",
  restart: "Kernel-Power Event ID 41\n系统意外重新启动",
  dns: "WinHTTP Error 12007\nConnection timed out"
};
let ticket = 0;
let selected = [], result = "", current = [], imported = null, demo = false;

function emptyOutput() {
  ticket++;
  result = "";
  current = [];
  $("commands").replaceChildren();
  for (const id of ["summary", "warning", "next", "share", "feedback"]) $(id).hidden = true;
  for (const id of ["summary", "notice", "warning", "issue"]) $(id).textContent = "";
  $("badge").textContent = "离线预览";
  $("headline").textContent = "先找一条具体线索";
  $("answer").textContent = "选一个示例，或填入自己的报错和容量。这里会给出第一步建议，并生成能发给机器人的短指令。";
}
function tab(disk, carry = false) {
  emptyOutput();
  imported = null;
  for (const id of ["total", "free", "after"]) $(id).value = "";
  if (!carry) {
    selected = [];
    demo = false;
  }
  $("raw").value = "";
  $("logTab").setAttribute("aria-pressed", String(!disk));
  $("driveTab").setAttribute("aria-pressed", String(disk));
  $("logForm").hidden = disk;
  $("diskForm").hidden = !disk;
}
function reset() {
  for (const id of ["logs", "jsonFiles"]) $(id).value = "";
  tab(false);
}
$("reset").onclick = reset;
$("logTab").onclick = () => tab(false);
$("driveTab").onclick = () => tab(true);
$("inspect").onclick = () => {
  tab(true, true);
  if (demo) sampleDrive();
  else $("total").focus();
};
$("raw").oninput = () => { emptyOutput(); demo = false; selected = []; };
for (const id of ["total", "free", "after"]) $(id).oninput = () => {
  emptyOutput();
  if (demo) {
    selected = [];
    for (const other of ["total", "free", "after"]) if (id !== other) $(other).value = "";
  }
  if (id !== "after") {
    imported = null;
    $("after").value = "";
  } else if (imported) {
    imported.notes = [];
  }
  demo = false;
};

function copyRow(text) {
  const row = document.createElement("div"), code = document.createElement("code"), button = document.createElement("button");
  code.textContent = text;
  button.textContent = "复制";
  row.className = "cmd";
  row.append(code, button);
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      $("notice").textContent = "已复制这一条，请确认后再粘贴。";
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const sel = getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      $("notice").textContent = "已选中这段文字，请手动复制。";
    }
  };
  return row;
}
function show(title, advice, summary, commands, warning = "") {
  result = summary;
  current = commands;
  $("badge").textContent = demo ? "示例数据" : "本地分析";
  $("headline").textContent = title;
  $("answer").textContent = advice;
  $("warning").textContent = warning;
  $("warning").hidden = !warning;
  $("share").hidden = $("feedback").hidden = false;
  $("commands").replaceChildren(...commands.map(copyRow));
  if (matchMedia("(max-width:790px)").matches) {
    document.querySelector(".output").scrollIntoView({block:"start"});
  }
}
function finish(done) {
  const label = done ? "解决了" : "还没好";
  $("summary").hidden = false;
  $("summary").textContent = done ? "已按你的反馈结案。若再次出现，记下复现操作。"
    : "求助小结 · 请自行补充后转给协助者";
  if (!done) $("summary").append(copyRow(result + "\n出错前做了什么 ____\n复现频率 ____\n已经试过 ____"));
  $("commands").replaceChildren(...[...current, "/clinic " + label].map(copyRow));
}
$("solved").onclick = () => finish(true);
$("pending").onclick = () => finish(false);

function signalCmd() {
  return "/clinic 线索 " + (selected.map(s => s.id).join(" ") || "unknown");
}
function analyzeLog(text, sample = false) {
  emptyOutput();
  if (text.length > 16000 && $("raw").value)
    throw Error("输入过长，请选择日志文件，或只贴错误附近的片段。");
  $("raw").value = "";
  selected = [];
  demo = sample;
  if (!text.trim()) throw Error("请先填入一条错误信息，或选择日志文件。");
  selected = signals.filter(s => s.rx.test(text)).slice(0, 3);
  const [first, ...extra] = selected;
  const summary = selected.map(s => s.title).join("、") || "错误原因待确认";
  const notes = extra.length ? "同时发现" + extra.map(s => s.title).join("、") + "，请对照发生顺序。" : "";
  show(first ? first.title : "暂时没有足够线索",
    first ? first.advice : "请在本机核对发生问题前后的错误码。记下使用的软件、操作和复现频率，再交给人工排查。",
    summary, [signalCmd()], notes);
  $("next").hidden = first?.id !== "space";
}
function attempt(fn) {
  try { fn(); }
  catch (e) { $("issue").textContent = e.message; }
}
$("checkLog").onclick = () => attempt(() => analyzeLog($("raw").value));
for (const el of document.querySelectorAll("[data-example]"))
  el.onclick = () => { reset(); analyzeLog(examples[el.dataset.example], true); };

// 容量在计算时统一转为百分之一 GB 的整数，避免对比时产生浮点尾差。
function units(value) {
  const input = String(value).trim();
  if (!/^[0-9]{1,7}(?:\.[0-9]{1,2})?$/.test(input))
    throw Error("请填有效的 GB 数值，最多两位小数。");
  return Math.round(Number(input) * 100);
}
function decimal(n) { return (n / 100).toFixed(2); }
function diskAnalysis() {
  emptyOutput();
  const total = units($("total").value), free = units($("free").value);
  const after = $("after").value.trim() ? units($("after").value) : null;
  if (total <= 0 || free > total || after > total)
    throw Error("总容量须大于零，且可用空间不能超过总容量。");
  const labels = selected.map(s => s.title);
  const hints = imported?.hints ?? [];
  const commands = selected.length ? [signalCmd()] : [];
  commands.push("/clinic C盘 " + total / 100 + " " + free / 100 + hints.map(([k, size]) => " " + k + "=" + decimal(size)).join(""));
  const first = "初次可用 " + decimal(free) + " / " + decimal(total) + " GB";
  const change = after === null ? "" : "可用 " + decimal(free) + " → " + decimal(after) + " GB，净变化 " + (after >= free ? "+" : "") + decimal(after - free) + " GB";
  let title, advice = [];
  if (after !== null) {
    commands.push("/clinic 复查 " + total / 100 + " " + after / 100);
    title = "复查 · " + (after >= free ? "+" : "") + decimal(after - free) + " GB";
    advice.push(change + "。", cfg.review);
  } else {
    title = "C 盘可用 " + (100 * free / total).toFixed(1) + "%";
    advice.push(first + "。", free * 10 < total ? "低于本工具 10% 提醒线。" : "还需核对本次操作需要的空间。", cfg.storage);
  }
  if (hints.length)
    advice.push("初诊各类最大单项（不等于可清理量）\n" + hints.map(([k, n]) => cfg.buckets[k].label + " " + decimal(n) + " GB").join(" · "));
  const note = [...(imported?.notes ?? [])];
  if (after === null) note.push("稍后在上方补填复查容量即可比较，必须是同一台电脑。");
  const summary = [...labels, "C 盘" + (change || first)].join(" · ");
  show(title, advice.join("\n"), summary, commands, note.join("\n"));
}
function sampleDrive() {
  imported = null;
  demo = true;
  $("total").value = "200";
  $("free").value = "3.5";
  $("after").value = "15";
  diskAnalysis();
}
$("sampleDrive").onclick = () => { selected = []; sampleDrive(); };
$("calc").onclick = () => attempt(diskAnalysis);

function largest(s, total) {
  const bag = new Map();
  function add(path, n) {
    if (typeof path !== "string" || !/^c:\\/i.test(path) || !Number.isSafeInteger(n) || n < 10*1024*1024) return;
    const found = paths.find(([,rx]) => rx.test(path.replace(/\\+$/, "")));
    if (!found) return;
    const k = found[0], size = Math.round(n * 100 / (1024 ** 3));
    if (size <= total) bag.set(k, Math.max(size, bag.get(k) || 0));
  }
  for (const [p, st] of Object.entries(s.exact_buckets ?? {})) add(p, st.bytes);
  const bd = s.breakdown ?? {};
  function scan(obj, sections) {
    for (const sec of sections) for (const item of obj[sec] ?? []) add(item.path, item.bytes);
  }
  scan(bd, ["c_root","users_root","windows","program_files","program_files_x86","program_data","driver_repo_top"]);
  for (const u of Object.values(bd.users ?? {})) scan(u, ["top","appdata_l1","local","roaming","locallow","downloads"]);
  return Array.from(bag).sort(([a,x],[b,y]) => y - x || a.localeCompare(b)).slice(0, 3);
}
function readSnapshot(text) {
  const data = JSON.parse(text);
  if (data.type !== "cdrive" || String(data.schema_version) !== "1.0" || !Array.isArray(data.drives)) throw Error();
  const cs = data.drives.filter(d => d.drive === "C:");
  if (cs.length !== 1) throw Error();
  const c = cs[0], total = units(c.total_gb), free = units(c.free_gb);
  if (total <= 0 || free > total || Math.abs(total - free - units(c.used_gb)) > 3) throw Error();
  const dUsed = data.drives.find(d => d.drive === "D:")?.used_gb;
  return { total, free, dUsed, device: data.meta?.computer, collected: Date.parse(data.collected_at),
    hints: largest(data, total), partial: !data.breakdown || !!data.scan_stats?.skipped_errors };
}
function snapshots(list) {
  const [a,b] = list.sort((x,y) => x.collected - y.collected);
  if (b && (typeof a.device !== "string" || !a.device.trim() || a.device !== b.device || a.total !== b.total || !(a.collected < b.collected)))
    throw Error("无法配对。请确认设备、总容量一致，采集时间有效且不同。");
  const notes = [];
  if (b && b.free - a.free > 100 && Number.isFinite(a.dUsed) && Number.isFinite(b.dUsed) && b.dUsed - a.dUsed > 0.5)
    notes.push("D 盘占用同时增长，可能包含迁移。");
  if (a.partial || b?.partial) notes.push("扫描有跳过项或缺少明细，不能据此判断文件是否完好。");
  notes.push("此处只核对容量和占用类别，保护目录与驱动变动需另行复核。");
  imported = {hints: a.hints, notes};
  $("total").value = a.total / 100;
  $("free").value = a.free / 100;
  $("after").value = b ? b.free / 100 : "";
  diskAnalysis();
}
async function readText(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (bytes[0] === 255 && bytes[1] === 254) return new TextDecoder("utf-16le").decode(bytes);
  if (bytes[0] === 254 && bytes[1] === 255) return new TextDecoder("utf-16be").decode(bytes);
  if (bytes.includes(0)) throw Error();
  try { return new TextDecoder("utf-8", {fatal:true}).decode(bytes); }
  catch { return new TextDecoder("gb18030", {fatal:true}).decode(bytes); }
}
async function files(el, disk) {
  const picked = Array.from(el.files);
  el.value = "";
  if (!picked.length) return;
  emptyOutput();
  if (demo) selected = [];
  demo = false;
  imported = null;
  if (disk) {
    for (const id of ["total", "free", "after"]) $(id).value = "";
  } else {
    $("raw").value = "";
    selected = [];
  }
  const id = ticket;
  const ext = disk ? /\.json$/i : /\.(log|txt)$/i;
  if (picked.length > (disk ? 2 : 1) || picked.some(f => !ext.test(f.name) || f.size > (disk ? 8 : 2)*1024*1024)) {
    $("issue").textContent = disk ? "请选择一到两份 JSON，每份上限 8 MiB。" : "请选择一份 .txt 或 .log，最大 2 MiB。";
    return;
  }
  try {
    const data = await Promise.all(picked.map(readText));
    if (ticket !== id) return;
    if (disk) {
      const rows = data.map(readSnapshot);
      attempt(() => snapshots(rows));
    } else {
      attempt(() => analyzeLog(data[0]));
    }
  } catch {
    if (ticket === id) $("issue").textContent = disk ? "不支持此快照。请检查 JSON 格式、盘符和容量。" : "读取失败，请使用 UTF-8、带 BOM 的 UTF-16 或 GB18030 文本。";
  }
}
$("logs").onchange = e => files(e.target, false);
$("jsonFiles").onchange = e => files(e.target, true);
window.addEventListener("pageshow", reset);
