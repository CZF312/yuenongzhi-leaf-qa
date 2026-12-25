const $ = (id) => document.getElementById(id);
let info,
  sample = 281,
  photo = "",
  blurMode = false,
  observation = "",
  revision = 0;
const digits = (n) => String(n).padStart(3, "0");
const src = (n) => `leaves/${digits(n)}.jpg`;
const disease = (key) => info.bank[key].name;
function item(parent, tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}
function resultPage(show) {
  $("workspace").hidden = show;
  $("results").hidden = !show;
  $("lab").classList.toggle("on", show);
  $("home").classList.toggle("on", !show);
  window.scrollTo(0, 0);
}
function render(data) {
  $("status").textContent = observation
    ? "补充观察结果"
    : "番茄叶片 · 初步鉴别";
  $("reason").textContent = data.reason;
  $("answer").textContent = data.blocked
    ? "需要更多信息"
    : data.code
      ? "优先核对" + disease(data.code)
      : "先核对两种病斑特征";
  $("details").replaceChildren();
  $("care").hidden = !data.wants_care || data.blocked;
  $("care").textContent = data.care
    ? `若确认为${disease(data.code)}，可参考以下管理措施。${data.care.zh}`
    : data.code
      ? "当前缺少对应的番茄管理资料，暂缓建议。"
      : "请先核对病斑特征，暂缓管理建议。";
  $("options").replaceChildren();
  $("options").previousElementSibling.hidden = data.blocked;
  if (!data.blocked) {
    for (const candidate of data.ranking.slice(0, 2)) {
      const doc = data.evidence.find((d) => d.disease === candidate.code);
      item($("details"), "div", candidate.name + " · " + doc.zh);
      const button = item(
        $("options"),
        "button",
        info.bank[candidate.code].observations[0],
      );
      button.classList.toggle("on", observation === candidate.code);
      button.onclick = () => run(candidate.code);
    }
    item($("options"), "button", "无法分辨").onclick = () => run("unknown");
    if (observation)
      item($("options"), "button", "撤回补充").onclick = () => run();
  }
  if (observation === "unknown" && !data.blocked) {
    $("answer").textContent = "暂缓判断，请补拍叶背与整株";
    $("reason").textContent = "缺少可区分的细节";
  }
  $("truth").textContent = "";
  $("reveal").hidden = !data.truth;
  $("reveal").onclick = () => {
    $("truth").textContent = "数据集标注为" + disease(data.truth);
  };
  $("ranks").replaceChildren();
  for (const [i, c] of data.ranking.slice(0, 2).entries()) {
    const line = item($("ranks"), "div", "");
    item(line, "b", `${i + 1}　${c.name}`);
    item(line, "span", c.distance.toFixed(4));
  }
  $("distance").textContent =
    `距离差 ${data.gap.toFixed(4)}　${data.gap < data.threshold ? "低于" : "达到"}首轮阈值 ${data.threshold.toFixed(4)}`;
  $("engine").textContent = data.engine;
  $("citations").replaceChildren();
  $("citations").parentElement.hidden = data.blocked;
  const sources = data.care ? [...data.evidence, data.care] : data.evidence;
  sources.forEach((d) => {
    const details = item($("citations"), "details", "");
    item(
      details,
      "summary",
      `${disease(d.disease)} · ${d.kind === "care" ? "管理" : "鉴别"}　${d.title}`,
    );
    item(details, "p", d.quote);
    const link = item(
      details,
      "a",
      info.bank[d.disease].publisher + " · 查看原文 ↗",
    );
    link.href = d.source;
    link.target = "_blank";
    link.rel = "noopener";
  });
  $("audit").textContent = data.verified
    ? `模型节选与第 ${data.selected + 1} 条中文资料一致 · 查看核验`
    : "未通过逐句匹配 · 查看原始输出";
  $("raw").textContent =
    `原问题　${data.question}\n鉴别请求　${data.query}\n` +
    (data.raw || "本地生成服务未开启，已返回资料原句。") +
    (data.care ? "\n管理建议另按原问题检索并核对作物、病种和用途。" : "");
  $("raw").parentElement.open = false;
  $("out").hidden = false;
  $("notice").hidden = true;
}
function pending(text) {
  $("out").hidden = true;
  $("notice").hidden = false;
  $("notice").textContent = text;
}
async function run(extra = "") {
  observation = extra;
  const ticket = ++revision;
  const question = $("question").value.trim();
  if (!question) return pending("请先填写问题。");
  pending("正在计算类别距离、检索两条资料并核对引文…");
  try {
    const response = await fetch("/review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sample,
        photo,
        question,
        blur: blurMode,
        observation: extra,
      }),
    });
    const data = await response.json();
    if (ticket !== revision) return;
    if (!response.ok) throw new Error(data.error);
    render(data);
  } catch (e) {
    if (ticket === revision) pending("分析失败。" + e.message);
  }
}
function choose(id) {
  $("picker").close();
  sample = id;
  photo = "";
  $("file").value = "";
  $("photo").src = src(id);
  $("num").textContent = "样本 " + digits(id);
  run();
}
function setMode(blur) {
  blurMode = blur;
  $("blur").classList.toggle("on", blur);
  $("clear").classList.toggle("on", !blur);
  run();
}
function results() {
  const summary = info.summary;
  const names = {
    top1: "直接采用视觉首选",
    dual: "双候选检索",
    joint: "距离与引文核验",
    simulated: "正确线索 · 直接映射",
    second_turn: "正确线索 · 模型核验",
    direct_noisy: "带噪线索 · 直接映射",
    noisy: "带噪线索 · 模型核验",
  };
  for (const [key, title] of Object.entries(names)) {
    const line = item($("bars"), "div", "");
    line.className = "bar";
    item(line, "b", title);
    const bar = item(line, "div", "");
    for (const category of ["correct", "errors", "deferred"]) {
      const count = summary.overall[key][category];
      const part = item(bar, "span", count || "");
      part.style.width = (100 * count) / summary.overall.n + "%";
    }
  }
  const tests = info.stress;
  const methods = {
    hybrid: "混合检索",
    transfer: "迁移重排",
    hybrid_guard: "混合检索 + 过滤",
    guard: "迁移重排 + 过滤",
  };
  for (const [key, name] of Object.entries(methods)) {
    const tr = item($("stress"), "tr", "");
    for (const value of [
      name,
      tests.完整[key].命中,
      tests.缺项[key].恰当暂缓,
      tests.低覆盖[key].恰当暂缓,
      tests.低覆盖[key].跨作物,
    ])
      item(tr, "td", value ?? 0);
  }
  for (const [code, row] of Object.entries(summary.by_disease)) {
    const tr = item($("rows"), "tr", "");
    for (const value of [
      disease(code),
      row.top1.correct,
      row.joint.correct,
      row.joint.errors,
      row.joint.deferred,
      (100 * row.joint.accuracy_answered).toFixed(1) + "%",
    ])
      item(tr, "td", value);
  }
}
async function init() {
  info = await (await fetch("/info")).json();
  $("question").value = info.question;
  $("gallery").onclick = () => $("picker").showModal();
  $("close").onclick = () => $("picker").close();
  $("home").onclick = $("back").onclick = () => resultPage(false);
  $("lab").onclick = () => resultPage(true);
  $("clear").onclick = () => setMode(false);
  $("blur").onclick = () => setMode(true);
  $("submit").onclick = () => {
    run();
    if (innerWidth < 850) $("right").scrollIntoView();
  };
  $("reset").onclick = () => {
    $("question").value = info.question;
    run();
  };
  $("manage").onclick = () => {
    $("question").value = "番茄叶片有斑，管理上应该怎么处理？";
    run();
  };
  $("question").oninput = () => {
    revision++;
    pending("问题已修改，点击“分析叶片”重新核验。");
  };
  $("file").onchange = () => {
    const file = $("file").files[0];
    if (!file) return;
    const ticket = ++revision;
    if (file.size > 8 * 1024 * 1024) return pending("请上传小于 8 MB 的照片。");
    const reader = new FileReader();
    reader.onload = () => {
      if (ticket !== revision) return;
      photo = reader.result.split(",")[1];
      $("photo").src = reader.result;
      $("num").textContent = "本地照片";
      run();
    };
    reader.readAsDataURL(file);
  };
  for (const id of info.examples) {
    const button = item($("grid"), "button", "");
    item(button, "img", "").src = src(id);
    item(button, "span", digits(id));
    button.onclick = () => choose(id);
  }
  results();
  choose(281);
}
init().catch(() =>
  pending("请先启动本地服务，再从运行窗口给出的网址打开页面。"),
);
