"use strict";
const $ = (x) => document.getElementById(x),
  fmt = (x) => Number(x).toLocaleString("en-US"),
  el = (tag, text, cl) => {
    let t = document.createElement(tag);
    if (text != null) t.textContent = text;
    if (cl) t.className = cl;
    return t;
  },
  key = document.querySelector("meta[name=local]").content;
const originId = new URLSearchParams(location.search).get("from");
const palette = [
  "#634e9c",
  "#4e948c",
  "#be80a2",
  "#9a9ccb",
  "#c9975e",
  "#88a6cb",
  "#a7a3b8",
];
const pct = (a, b) =>
  !b
    ? "—"
    : a && (100 * a) / b < 0.01
      ? "<0.01%"
      : ((100 * a) / b).toFixed(2) + "%";
const svg = (tag, attrs) => {
  let t = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (let [k, v] of Object.entries(attrs)) t.setAttribute(k, v);
  return t;
};
const box = () =>
  svg("svg", {
    viewBox: "0 0 100 100",
    preserveAspectRatio: "none",
    "aria-hidden": true,
  });
let source,
  day = "",
  session = "",
  page = 0,
  period = 0,
  filtered = [],
  busy = false;
async function get(path) {
  let response = await fetch("/api/" + path, {
    cache: "no-store",
    headers: { "X-Lens-Local": key },
  });
  if (!response.ok) throw Error(response.status);
  return response.json();
}
const title = (id) =>
  (source.sessions[id]?.title || "未命名") + " · " + id.slice(-6);
const sum = (rows, j = 4) => rows.reduce((a, r) => a + r.a[j], 0);
function groups(rows, k) {
  let map = new Map();
  for (let r of rows) map.set(r[k], (map.get(r[k]) || 0) + r.a[4]);
  return [...map].sort((a, b) =>
    k === "day" ? b[0].localeCompare(a[0]) : b[1] - a[1],
  );
}
function selectDay(d) {
  day = day === d ? "" : d;
  page = 0;
  draw();
}
function selectSession(id) {
  session = session === id ? "" : id;
  page = 0;
  draw();
}
let rankColors = new Map();
const mean = (total, n) =>
  n ? (total / n).toLocaleString("en-US", { maximumFractionDigits: 2 }) : "—";
function rank(key, vals, total, active, callback, items) {
  const counts = new Map(),
    order = $("ranking").value,
    avg = ["avg", "low"].includes(order);
  const charges = new Map();
  for (const item of items) {
    const id = key === "days" ? item.day : item.id;
    let a = charges.get(id) || { usd: 0, n: 0, unknown: 0 };
    for (let k of ["usd", "n", "unknown"]) a[k] += item.price[k];
    charges.set(id, a);
  }
  if (order === "cost")
    vals = [...vals].sort(
      ([a], [b]) =>
        Number(!!charges.get(b).n) - Number(!!charges.get(a).n) ||
        charges.get(b).usd - charges.get(a).usd,
    );
  for (const item of items) {
    const id = key === "days" ? item.day : item.id;
    counts.set(id, (counts.get(id) || 0) + item.n);
  }
  if (avg)
    vals = [...vals].sort(([k, v], [b, w]) => {
      const x = counts.get(k),
        y = counts.get(b);
      if (!x || !y) return Number(!!y) - Number(!!x);
      return (order === "avg" ? -1 : 1) * (v / x - w / y) || y - x;
    });
  let dest = $(key);
  dest.replaceChildren();
  for (let [k, v] of vals) {
    let name = key === "days" ? k : title(k),
      btn = el("button", null, k === active ? "picked" : "");
    btn.title = name + "　" + fmt(v) + " tokens";
    btn.setAttribute("aria-pressed", String(k === active));
    const tag = el("span", name);
    if (key === "shares") {
      const dot = el("i");
      dot.className = "dot";
      dot.style.backgroundColor = palette[Math.min(6, rankColors.get(k) || 0)];
      tag.prepend(dot);
    }
    const n = counts.get(k);
    btn.title += " · " + n + " 次 · 均值 " + mean(v, n);
    btn.append(
      tag,
      el("strong", avg ? mean(v, n) : fmt(v)),
      el("em", pct(v, total)),
    );
    if (avg)
      btn.append(
        el("small", fmt(n) + " 次 · 共 " + fmt(v) + " tokens · 右侧为总量占比"),
      );
    btn.append(
      el(
        "small",
        LensPrice.caption(charges.get(k)) + "　·　" + fmt(n) + " 次计量",
        "rowcost",
      ),
    );
    btn.onclick = () => callback(k);
    dest.append(btn);
  }
  if (!vals.length) dest.append(el("p", "暂无匹配记录", "empty"));
}

