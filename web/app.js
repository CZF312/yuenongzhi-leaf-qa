const $ = (id) => document.getElementById(id);
const digits = (n) => String(n).padStart(3, "0");
const src = (n) => "leaves/" + digits(n) + ".jpg";
const disease = (key) => info.bank[key].name;

let info;
let sample = 281;
let photo = "";
let blurMode = false;
let revision = 0;

const plates = {
  late_blight: ["Late blight", 218],
  early_blight: ["Early blight", 105],
  bacterial_spot: ["Bacterial spot", 94],
  leaf_mold: ["Leaf mold", 341],
  septoria_leaf_spot: ["Septoria leaf spot", 445],
};

const pages = {
  home: ["workspace", $("title").textContent, $("subtitle").textContent],
  atlas: ["guide", "番茄病害图鉴", "对照叶片正反面的症状，查阅病害特征与管理资料。"],
  lab: ["results", "实验数据", "对照参考图库与作答策略，追踪每一次判断的变化。"],
};

function navigate() {
  const key = location.hash.slice(1);
  const page = Object.hasOwn(pages, key) ? key : "home";
  for (const [tab, [section]] of Object.entries(pages)) {
    $(section).hidden = page !== tab;
    if (page === tab) $(tab).setAttribute("aria-current", "page");
    else $(tab).removeAttribute("aria-current");
  }
  $("title").textContent = pages[page][1];
  $("subtitle").textContent = pages[page][2];
  document.title = "粤农知 · " + pages[page][1];
  window.scrollTo(0, 0);
}

function item(parent, tag, text = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  parent.append(el);
  return el;
}

function addSource(parent, code, url) {
  const doc = info.bank[code];
  const link = item(parent, "a", doc.publisher + " · 查看原文 ↗");
  link.href = url || doc.url;
  link.target = "_blank";
  link.rel = "noopener";
}

function showEntry(code) {
  const doc = info.bank[code];
  const [name, id] = plates[code];
  $("entry-title").textContent = doc.name;
  const body = $("entry-body");
  body.replaceChildren();
  const image = item(body, "img");
  image.src = src(id);
  image.alt = doc.name + "参考样本 " + digits(id);
  item(body, "em", name);
  for (const fact of doc.facts) {
    item(body, "h3", { sign: "病斑特征", detail: "观察要点", care: "管理建议" }[fact.kind]);
    item(body, "p", fact.zh);
    item(body, "blockquote", fact.quote);
  }
  addSource(body, code);
  $("entry").showModal();
}

function makeAtlas() {
  for (const [code, [name, id]] of Object.entries(plates)) {
    const plate = item($("guide"), "button");
    plate.className = "panel plate";
    const image = item(plate, "img");
    image.src = src(id);
    image.alt = disease(code) + "参考叶片";
    item(plate, "b", disease(code));
    item(plate, "em", name);
    item(plate, "span", info.bank[code].facts[0].zh);
    plate.onclick = () => showEntry(code);
  }
}

function renderProof(data) {
  $("ranks").replaceChildren();
  for (const [i, c] of data.ranking.slice(0, 2).entries()) {
    const row = item($("ranks"), "div");
    item(row, "b", (i + 1) + "　" + c.name);
    item(row, "span", c.distance.toFixed(4));
  }
  const comparison = data.gap < data.threshold ? "低于" : "达到";
  $("distance").textContent =
    `距离差 ${data.gap.toFixed(4)}，${comparison}首轮阈值 ${data.threshold.toFixed(4)}。`;
  $("engine").textContent = data.engine;
  $("citations").replaceChildren();
  const sources = data.care ? [...data.evidence, data.care] : data.evidence;
  sources.forEach((doc) => {
    const details = item($("citations"), "details");
    const kind = doc.kind === "care" ? "管理" : "鉴别";
    item(details, "summary", `${disease(doc.disease)} · ${kind}　${doc.title}`);
    item(details, "p", doc.quote);
    addSource(details, doc.disease, doc.source);
  });
  $("audit").textContent = data.verified
    ? `第 ${data.selected + 1} 条引文已核对 · 查看核验`
    : data.raw ? "引文未通过核对 · 查看原始输出" : "原文摘录 · 查看请求";
  $("raw").textContent =
    `原问题　${data.question}\n鉴别请求　${data.query}\n` +
    (data.raw || "本地生成服务未开启，已返回资料原句。") +
    (data.care ? "\n管理建议另按原问题检索并核对作物、病种和用途。" : "");
  $("raw").parentElement.open = false;
}

