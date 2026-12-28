"use strict";
// USD per million tokens. Regular input, cache read, output, short write, long write.
const LensPrice = (() => {
  const savedKey = "session-lens-rates-1";
  const defaults = {
    "gpt-6.2-astra": [[8, 0.4, 40, 10, 20]],
    "gpt-6-astra": [[10, 1, 50, 12.5, 25]],
    "gpt-6.1-sol": [[2, 0.1, 10, 2.5, 5]],
    "gpt-5.6-sol": [[5, 0.5, 30, 6.25, 12.5]],
    "gpt-5.4": [[2.5, 0.25, 15, 3.125, 6.25]],
    "gpt-6.3-astra": [[8, 0.4, 40, 10, 20], 272000, [16, 0.8, 60, 20, 40]],
    "gpt-6.2-sol": [[2, 0.1, 10, 2.5, 5], 272000, [4, 0.2, 15, 5, 10]],
    "gpt-6.1-terra": [[1, 0.05, 5, 1.25, 2.5], 272000, [2, 0.1, 7.5, 2.5, 5]],
    "gpt-6-luna": [
      [0.1, 0.01, 0.5, 0.125, 0.25],
      272000,
      [0.2, 0.02, 0.75, 0.25, 0.5],
    ],
    "claude-opus-5-5": [[4, 0.2, 20, 5, 8]],
    "claude-opus-5-6": [[4, 0.2, 20, 5, 8]],
    "claude-sonnet-5-6": [[2, 0.1, 10, 2.5, 4]],
    "claude-haiku-5-5": [
      [0.1, 0.01, 0.5, 0.125, 0.2],
      100000,
      [0.5, 0.05, 2.5, 0.625, 1],
    ],
    "claude-opus-4-6": [[5, 0.5, 25, 6.25, 10]],
    "claude-opus-4-7": [[5, 0.5, 25, 6.25, 10]],
    "claude-opus-4-8": [[5, 0.5, 25, 6.25, 10]],
  };
  let custom = Object.create(null);
  function valid(rate) {
    return (
      Array.isArray(rate) &&
      rate.length === 5 &&
      rate.every((n) => Number.isFinite(n) && n >= 0 && n <= 1e7)
    );
  }
  function reload() {
    custom = Object.create(null);
    try {
      for (let [m, r] of Object.entries(
        JSON.parse(localStorage.getItem(savedKey) || "{}"),
      ))
        if (
          Array.isArray(r) &&
          valid(r[0]) &&
          (r.length === 1 ||
            (Number.isInteger(r[1]) && r[1] > 0 && valid(r[2])))
        )
          custom[m] = r;
    } catch {}
  }
  reload();
  function rate(model) {
    return (
      custom[model] ?? (Object.hasOwn(defaults, model) ? defaults[model] : null)
    );
  }
  function unit(b) {
    const [m, i] = b,
      plan = rate(m);
    if (
      !custom[m] &&
      [
        "gpt-6.2-astra",
        "gpt-6-astra",
        "gpt-6.1-sol",
        "gpt-5.6-sol",
        "gpt-5.4",
      ].includes(m) &&
      i > 272000
    )
      return null;
    if (!custom[m] && m === "gpt-5.4" && (b[4] || b[5])) return null;
    return plan ? (plan[1] && i > plan[1] ? plan[2] : plan[0]) : null;
  }
  function cost(b) {
    if (!b) return null;
    const [model, i, c, o, w, l] = b,
      prices = unit(b);
    if (
      !prices ||
      !b.slice(1).every((n) => Number.isSafeInteger(n) && n >= 0) ||
      c + w + l > i
    )
      return null;
    return (
      [i - c - w - l, c, o, w, l].reduce((s, v, k) => s + v * prices[k], 0) /
      1e6
    );
  }
  function total(bills) {
    let usd = 0,
      unknown = 0,
      n = 0;
    for (let b of bills) {
      const v = cost(b);
      if (v == null) unknown++;
      else {
        usd += v;
        n++;
      }
    }
    return { usd, n, unknown };
  }
  function money(n) {
    return n == null
      ? "待定价"
      : n > 0 && n < 0.000001
        ? "< $0.000001"
        : "$" +
          n.toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: n < 1 ? 6 : 4,
          });
  }
  const show = (x) =>
    x.n ? money(x.usd) + (x.unknown ? " *" : "") : x.unknown ? "待定价" : "—";
  function caption(x) {
    return show(x) + (x.unknown ? " · " + x.unknown + " 次未计" : "");
  }
  function editor(models, redraw) {
    const dialog = document.querySelector("#rates"),
      choose = document.querySelector("#rateModel"),
      fields = document.querySelector("#rateFields");
    const labels = ["普通输入", "缓存读取", "输出", "短写入", "长写入"];
    const create = (tag, text) => {
      const t = document.createElement(tag);
      t.textContent = text;
      return t;
    };
    function fill() {
      let m = choose.value,
        r = rate(m) || [[]];
      fields.replaceChildren();
      document.getElementById("rateType").textContent = custom[m]
        ? "本机自定义"
        : rate(m)
          ? "标准 API 参考价"
          : "缺少报价 · 请填写单价";
      function input(s, n, k) {
        let t = create("label", s),
          v = create("input", "");
        v.type = "number";
        v.min = "0";
        v.step = "any";
        v.id = k;
        v.value = n ?? "";
        v.required = true;
        t.append(v);
        fields.append(t);
      }
      labels.forEach((s, k) => input(s, r[0][k], "r" + k));
      input("长上下文阈值（0 关闭）", r[1] || 0, "limit");
      labels.forEach((s, k) => input("长请求 · " + s, r[2]?.[k], "l" + k));
      const update = () => {
        for (let k = 0; k < 5; k++) {
          const el = document.getElementById("l" + k);
          el.disabled = !(document.getElementById("limit").valueAsNumber > 0);
          el.parentNode.hidden = el.disabled;
        }
      };
      document.getElementById("limit").oninput = update;
      update();
    }
    document.querySelector("#editRates").onclick = () => {
      const last = choose.value;
      choose.replaceChildren();
      for (const m of new Set([
        ...models(),
        ...Object.keys(custom),
        ...Object.keys(defaults),
      ]))
        choose.add(new Option(m + (rate(m) ? "" : " · 待定价"), m));
      if (last) choose.value = last;
      if (!choose.value) choose.selectedIndex = 0;
      fill();
      dialog.showModal();
    };
    choose.onchange = fill;
    function commit() {
      try {
        localStorage.setItem(savedKey, JSON.stringify(custom));
      } catch {
        alert("浏览器拒绝保存，改动仅限本页。");
      }
      dialog.close();
      redraw();
    }
    document.querySelector("#resetPrice").onclick = () => {
      delete custom[choose.value];
      commit();
    };
    document.querySelector("#closeRates").onclick = () => dialog.close();
    document.querySelector("#rateForm").onsubmit = (e) => {
      e.preventDefault();
      const read = (p) =>
        labels.map((_, i) => document.getElementById(p + i).valueAsNumber);
      const limit = document.getElementById("limit").valueAsNumber;
      if (
        !valid(read("r")) ||
        !Number.isSafeInteger(limit) ||
        limit < 0 ||
        (limit > 0 && !valid(read("l")))
      )
        return alert("请核对单价和整数阈值");
      custom[choose.value] = limit
        ? [read("r"), limit, read("l")]
        : [read("r")];
      commit();
    };
    window.addEventListener("storage", (e) => {
      if (e.key === savedKey) {
        reload();
        redraw();
      }
    });
  }
  return { rate, cost, unit, total, money, show, caption, editor, reload };
})();
if (typeof module !== "undefined") module.exports = LensPrice;