function heat(values) {
  const cal = $("cal");
  cal.replaceChildren();
  if (!values.length) {
    $("calendarNote").textContent = "暂无记录";
    return;
  }
  const counts = new Map(values),
    top = Math.max(1, ...counts.values());
  const utc = (s) => new Date(s + "T00:00:00Z"),
    end = utc($("end").value || values[0][0]);
  const cut = new Date(+end - 363 * 86400000);
  let from = utc($("start").value || values.at(-1)[0]);
  if (from < cut) from = cut;
  $("calendarNote").textContent =
    from.toISOString().slice(0, 10) +
    " 至 " +
    end.toISOString().slice(0, 10) +
    " · 最多 52 周";
  cal.classList.toggle("brief", +end - Number(from) < 86400000 * 14);
  let week = 0,
    prevMonth = -1;
  function place(content, r, c) {
    content.style.gridRow = r;
    content.style.gridColumn = c;
    cal.append(content);
  }
  for (let i = 0; i < 7; i++)
    place(el("small", ["一", "", "三", "", "五", "", "日"][i]), i + 2, 1);
  let last = -3;
  for (let t = +from; t <= +end; t += 86400000) {
    let date = new Date(t),
      d = date.toISOString().slice(0, 10),
      dow = (date.getUTCDay() + 6) % 7;
    if (cal.classList.contains("brief")) {
      let cell = el("button", null, "briefday" + (d === day ? " picked" : ""));
      cell.append(el("small", d.slice(5)), el("b", fmt(counts.get(d) || 0)));
      cell.onclick = () => selectDay(d);
      cal.append(cell);
      continue;
    }
    if (!week || !dow) week++;
    let month = date.getUTCMonth() + 1;
    if (month !== prevMonth && week - last >= 3) {
      place(el("small", month + "月"), 1, week + 1);
      prevMonth = month;
      last = week;
    }
    let n = counts.get(d) || 0,
      level = n ? Math.ceil(4 * Math.sqrt(n / top)) : 0;
    let btn = el(
      "button",
      null,
      "cell l" + level + (d === day ? " picked" : ""),
    );
    btn.title = d + " · " + fmt(n) + " tokens";
    btn.setAttribute("aria-label", btn.title);
    btn.setAttribute("aria-pressed", String(d === day));
    btn.onclick = () => selectDay(d);
    place(btn, dow + 2, week + 1);
  }
  cal.scrollLeft = cal.scrollWidth;
}
function csv() {
  const col = [
    "date",
    "session",
    "turn_index",
    "measurements",
    "input",
    "cached_input",
    "uncached_input",
    "output",
    "reasoning",
    "total",
    "largest_call",
    "mean_per_call",
    "estimated_usd",
    "unpriced_calls",
  ];
  const ids = new Map(
    [...new Set(filtered.map((r) => r.id))]
      .sort()
      .map((id, i) => [id, "S" + (i + 1)]),
  );
  const lines = [
    col,
    ...filtered.map((r) => [
      r.day,
      ids.get(r.id),
      r.i,
      r.n,
      r.a[0],
      r.a[1],
      r.a[0] - r.a[1],
      r.a[2],
      r.a[3],
      r.a[4],
      r.peak,
      r.n ? (r.a[4] / r.n).toFixed(2) : "",
      r.price.n ? r.price.usd.toFixed(9) : "",
      r.price.unknown,
    ]),
  ];
  const blob = new Blob(
      ["\ufeff" + lines.map((row) => row.join(",")).join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    ),
    url = URL.createObjectURL(blob);
  const a = el("a");
  a.href = url;
  a.download = "session-lens-" + source.today + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
function origin(r) {
  return source.sessions[r.id].source || "Codex";
}
function charges(rows) {
  const bucket = new Map();
  for (const r of rows) {
    r.price = LensPrice.total(r.bill);
    for (const b of r.bill) {
      const k =
        origin(r) + " · " + b[0] + "/" + (LensPrice.unit(b) || []).join();
      if (!bucket.has(k)) bucket.set(k, { b, source: origin(r), items: [] });
      bucket.get(k).items.push(b);
    }
  }
  const summary = LensPrice.total(rows.flatMap((x) => x.bill)),
    picked = LensPrice.total(filtered.flatMap((x) => x.bill));
  $("costTotal").textContent = LensPrice.show(summary);
  $("coverage").textContent =
    "时段已估 " +
    fmt(summary.n) +
    " 次 · 未定价或异常 " +
    fmt(summary.unknown) +
    " 次　|　当前明细 " +
    LensPrice.caption(picked) +
    "　·　* 部分金额，非实际账单";
  const out = $("costList");
  out.replaceChildren();
  for (const { b, source: src, items } of bucket.values()) {
    const unit = LensPrice.unit(b);
    out.append(
      el(
        "p",
        src +
          " · " +
          b[0] +
          " · " +
          items.length +
          " 次 · " +
          fmt(items.reduce((v, x) => v + x[1] + x[3], 0)) +
          " tokens · " +
          LensPrice.show(LensPrice.total(items)) +
          "　" +
          (unit
            ? "每百万 普通 / 缓存读 / 输出 / 短写 / 长写　" + unit.join(" / ")
            : "请设置价格"),
      ),
    );
  }
}
LensPrice.editor(
  () =>
    [
      ...new Set((source?.rows || []).flatMap((x) => x.bill.map((b) => b[0]))),
    ].sort((a, b) => Number(!!LensPrice.rate(a)) - Number(!!LensPrice.rate(b))),
  draw,
);
function draw() {
  if (!source) return;
  let from = $("start").value,
    to = $("end").value,
    scope = $("scope").value;
  const rows = source.rows.filter(
    (r) =>
      (!$("harness").value || origin(r) === $("harness").value) &&
      (!from || r.day >= from) &&
      (!to || r.day <= to) &&
      (scope === "all" ||
        source.sessions[r.id].archive === (scope === "archived")),
  );
  const byDate = rows.filter((r) => !day || r.day === day),
    bySession = rows.filter((r) => !session || r.id === session);
  filtered = byDate
    .filter((r) => !session || r.id === session)
    .sort((a, b) => Date.parse(b.ts) - Date.parse(a.ts));
  let metric = {
    cost: (r) => (r.price.n ? r.price.usd : -Infinity),
    avg: (r) => (r.n ? r.a[4] / r.n : -Infinity),
    low: (r) => (r.n ? -r.a[4] / r.n : -Infinity),
    peak: (r) => r.peak,
    total: (r) => r.a[4],
    output: (r) => r.a[2],
    miss: (r) => r.a[0] - r.a[1],
  }[$("sort").value];
  charges(rows);
  if (metric) filtered.sort((a, b) => metric(b) - metric(a));
  $("export").disabled = !filtered.length;
  $("empty").hidden = !!Object.keys(source.sessions).length;
  const total = sum(rows),
    ds = groups(bySession, "day"),
    ss = groups(byDate, "id"),
    den = sum(bySession),
    den2 = sum(byDate),
    cnt = rows.reduce((s, r) => s + r.n, 0);
  $("meanHint").textContent =
    "时段均值 " + mean(total, cnt) + " tokens / 次　·　共 " + fmt(cnt) + " 次";
  $("cards").replaceChildren();
  for (let [k, n, note] of [
    [
      "时段总量 · tokens",
      total,
      new Set(rows.map((r) => r.day)).size + " 天有记录",
    ],
    ["输入", sum(rows, 0), "含缓存 " + fmt(sum(rows, 1))],
    [
      "未缓存输入",
      sum(rows, 0) - sum(rows, 1),
      "缓存占比 " + pct(sum(rows, 1), sum(rows, 0)),
    ],
    ["输出", sum(rows, 2), "含推理 " + fmt(sum(rows, 3))],
    [
      "计量请求",
      cnt,
      "涉及 " + new Set(rows.map((r) => r.id)).size + " 个会话",
    ],
  ]) {
    let a = el("div", k);
    a.append(el("b", fmt(n)), el("span", note));
    $("cards").append(a);
  }
  $("dnote").textContent = session ? "所选会话的日期占比" : "占时段总量";
  $("snote").textContent = day || "整个时段";
  $("chart").replaceChildren();
  $("dlabels").replaceChildren();
  heat(ds);
  let peak = Math.max(1, ...ds.map((x) => x[1]));
  for (let [d, v] of [...ds].reverse()) {
    let b = el("button", null, day === d ? "picked" : "");
    b.title = d + "　" + fmt(v) + " · " + pct(v, den);
    b.setAttribute("aria-label", b.title);
    let h = Math.max(0.8, (v / peak) * 100),
      g = box();
    g.append(svg("rect", { x: 0, y: 100 - h, width: 100, height: h, rx: 3 }));
    b.append(g);
    b.onclick = () => selectDay(d);
    $("chart").append(b);
  }
  if (ds.length)
    $("dlabels").append(
      el("span", ds.at(-1)[0]),
      el("span", "峰值 " + fmt(peak)),
      el("span", ds[0][0]),
    );
  rank("days", ds, den, day, selectDay, bySession);
  $("mix").replaceChildren(
    el("small", ss.length + " 个会话合计"),
    el("strong", fmt(den2) + " tokens"),
  );
  let mix = box(),
    x = 0;
  for (let [i, [ident, v]] of ss.entries()) {
    let w = den2 ? (v / den2) * 100 : 0;
    let rect = svg("rect", {
      x,
      y: 0,
      width: w,
      height: 100,
      fill: palette[Math.min(6, i)],
    });
    let tip = svg("title", {});
    tip.textContent = title(ident) + " · " + pct(v, den2);
    rect.append(tip);
    rect.onclick = () => selectSession(ident);
    mix.append(rect);
    x += w;
  }
  $("mix").append(mix);
  rankColors = new Map(ss.map(([key], i) => [key, i]));
  let q = $("find").value.trim().toLowerCase();
  rank(
    "shares",
    ss.filter(([k]) => (title(k) + k).toLowerCase().includes(q)),
    den2,
    session,
    selectSession,
    byDate,
  );
  const pin = $("highlight"),
    most = filtered.reduce((a, b) => (!a || b.peak > a.peak ? b : a), null);
  pin.hidden = !most?.peak;
  if (most && most.peak) {
    pin.replaceChildren(
      el("b", "单次峰值　" + fmt(most.peak)),
      el("span", most.day + "　·　" + title(most.id)),
    );
    let link = el("button", "定位请求 ↓");
    link.onclick = () => {
      $("sort").value = "peak";
      page = 0;
      draw();
      const hit = $("requests").querySelector("details");
      if (hit) {
        hit.open = true;
        $("details").scrollIntoView();
      }
    };
    pin.append(link);
  }
  $("filter").textContent =
    (from && to && to < from
      ? "请调整起止日期"
      : (day || "整个时段") +
        "　/　" +
        (session ? title(session) : "全部会话")) +
    "　·　" +
    fmt(sum(filtered)) +
    " tokens　·　占时段 " +
    pct(sum(filtered), total) +
    "　·　均值 " +
    mean(
      sum(filtered),
      filtered.reduce((n, x) => n + x.n, 0),
    ) +
    " / 次";
  $("clear").disabled = !day && !session;
  renderRows();
}
async function openRow(t, r) {
  if (!t.open || t.dataset.loaded) return;
  t.dataset.loaded = "yes";
  let area = el("div", "调取这一轮…");
  t.append(area);
  try {
    const d = await get(
      "detail?" + new URLSearchParams({ id: r.id, i: r.i, day: r.day }),
    );
    if (!d.messages) throw Error();
    area.replaceChildren();
    for (let m of d.messages) {
      area.append(
        el(
          "p",
          "发出于 " + new Date(m.ts).toLocaleString("zh-CN", { hour12: false }),
        ),
        el("pre", m.text),
      );
    }
    if (!d.messages.length)
      area.append(
        el(
          "p",
          r.meter
            ? "外部来源仅统计用量，按会话和本机日期汇总。"
            : "当前计量记录缺少可见提问。",
        ),
      );
    else {
      let a = el("a", "打开这轮完整过程 ↗");
      a.href = "/?id=" + r.id + "&i=" + r.i;
      a.target = "_blank";
      a.rel = "noopener";
      area.append(a);
    }
    if (d.events.length) {
      let scroll = el("div", null, "scroll"),
        table = el("table");
      scroll.append(table);
      area.append(scroll);
      if ($("sort").value === "peak") d.events.sort((a, b) => b[5] - a[5]);
      for (let [n, row] of [
        [
          "计量时间",
          "模型",
          "估算 USD",
          "输入",
          "其中缓存",
          "输出",
          "其中推理",
          "总量",
        ],
        ...d.events.map((v) => [
          v[0],
          v[6][0],
          LensPrice.money(LensPrice.cost(v[6])),
          ...v.slice(1, 6),
        ]),
      ].entries()) {
        let tr = el("tr");
        row.forEach((v, i) =>
          tr.append(
            el(
              n ? "td" : "th",
              n ? (i ? (i < 3 ? v : fmt(v)) : v.slice(11, 23)) : v,
            ),
          ),
        );
        table.append(tr);
      }
    } else area.append(el("p", "尚无对应的用量记录。"));
  } catch {
    area.textContent = "这条记录已变化，请重新统计。";
    delete t.dataset.loaded;
  }
}
function renderRows() {
  const size = 15,
    max = Math.max(1, Math.ceil(filtered.length / size));
  page = Math.min(page, max - 1);
  let out = $("requests");
  out.replaceChildren();
  for (let r of filtered.slice(page * size, page * size + size)) {
    let t = el("details"),
      s = el("summary");
    let name = title(r.id);
    s.title = name;
    s.append(
      el("small", "＋ " + r.ts.slice(0, 10) + " " + r.ts.slice(11, 16)),
      el("span", (r.meter ? "" : r.has ? "" : "[无提问] ") + name),
      el("small", fmt(r.n) + " 次 · " + LensPrice.show(r.price)),
      el(
        "b",
        r.n
          ? {
              cost: LensPrice.show(r.price),
              avg: "均值 " + mean(r.a[4], r.n),
              low: "均值 " + mean(r.a[4], r.n),
              peak: "峰值 " + fmt(r.peak),
              miss: "未缓存 " + fmt(r.a[0] - r.a[1]),
              output: "输出 " + fmt(r.a[2]),
            }[$("sort").value] || fmt(r.a[4])
          : "待计量",
      ),
    );
    t.append(s);
    t.ontoggle = () => openRow(t, r);
    out.append(t);
  }
  if (!filtered.length)
    out.append(el("p", "这段时间没有匹配的请求。", "empty"));
  $("index").textContent =
    page + 1 + " / " + max + "　·　" + fmt(filtered.length) + " 组";
  $("back").disabled = page === 0;
  $("next").disabled = page >= max - 1;
}
function reset() {
  day = "";
  session = "";
  page = 0;
  $("find").value = "";
  draw();
}
function range(n) {
  if (!source) return;
  period = n;
  let d = new Date(source.today + "T12:00:00Z");
  d.setUTCDate(d.getUTCDate() - (n === -1 ? 1 : n - 1));
  $("start").value = n
    ? d.toISOString().slice(0, 10)
    : source.rows.map((x) => x.day).sort()[0] || source.today;
  $("end").value = n === -1 ? $("start").value : source.today;
  document
    .querySelectorAll("[data-n]")
    .forEach((b) => b.classList.toggle("on", +b.dataset.n === n));
  reset();
}
async function refresh() {
  if (busy) return;
  busy = true;
  $("refresh").disabled = true;
  try {
    const first = !source,
      old = source?.today;
    source = await get("usage");
    $("status").textContent =
      "本机日期 · " +
      source.zone +
      "　/　更新于 " +
      new Date().toLocaleTimeString("zh-CN", { hour12: false });
    $("health").textContent =
      "本机 " +
      Object.keys(source.sessions).length +
      " 个会话，额外来源 " +
      fmt(source.external || 0) +
      " 次，重复副本 " +
      source.duplicates +
      " 条，缺少可见提问 " +
      source.unlinked +
      " 次，待计量 " +
      source.missing +
      " 轮，超大或异常行 " +
      source.skipped +
      " 条，无法读取 " +
      source.failed +
      " 个文件。";
    const hs = $("harness"),
      last = hs.value;
    hs.replaceChildren(new Option("所有来源", ""));
    for (let n of new Set(source.rows.map(origin))) hs.add(new Option(n, n));
    hs.value = last;
    if (hs.selectedIndex < 0) hs.selectedIndex = 0;
    if (first || (old !== source.today && period !== null)) range(period);
    else draw();
    if (first && source.sessions[originId]) {
      let current = el("button", "只看原会话");
      current.id = "original";
      current.onclick = () => {
        $("scope").value = "all";
        $("find").value = "";
        session = originId;
        day = "";
        page = 0;
        draw();
      };
      $("clear").before(current);
      for (let a of document.querySelectorAll("header a"))
        a.href = "/?id=" + originId;
    }
  } catch {
    $("status").textContent = "读取失败，请刷新页面或重新运行观察窗。";
  } finally {
    busy = false;
    $("refresh").disabled = false;
  }
}
for (let b of document.querySelectorAll("[data-n]"))
  b.onclick = () => range(+b.dataset.n);
for (let f of ["start", "end"])
  $(f).onchange = () => {
    period = null;
    document
      .querySelectorAll("[data-n]")
      .forEach((b) => b.classList.remove("on"));
    reset();
  };
$("harness").onchange = reset;
$("scope").onchange = reset;
$("find").oninput = draw;
$("clear").onclick = reset;
for (let b of ["next", "back"])
  $(b).onclick = () => {
    page += b === "next" ? 1 : -1;
    renderRows();
    $("details").scrollIntoView();
  };
$("refresh").onclick = refresh;
$("export").onclick = csv;
$("ranking").onchange = () => {
  $("sort").value =
    $("ranking").value === "default" ? "time" : $("ranking").value;
  page = 0;
  draw();
};
$("sort").onchange = () => {
  page = 0;
  draw();
};
const progress = setInterval(async () => {
  if (source) {
    clearInterval(progress);
    return;
  }
  try {
    const [i, n] = await get("progress");
    if (n && !source)
      $("status").textContent =
        "正在整理本机记录 · " + i + " / " + n + " 个会话";
  } catch {}
}, 900);
refresh();
setInterval(() => {
  if (
    !document.hidden &&
    !document.querySelector("#requests details[open]") &&
    window.getSelection().isCollapsed
  )
    refresh();
}, 60000);