function render(data, observation) {
  const unknown = observation === "unknown";
  $("status").textContent = observation ? "补充观察" : "初步鉴别";
  $("reason").textContent = !data.raw && !data.blocked && !observation
    ? "当前仅提供资料摘录" : data.reason;
  $("answer").textContent = data.blocked ? "需要更多信息"
    : unknown ? "暂缓判断，请补拍叶背与整株"
    : data.code ? "优先核对" + disease(data.code)
    : "请核对两种病斑特征";
  $("out").classList.toggle("matched", Boolean(data.code));
  $("care").hidden = !data.wants_care || data.blocked;
  $("care").textContent = data.care
    ? `若确认为${disease(data.code)}，${data.care.zh}`
    : data.code ? "当前缺少对应的番茄管理资料，暂缓建议。" : "请先核对病斑特征，暂缓管理建议。";

  $("details").replaceChildren();
  $("options").replaceChildren();
  $("follow").hidden = data.blocked;
  $("undo").hidden = !observation;
  $("evidence").disabled = data.blocked;
  if (!data.blocked) {
    for (const {code, name} of data.ranking.slice(0, 2)) {
      const doc = data.evidence.find((d) => d.disease === code);
      const [english, id] = plates[code];
      const row = item($("details"), "button");
      row.className = "candidate";
      row.setAttribute("aria-label", "查阅" + name + "图鉴");
      const portrait = item(row, "span");
      const image = item(portrait, "img");
      image.src = src(id);
      image.alt = name + "示例";
      const copy = item(row, "span");
      item(copy, "b", name);
      item(copy, "em", english);
      item(copy, "span", doc.zh);
      row.onclick = () => showEntry(code);
      const button = item($("options"), "button", info.bank[code].observations[0]);
      button.setAttribute("aria-pressed", observation === code);
      button.onclick = () => run(code);
    }
    const skip = item($("options"), "button", "无法分辨");
    skip.setAttribute("aria-pressed", unknown);
    skip.onclick = () => run("unknown");
    renderProof(data);
  }
  $("out").parentElement.style.minHeight = "";
  $("out").hidden = false;
  $("notice").hidden = true;
  $("right").removeAttribute("aria-busy");
}

function pending(text, loading = false) {
  $("right").setAttribute("aria-busy", loading);
  const result = $("out");
  if (!result.hidden) result.parentElement.style.minHeight = result.offsetHeight + "px";
  result.hidden = true;
  $("notice").hidden = false;
  $("notice").classList.toggle("loading", loading);
  $("notice").textContent = text;
  $("evidence").disabled = true;
}

async function run(observation = "") {
  const ticket = ++revision;
  const question = $("question").value.trim();
  if (!question) return pending("请先填写问题，或选择下方的示例。");
  pending("正在比对病斑与资料…", true);
  try {
    const response = await fetch("/review", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({sample, photo: photo ? photo.split(",")[1] : "", question, blur: blurMode, observation}),
    });
    const data = await response.json();
    if (ticket !== revision) return;
    if (!response.ok) throw new Error(data.error);
    $("reveal").hidden = !data.truth || !$("truth").hidden;
    $("reveal").onclick = () => {
      $("truth").textContent = "标注 · " + disease(data.truth);
      $("truth").hidden = false;
      $("reveal").hidden = true;
    };
    render(data, observation);
  } catch (error) {
    if (ticket === revision) {
      pending("暂时无法分析。请检查本地服务和图片后重试。" + (error.message || ""));
    }
  }
}

