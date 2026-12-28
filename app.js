"use strict";
const $ = (id) => document.getElementById(id),
  make = (tag, txt, cl) => {
    let el = document.createElement(tag);
    if (txt != null) el.textContent = txt;
    if (cl) el.className = cl;
    return el;
  };
const key = document.querySelector("meta[name=local]").content,
  fmt = (x) => (x == null ? "—" : Number(x).toLocaleString("en-US")),
  when = (x) => new Date(x).toLocaleString("sv-SE").slice(5),
  labels = {
    user: "你的消息",
    progress: "可见进度",
    tool: "工具",
    final: "最终答复",
  };
let jump = new URLSearchParams(location.search);
let entries = [],
  id = "",
  data,
  tab = "all",
  auto = true,
  seq = 0,
  loading = false;
async function api(url) {
  let r = await fetch("/api/" + url, {
    headers: { "X-Lens-Local": key },
    cache: "no-store",
  });
  if (!r.ok) throw Error(r.status);
  return r.json();
}
function state(s) {
  $("state").textContent = s;
}
function list() {
  let f = $("query").value.trim().toLowerCase(),
    s = $("scope").value,
    box = $("sessions");
  box.replaceChildren();
  for (let a of entries) {
    if (
      (s !== "all" && a.archive !== (s === "archived")) ||
      !(a.title + a.id).toLowerCase().includes(f)
    )
      continue;
    let b = make("button", null, a.id === id ? "active" : "");
    b.title = a.title;
    b.append(
      make("span", a.title),
      make(
        "small",
        when(a.updated * 1000).slice(0, 11) + "　·　" + a.id.slice(-6),
      ),
    );
    b.onclick = () => choose(a);
    box.append(b);
  }
  if (!box.childElementCount) box.append(make("p", "没有匹配的对话"));
}
function follow(f) {
  auto = f;
  $("pause").textContent = f ? "暂停跟随" : "跟随最新";
}
function choose(a) {
  id = a.id;
  document.querySelector(".ledger").href =
    "/usage?from=" + encodeURIComponent(id);
  data = null;
  $("title").textContent = a.title;
  $("thread").textContent = "正在整理本机记录…";
  for (let el of ["round", "body", "metrics", "status"])
    $(el).replaceChildren();
  let i = jump.get("id") === a.id && jump.has("i") ? Number(jump.get("i")) : -1;
  jump = new URLSearchParams();
  follow(i < 0);
  list();
  read(i);
}
async function catalog() {
  try {
    entries = await api("catalog");
    list();
    if (!id) {
      let a =
        entries.find((x) => x.id === jump.get("id")) ||
        entries.find((x) => !x.archive) ||
        entries[0];
      if (a) {
        if (a.archive) $("scope").value = "archived";
        choose(a);
      } else {
        state("暂无会话记录");
        $("title").textContent = "还没有可读的会话";
        $("thread").textContent =
          "请确认当前用户的 CODEX_HOME 目录，或使用 --demo 查看示例。";
      }
    } else if (!loading) read(auto ? -1 : data?.selected);
  } catch {
    state("读取失败，请重新启动本地观察窗并刷新");
  }
}
function block(label, txt, cl = "", stamp = "") {
  let a = make("article", null, cl),
    h = make("h3", label);
  if (stamp) h.append(make("time", when(stamp)));
  a.append(h, make("pre", txt));
  $("body").append(a);
  return a;
}
function grid(head, rows) {
  let div = make("div", null, "scroll"),
    table = make("table");
  for (let [i, row] of [head, ...rows].entries()) {
    let tr = make("tr");
    for (let s of row) tr.append(make(i ? "td" : "th", s));
    table.append(tr);
  }
  div.append(table);
  $("body").append(div);
}
function draw() {
  if (!data) return;
  let t = data.turn,
    ts = data.turns,
    pos = ts.findIndex((x) => x.i === data.selected),
    n = ts.length;
  $("thread").textContent =
    n +
    " 轮　·　会话累计 " +
    fmt(data.totals[4]) +
    " tokens" +
    (data.missing ? "　·　" + data.missing + " 轮待统计" : "");
  $("body").replaceChildren();
  $("thread").textContent +=
    "　·　会话估算 " +
    LensPrice.caption(LensPrice.total(ts.flatMap((x) => x.bill))) +
    (t ? "　/　本轮 " + LensPrice.caption(LensPrice.total(ts[pos].bill)) : "");
  $("metrics").replaceChildren();
  $("round").replaceChildren();
  for (let [j, v] of ts.entries())
    $("round").prepend(
      new Option(
        "第 " +
          (j + 1) +
          " 轮　" +
          when(v.time).slice(0, 11) +
          "　" +
          v.q.replace(/\s+/g, " "),
        v.i,
      ),
    );
  $("round").value = data.selected;
  $("prev").disabled = pos <= 0;
  $("next").disabled = pos < 0 || pos === n - 1;
  if (!t) {
    $("status").textContent = "未找到可显示的用户轮次";
    return;
  }
  let [input, cache, output, reason, total] = t.usage,
    F = (x) => (t.n ? fmt(x) : "—");
  for (let [l, v, s] of [
    ["本轮总量", F(total), fmt(t.n) + " 次用量记录"],
    ["输入", F(input), "含缓存 " + F(cache)],
    ["输出", F(output), "含推理 " + F(reason)],
    ["工具调用", t.calls, t.status],
  ]) {
    let el = make("div", l, "card");
    el.append(make("b", v), make("span", s));
    $("metrics").append(el);
  }
  $("status").textContent =
    "第 " +
    (pos + 1) +
    " 轮　·　" +
    when(t.time) +
    "　·　" +
    t.status +
    (data.skipped ? "　·　会话跳过 " + data.skipped + " 条过大或异常记录" : "");
  if (tab === "usage") {
    block("本轮计量明细", "每行一条用量记录。缓存已计入输入，推理已计入输出。");
    const head = ["时间", "输入", "其中缓存", "输出", "其中推理", "总量"];
    grid(
      head,
      t.events
        .filter((x) => x.k === "usage")
        .map((x) => [when(x.ts).slice(-8), ...x.a.map(fmt)]),
    );
    grid(
      ["模型", "输入 / 缓存读 / 输出 / 短写 / 长写（美元每百万）", "本次估价"],
      ts[pos].bill.map((b) => [
        b[0],
        LensPrice.unit(b)?.join(" / ") || "待定价",
        LensPrice.money(LensPrice.cost(b)),
      ]),
    );
    block("各轮趋势", "按时间从早到晚排列，缺失值以横线表示。");
    grid(
      ["轮次", ...head.slice(1), "估价"],
      ts.map((x, i) => [
        "第 " + (i + 1) + " 轮",
        ...x.usage.map((v) => (x.n ? fmt(v) : "—")),
        LensPrice.show(LensPrice.total(x.bill)),
      ]),
    );
    return;
  }
  if (tab === "prompt") {
    for (let e of t.events.filter((x) => x.k === "user"))
      block("可见输入", e.s, "user", e.ts);
    block(
      "调用中提及的文件",
      t.refs.length
        ? t.refs.join("　·　") +
            "\n文件名来自工具调用文本，提及、读取成功与影响回答是三件事。"
        : "本轮未识别到常用项目文档名。",
    );
    block(
      "观察范围",
      "展示对话中可见的输入、公开进度、工具元数据和答复。模型内部推理、隐藏指令和网络载荷不在观察范围内。",
    );
    return;
  }
  let group = null,
    count = 0;
  for (let e of t.events) {
    if (e.k === "usage" || (tab !== "all" && e.k !== tab)) continue;
    if (e.k === "tool") {
      let desc =
        e.s +
        "　·　" +
        e.state +
        (e.refs.length ? "\n提及　" + e.refs.join(" / ") : "");
      if (tab === "all") {
        if (!group) {
          group = make("details");
          group.append(make("summary"));
          $("body").append(group);
          count = 0;
        }
        group.firstChild.textContent =
          "展开连续工具调用　× " + ++count + "　·　" + e.s.slice(0, 52);
        group.append(block("工具", desc, "tool", e.ts));
      } else block("工具 · " + ++count, desc, "tool", e.ts);
    } else {
      group = null;
      block(labels[e.k], e.s, e.k, e.ts);
    }
  }
  if (!$("body").childElementCount)
    block(
      "尚无记录",
      tab === "final" ? "等待最终答复写入。" : "本轮暂未记录工具调用。",
    );
}
async function read(i = -1, check = false) {
  if (!id) return;
  let v = ++seq;
  loading = true;
  if (!check) state("正在读取所选对话…");
  try {
    let o = await api(
      "thread?id=" +
        encodeURIComponent(id) +
        "&i=" +
        i +
        (check && data ? "&offset=" + data.offset : ""),
    );
    if (v !== seq) return;
    if (!o.same) {
      data = o;
      draw();
    }
    state(auto ? "正在跟随　·　" + when(Date.now()).slice(-8) : "已暂停跟随");
  } catch {
    if (v === seq) state("读取失败，刷新目录或重启页面");
  } finally {
    if (v === seq) loading = false;
  }
}
function pick(i) {
  follow(false);
  read(i);
}
$("scope").onchange = list;
$("query").oninput = list;
$("round").onchange = (e) => pick(+e.target.value);
$("prev").onclick = () =>
  pick(data.turns[data.turns.findIndex((x) => x.i === data.selected) - 1].i);
$("next").onclick = () =>
  pick(data.turns[data.turns.findIndex((x) => x.i === data.selected) + 1].i);
$("newest").onclick = () => {
  follow(true);
  read();
};
$("reload").onclick = catalog;
$("help").onclick = () => $("info").showModal();
$("pause").onclick = () => {
  follow(!auto);
  if (auto) read();
  else {
    state("已暂停跟随");
    seq++;
    loading = false;
  }
};
for (let el of document.querySelectorAll("nav button"))
  el.onclick = () => {
    tab = el.dataset.tab;
    document.querySelector("nav .on").classList.remove("on");
    el.classList.add("on");
    draw();
  };
catalog();
setInterval(() => {
  if (auto && !loading && !document.hidden && id) read(-1, true);
}, 3000);
window.addEventListener("storage", () => {
  LensPrice.reload();
  draw();
});