function choose(id, image = "") {
  $("picker").close();
  sample = id;
  photo = image;
  $("photo").src = photo || src(id);
  $("num").textContent = photo ? "本地照片" : "样本 " + digits(id);
  $("reveal").hidden = $("truth").hidden = true;
  for (const button of document.querySelectorAll("[data-sample]")) {
    button.setAttribute("aria-pressed", Number(button.dataset.sample) === id);
  }
  run();
}

async function upload(file) {
  if (!file) return;
  const ticket = ++revision;
  if (file.size > 8 * 1024 * 1024) return pending("请选择 8 MB 以内的照片。");
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    return pending("请上传 JPEG、PNG 或 WebP 格式的叶片照片。");
  }
  const reader = new FileReader();
  reader.onerror = () => {
    if (ticket === revision) pending("照片读取失败，请重新选择。");
  };
  reader.onload = async () => {
    const preview = new Image();
    preview.src = reader.result;
    try {
      await preview.decode();
      if (ticket === revision && preview.naturalWidth * preview.naturalHeight > 24000000) {
        return pending("请选择 2400 万像素以内的照片。");
      }
      if (ticket === revision) choose(null, reader.result);
    } catch {
      if (ticket === revision) pending("图片无法打开，请重新选择。");
    }
  };
  reader.readAsDataURL(file);
}

function setMode(blur) {
  blurMode = blur;
  $("clear").setAttribute("aria-pressed", !blur);
  $("blur").setAttribute("aria-pressed", blur);
  run();
}

function addSample(id, quick) {
  const button = document.createElement("button");
  button.dataset.sample = id;
  const image = item(button, "img");
  image.src = src(id);
  image.alt = quick ? "选择样本 " + digits(id) : "";
  if (quick) $("strip").insertBefore(button, $("gallery"));
  else {
    item(button, "span", digits(id));
    $("grid").append(button);
  }
  button.onclick = () => choose(id);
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

function ask() {
  run();
  if (matchMedia("(max-width: 800px)").matches) $("right").scrollIntoView();
}

async function init() {
  navigate();
  window.addEventListener("hashchange", navigate);
  $("back").onclick = () => location.hash = "home";
  $("help").onclick = $("settings").onclick = () => $("instructions").showModal();
  for (const dialog of document.querySelectorAll("dialog")) {
    dialog.querySelector(".dismiss").onclick = () => dialog.close();
    dialog.onclick = (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
    };
  }
  const response = await fetch("/info");
  if (!response.ok) throw new Error();
  info = await response.json();
  $("question").value = info.question;
  $("gallery").onclick = () => $("picker").showModal();
  $("evidence").onclick = () => $("proof").showModal();
  $("expand").onclick = () => {
    $("zoom-title").textContent = $("num").textContent;
    $("original").src = $("photo").src;
    $("zoom").showModal();
  };
  $("clear").onclick = () => setMode(false);
  $("blur").onclick = () => setMode(true);
  $("undo").onclick = () => run();
  $("submit").onclick = ask;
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
    pending("按回车或点击发送按钮，重新分析叶片。");
  };
  $("question").onkeydown = (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      ask();
    }
  };
  $("file").onchange = () => {
    upload($("file").files[0]);
    $("file").value = "";
  };
  const dropzone = document.querySelector(".inputs");
  dropzone.ondragover = (e) => {
    e.preventDefault();
    dropzone.classList.add("dragging");
  };
  dropzone.ondragleave = (e) => {
    if (!dropzone.contains(e.relatedTarget)) dropzone.classList.remove("dragging");
  };
  dropzone.ondrop = (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragging");
    upload(e.dataTransfer.files[0]);
  };
  for (const id of [281, 140, 98, 445]) addSample(id, true);
  for (const id of info.examples) addSample(id, false);
  makeAtlas();
  results();
  choose(281);
}

init().catch(() => pending("无法读取资料。请启动本地服务，再刷新页面。"));
