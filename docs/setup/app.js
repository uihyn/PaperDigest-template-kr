/* 설치 페이지의 화면들. 한 화면에 할 일 하나.
   안내(#guide)는 작은 창으로 따로 띄워 두고(Document Picture-in-Picture, 다른 창을 눌러도 늘 위에 보인다), 진짜 GitHub·Google·AI 창은 그 옆 빈자리에 연다.
   창을 띄울 수 없는 브라우저(Safari)에서는 안내가 이 탭의 왼쪽에 있고, 진짜 창이 그 오른쪽에 놓인다.
   뒤에 남는 탭에는 전체 구조 그림(map.js)이 늘 그대로 있고, 지금 설정하는 곳의 표시만 옮겨 간다.
   꼭 지킬 것
   - 열쇠(GitHub)와 앱 비밀번호(Google)는 secret 에만 둔다. 저장소, 주소, 기록, 오류 글에 남기지 않고 이 창을 닫으면 사라진다.
     (알람용 열쇠만은 사용자가 자기 Google 에 붙여 넣는 알람 글에 들어간다. 그래서 그 저장소를 깨우는 일밖에 못 하는 것으로 따로 만든다)
   - 저장소에 이미 적혀 있는 관심사와 비밀값은 물어보지 않고 덮어쓰지 않는다.
   - 열쇠를 넣지 않아도 끝까지 갈 수 있어야 한다 (직접 하는 길). 어느 AI 를 써도, 쓰지 않아도, 알람을 달지 않아도 끝나야 한다.
   - 버튼은 언제나 '바로 다음에 할 일' 하나. 옆 창에서 할 일이 먼저면 버튼은 '했어요'(테두리만)이고, 붙여 넣는 칸은 복사한 뒤에야 보인다. */
(function () {
"use strict";
const PD = window.PD, TEXT = window.PD_TEXT, say = PD.say, root = document.documentElement;
const TEMPLATE = root.dataset.template, FLOW = "paper-digest.yml", FILE = say("관심사.md", "interests.md"), GUIDE = say("docs/사용법.md", "docs/guide.md");
const NOW = say("지금 보내기", "Send now"), TEST = say("시험 메일", "Test mail");
const TOKENS = "https://github.com/settings/personal-access-tokens", NEW_YORK = "America/New_York";
const MAIL = /^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$/, GMAIL = /@(gmail|googlemail)\.com$/i;
const AIS = { chatgpt: ["ChatGPT", "https://chatgpt.com"], gemini: ["Gemini", "https://gemini.google.com/app"], claude: ["Claude", "https://claude.ai/new"] };

const KEYS = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+";

let float = null;                                                // 따로 띄운 안내 창. 없으면 안내는 이 탭 안에 있다
const framed = window.top !== window.self;                       // 미리보기나 남의 페이지 안. 창을 열 수 없고 열쇠를 받아서도 안 된다
const $ = (id) => document.getElementById(id) || float?.document.getElementById(id);
/** 기다리기. 다른 창에 가려진 탭의 시계는 느려지므로 두 창의 시계를 함께 쓴다. */
const nap = (ms) => new Promise((done) => { setTimeout(done, ms); float?.setTimeout(done, ms); });

/* ---------------------------------------------------------------- 답. 새로 고쳐도 이어지게 이 탭에만 적어 둔다 (열쇠와 비밀번호는 빼고) */

let a = { step: "start", research: "", keywords: [], authors: [], file: "", counts: null, chat: "", to: "", login: "", repo: null, byHand: false, from: "", papers: "", most: null, alarm: "", ai: "", far: 0 };
const secret = { key: "", app: "", alarm: "" };
const keep = () => { try { sessionStorage.setItem("paperdigest-setup", JSON.stringify(a)); } catch { /* 저장이 막힌 브라우저 */ } };
try { a = { ...a, ...JSON.parse(sessionStorage.getItem("paperdigest-setup") || "{}") }; } catch { /* 처음부터 */ }

/* ---------------------------------------------------------------- 화면 그리기 도구 */

const PARTICLE = /([A-Za-z0-9]) (?=(은|는|이|가|을|를|에|와|과|로|의|도|에서|이나)(?![가-힣]))/g;      // 'Google 에' 처럼 띄어 적은 조사가 다음 줄로 혼자 넘어가지 않게
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (name in el) el[name] = value;
    else el.setAttribute(name, value);
  }
  el.append(...kids.flat(2).filter((x) => x || x === 0).map((x) => typeof x === "string" ? x.replace(PARTICLE, "$1\u00a0") : x));
  return el;
}
const drawn = (html) => { const box = document.createElement("template"); box.innerHTML = html.trim(); return box.content.firstChild; };      // 이 폴더에 적어 둔 그림에만 쓴다
const OUT = '<svg class="out" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6M20 4l-9 9M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const TICK = '<svg class="out" viewBox="0 0 24 24" aria-hidden="true"><path d="m4.5 12.5 5 5 10-11" fill="none" stroke="currentColor" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

/** "{!Install} 누르기" → 버튼 모양이 섞인 글. {from} 은 보내는 주소, {copy} 는 복사 그림, {paste} 는 paste([글을 주는 함수, 이름])의 복사 버튼. */
const rich = (text, paste) => text.split(/(\{[^}]+\})/).map((s) => {
  const m = /^\{([!*]?)([^}]+)\}$/.exec(s), el = m && h("span", { className: `key${{ "!": " green", "*": " blue" }[m[1]] || ""}` });
  if (!m) return s;
  if (m[2] === "paste") return copier(...paste);
  if (m[2] === "copy") el.innerHTML = PD.copyIcon; else el.textContent = m[2] === "from" ? a.from : m[2].replace("Ctrl+", KEYS);
  return el;
});
const link = (label, act) => h("button", { type: "button", className: "link", onclick: act }, label);
const away = (label, url) => h("a", { className: "link", href: url, target: "_blank", rel: "noopener noreferrer", onclick: (e) => { if (openSide(url)) e.preventDefault(); } }, label);
const small = (...kids) => h("p", { className: "small" }, ...kids);
const more = (title, ...kids) => h("details", {}, h("summary", {}, title), h("p", {}, ...kids));
const choice = (title, note, act, tag) => h("button", { type: "button", className: "choice", onclick: act }, h("b", {}, title, tag && h("i", {}, tag)), note && h("small", {}, note));

/** 할 일 안에 놓는 작은 복사 버튼. */
function copier(text, label) {
  const b = h("button", { type: "button", className: "copier", onclick: () => { copy(text()); b.replaceChildren(drawn(TICK), label); } }, drawn(PD.copyIcon), label);
  return b;
}
/** 옆 창에서 차례로 할 일. here 는 옆 창이 아닌 곳에서 하는 일일 때 그곳의 이름. live() 하면 '지금 할 일'로 눈에 띈다. */
function todo(items, { here, paste, before = say("창이 열리면 할 일", "When the window opens") } = {}) {
  const where = h("p", { className: "where" }, here || before);
  const box = h("div", { className: "todo" }, where, h("ol", {}, items.map((text) => h("li", {}, h("div", {}, ...rich(text, paste))))));
  box.live = () => { box.classList.add("live"); if (!here) where.textContent = say("지금 옆 창에서 할 일", "Do this in the window next to the guide"); };
  return box;
}

/** 화면의 알림 한 줄. kind: good, bad, warn, wait. 자리는 notice() 를 둔 곳, 없으면 화면 맨 아래. 같은 말이면 다시 그리지 않는다. */
const notice = () => h("p", { id: "tell", className: "tell", hidden: true, role: "status" });
function tell(kind, ...kids) {
  const line = $("tell"), said = h("span", {}, ...kids), name = `tell ${kind}`;
  if (line.hidden ? !kids.length : kids.length && line.className === name && line.textContent === said.textContent) return;
  line.className = name; line.replaceChildren(said); line.hidden = !kids.length;
  if (kids.length) line.scrollIntoView({ block: "nearest" });
}
/** 화면의 버튼. out 이면 새 창을 여는 버튼, after 면 옆 창에서 할 일을 마친 뒤에 누르는 버튼(테두리만). */
function main(label, act, { out = false, off = false, after = false } = {}) {
  const b = $("main");
  b.hidden = !label;
  if (!label) return;
  b.replaceChildren(...(after ? [drawn(TICK)] : []), label, ...(out ? [drawn(OUT)] : []));
  b.onclick = act; b.disabled = off; b.classList.toggle("after", after);
}
function copy(text) {
  const doc = $("guide").ownerDocument, before = doc.activeElement, box = doc.createElement("textarea");
  box.value = text; box.readOnly = true; box.className = "offscreen";       // 가린 칸(.secret)에서 복사하면 ••• 만 복사된다
  doc.body.append(box); box.select();
  let done = false;
  try { done = doc.execCommand("copy"); } catch { /* 아래로 */ }
  box.remove(); before?.focus?.({ preventScroll: true });
  if (!done) doc.defaultView.navigator.clipboard?.writeText(text).catch(() => {});
}
async function pasted() {
  try { return (await $("guide").ownerDocument.defaultView.navigator.clipboard.readText()).trim(); } catch { return ""; }
}
let receive = null;                                              // 이 화면이 받을 글이 있으면, 칸을 누르지 않고 Ctrl+V 만 해도 받는다
function onPaste(e) {
  if (!receive || /^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
  e.preventDefault(); receive(e.clipboardData.getData("text"));
}

/* ---------------------------------------------------------------- 안내 창 띄우기 */

const canFloat = () => Boolean(window.documentPictureInPicture) && !framed && screen.availWidth >= 1000;
async function popOut() {
  if (float || !canFloat()) return;
  let win;
  try { win = await window.documentPictureInPicture.requestWindow({ width: 400, height: Math.round(screen.availHeight * .8) - 40, preferInitialWindowPlacement: true }); } catch { return; }      // 띄우지 못하면 이 탭에서 그대로
  const doc = win.document, guide = $("guide");
  doc.documentElement.lang = root.lang; doc.documentElement.className = "float"; doc.title = document.title;
  const look = new win.CSSStyleSheet();                          // 모습은 규칙째 옮긴다. 다시 내려받지 않아 곧바로 제 모습으로 보인다
  look.replaceSync([...document.styleSheets].flatMap((sheet) => [...sheet.cssRules]).map((rule) => rule.cssText).join("\n"));
  doc.adoptedStyleSheets = [look];
  doc.body.append(guide); float = win; root.classList.add("apart");
  doc.addEventListener("paste", onPaste);
  win.addEventListener("pagehide", () => {                       // 닫으면 이 탭으로 돌아와 이어진다
    float = null; document.body.prepend(guide); root.classList.remove("apart"); paintFloat();
    if (a.step === "done") main("");
  }, { once: true });
  paintFloat();
}
const paintFloat = () => { $("float").hidden = Boolean(float) || !canFloat() || a.step === "start"; };

/* ---------------------------------------------------------------- 옆에 여는 진짜 창 */

let side = null;
/** 진짜 창이 놓일 자리: 띄운 안내의 옆 빈자리, 아니면 이 탭의 안내 오른쪽. */
function spot() {
  const { availLeft: left = 0, availTop: top = 0, availWidth: wide, availHeight: high } = screen, frame = (x, y, w, h) => `popup=yes,left=${Math.round(x)},top=${Math.round(y)},width=${Math.round(w)},height=${Math.round(h)}`;
  if (float) {
    const from = float.screenX, to = from + float.outerWidth, middle = (from + to) / 2;
    if (middle < left || middle > left + wide) return frame(left, top, wide, high);             // 안내를 다른 모니터로 옮겼으면 이 모니터를 다 쓴다
    return middle > left + wide / 2 ? frame(left, top, Math.max(from - left, 520), high) : frame(Math.min(to, left + wide - 520), top, Math.max(left + wide - to, 520), high);
  }
  if (innerWidth < 920) return "";
  const zoom = Math.min(3, Math.max(.4, outerWidth / innerWidth)), pane = $("guide").offsetWidth * zoom, bar = outerHeight - innerHeight * zoom;
  return frame(screenX + pane, screenY + bar, outerWidth - pane, innerHeight * zoom - 64);
}
function openSide(name) {
  const url = address(name), open = (win) => { try { return win.open(url, "pd-side", spot()); } catch { return null; } };
  side = open(window) || (float && open(float));
  if (!side) tell("warn", say("새 창이 막혔어요. ", "The new window was blocked. "), h("a", { className: "link", href: url, target: "_blank", rel: "noopener noreferrer" }, say("여기를 눌러 여세요", "Press here to open it")));
  return Boolean(side);
}
const closeSide = () => { try { side?.close(); } catch { /* 창을 다룰 수 없게 막는 사이트 */ } side = null; };

const mine = (path = "") => `https://github.com/${a.repo?.full || `${a.login}/PaperDigest`}${path}`;
const page = (path) => encodeURI(mine(path));
/** 새 창으로 여는 곳. repo, key, alarm, app 은 이름으로, 나머지는 주소 그대로. */
function address(name) {
  const [owner, template] = TEMPLATE.split("/"), stamp = Math.random().toString(36).slice(2, 7);
  const ask = (url, values) => `${url}?${new URLSearchParams(values).toString().replace(/\+/g, "%20")}`;
  if (name === "repo") return ask("https://github.com/new", { template_owner: owner, template_name: template, owner: "@me", name: "PaperDigest", visibility: "private" });
  if (name === "alarm") return ask(`${TOKENS}/new`, { name: `PaperDigest alarm ${stamp}`, description: say("아침마다 논문 메일을 깨우는 알람의 열쇠", "Lets the morning alarm wake PaperDigest"), expires_in: "none", actions: "write" });
  if (name === "key") return ask(`${TOKENS}/new`,
    { name: `PaperDigest setup ${stamp}`, description: say("PaperDigest 설치 페이지가 하루 동안 쓰는 열쇠", "Used for one day by the PaperDigest setup page"),
      expires_in: "1", contents: "write", secrets: "write", actions: "write", ...(PD.english && { workflows: "write" }) });
  return name === "app" ? "https://myaccount.google.com/apppasswords" : name;
}

/* ---------------------------------------------------------------- 뒤에 남는 탭: 전체 구조 그림 */

const seen = new Map();                                          // 낱말 → 지난 7일에 나온 논문 수 (Europe PMC)
const amount = ({ keywords: k, authors: n }) => say(`키워드 ${k}줄, 연구자 ${n}명`, `${k} line${k === 1 ? "" : "s"} of keywords, ${n} researcher${n === 1 ? "" : "s"}`);
const words = () => (a.counts ? amount(a.counts) : [...a.keywords, ...a.authors].join(", "));
let part;                                                        // 지금 설정하는 곳 (map.js 의 번호). 시작 화면에서는 없다
const chosen = (x) => Boolean(x) && x !== "no";                   // 고르는 일(a.papers, a.alarm, a.ai): "" 아직 묻지 않음, "no" 하지 않음, 나머지는 한 것
/** 그림의 표시만 옮긴다. 메일함은 첫 메일이 나가야, 알람과 AI 는 달아야 끝난 곳이다. */
const paintMap = () => PD.map.show(part, (n) => n !== part && n < a.far && (n !== 3 || job.state === "sent" || Boolean(a.came)) && (n !== 4 || chosen(a.alarm)) && (n !== 5 || chosen(a.ai)),
                                   [words(), a.repo?.full, a.from, a.to, say("매일 아침 6시 45분 무렵", "Every morning around 6:45"), AIS[a.ai]?.[0]]);
/** 고르는 일 가운데 아직 묻지 않은 것. 다 물었으면 끝. */
const rest = () => (!a.only && ["papers", "alarm", "ai"].find((what) => !a[what])) || "done";

/** 받게 될 메일의 예시. 첫 화면에서 눌러야 보인다. */
function showMail() {
  const doc = $("guide").ownerDocument, box = h("dialog", { className: "peek", onclick: (e) => { if (e.target === box) box.close(); }, onclose: () => box.remove() },
    h("div", { className: "mail" }, h("header", {}, h("img", { src: "setup/plane.svg", alt: "" }), h("b", {}, say("논문 알리미", "PaperDigest")), h("em", {}, say("예시", "Example"))),
      h("h2", {}, say("일일 새 논문 1편", "1 new paper today")),
      h("article", {}, h("span", { className: "tag" }, "AI 9/10"), h("h3", {}, h("mark", {}, "PINK1"), " activity sets the pace of ", h("mark", {}, "mitophagy"), " in human neurons"), h("p", {}, "Example J Cell Biol"),
        h("p", { className: "point" }, say("PINK1 활성이 손상된 미토콘드리아를 없애는 속도를 정한다.", "PINK1 activity sets how fast damaged mitochondria are cleared.")),
        h("div", { className: "mine" }, h("b", {}, say("내 연구와의 관련성", "How it relates to your research")), say("내 연구 주장(PINK1 활성이 먼저 필요함)을 뒷받침한다.", "Supports your claim that PINK1 activity is needed first."))),
      h("footer", {}, say("지어낸 논문이에요. 진짜 메일에는 내 낱말로 찾은 새 논문이 와요.", "This paper is made up. Your mail brings real new papers with your words.")),
      h("button", { type: "button", className: "shut", onclick: () => box.close() }, say("닫기", "Close"))));
  doc.body.append(box); box.showModal();
}

/* ---------------------------------------------------------------- 화면 옮기기 */

const depth = () => history.state?.depth || 0;
function go(step, { replace = false } = {}) {
  history[replace ? "replaceState" : "pushState"]({ step, depth: depth() + (replace ? 0 : 1) }, "");
  a.step = step; keep(); show();
}
window.addEventListener("popstate", (e) => { a.step = e.state?.step || "start"; keep(); show(); });

function show() {
  if (a.step === "install" && job.state === "idle" && (!secret.key || !secret.app)) a.step = secret.key ? "app" : "key";        // 새로 고쳐 열쇠가 사라졌으면
  if (/^alarm-[12]$/.test(a.step) && !secret.alarm) a.step = "alarm-0";
  const s = (screens[a.step] || screens.start)(), first = !$("screen").dataset.shown;
  $("screen").dataset.shown = "yes";
  $("guide").classList.toggle("begin", a.step === "start");
  $("back").hidden = framed || !depth();
  receive = s.receive || null;
  const title = h("h1", { tabIndex: -1 }, s.title);
  $("screen").replaceChildren(...[s.crumbs, title, s.note && h("p", { className: "note" }, s.note), h("div", { className: "body" }, ...(s.body || []), !s.body?.some?.((el) => el?.id === "tell") && notice())].filter(Boolean));
  $("screen").scrollTop = 0;
  main(...(s.main || [""]));
  part = s.part; a.far = Math.max(a.far, part || 0); keep();
  paintJob(); paintFloat();
  const input = $("screen").querySelector("[data-first]");
  if (!first || input) (input || title).focus({ preventScroll: true });
  s.ready?.();
}

const NEXT = say("다음", "Next");
const enter = (e) => { if (e.key === "Enter" && !e.isComposing && !(e.target.tagName === "TEXTAREA" && !e.ctrlKey && !e.metaKey)) { e.preventDefault(); if (!$("main").disabled) $("main").click(); } };

/** 옆 창에서 하는 일: 창 열기(또는 보낼 글 복사) → 옆 창에서 차례로 → 했어요.
    text 는 창을 열면서 복사해 둘 글, url 이 없으면 이미 열어 둔 창에서 이어서 하는 일. */
function doing({ items, scene, url, open, text, paste, done = say("했어요", "Done"), then, extra = [], fill = a, here, ...s }) {
  const list = todo(items || PD.scenes(fill)[scene].todo, { here, paste, ...(!url && { before: say("복사한 뒤 할 일", "After copying") }) }), again = link(!text ? say("창 다시 열기", "Open the window again") : url ? say("다시 복사하고 열기", "Copy and open again") : say("다시 복사하기", "Copy it again"), () => launch());
  const launch = () => {
    tell("");
    if (text) copy(text());
    if (url) openSide(url); else tell("good", say("복사했어요. 이제 붙여 넣으세요.", "Copied. Now paste it."));
    list.live(); again.hidden = false; main(done, then, { after: true });
  };
  again.hidden = true;
  return { ...s, body: [list, notice(), again, scene && PD.pictures(scene, fill), ...extra], ready: () => { if (!url && !text) list.live(); },
           main: url || text ? [open || say("보낼 글 복사하기", "Copy the text"), launch, { out: Boolean(url) }] : [done, then, { after: true }] };
}

/** 옆 창에서 복사해 오는 일 (열쇠, 앱 비밀번호, AI 의 답): 창 열기 → 옆 창에서 차례로 → 복사했어요 → 맞는지 보고 다음.
    붙여 넣는 칸은 클립보드를 읽지 못할 때만 보인다. 처음부터 보이면 그것부터 눌러야 하는 줄 안다.
    check(글) 은 { bad 까닭, renew 새로 만들어야 하는지 } 또는 { kind, said 할 말, label, next } 를 준다. */
function pasting({ items, scene, open, label, check, checking, long = false, extra = [], ...s }) {
  let busy = false, turn = 0, wrong = "";
  const step = a.step, list = todo(items || PD.scenes()[scene].todo), again = link(say("창 다시 열기", "Open the window again"), () => launch());
  const box = h(long ? "textarea" : "input", { className: long ? "field" : "field secret", autocomplete: "off", spellcheck: false, ariaLabel: label, placeholder: label, hidden: true, onkeydown: enter, onpaste: () => setTimeout(() => look(box.value)) });
  const look = async (text) => {
    if (busy || !text.trim()) return;
    busy = true; turn++;
    if (checking) tell("wait", checking);
    const { bad, renew, kind = "good", said, label: go = NEXT, next } = await check(text.trim());
    busy = false;
    if (a.step !== step) return;                                   // 기다리는 동안 다른 화면으로 갔다
    if (!bad) { closeSide(); $("screen").querySelector(".body").classList.add("ok"); tell(kind, ...[].concat(said)); main(go, next); $("main").focus(); return; }
    wrong = box.value.trim(); box.select(); tell("bad", bad);
    if (renew) { box.value = ""; box.hidden = again.hidden = true; main(open, launch, { out: true }); }
  };
  const take = async () => {
    const mine = ++turn, typed = box.value.trim();
    if (typed && typed !== wrong) return look(typed);
    nap(400).then(() => { if (mine === turn) { box.hidden = false; tell("wait", ...rich(say("브라우저가 물으면 '허용'을 누르세요. 아니면 위의 칸에 {Ctrl+V} 하세요.", "If the browser asks, press Allow. Or press {Ctrl+V} in the box above."))); } });
    const text = await pasted();
    if (mine !== turn || a.step !== step) return;                  // 기다리는 동안 직접 붙여 넣었다
    if (text) return look(text);
    turn++; box.hidden = false; box.focus();
    tell("", ...rich(say("위의 칸을 누르고 {Ctrl+V} 를 누르세요.", "Click the box above and press {Ctrl+V}."))); main(say("확인", "Check"), take);
  };
  const ready = () => { list.live(); main(say("복사했어요", "I copied it"), take, { after: true }); };
  const launch = () => { tell(""); openSide(scene); again.hidden = false; ready(); };
  again.hidden = true;
  return { ...s, body: [list, box, notice(), again, scene && PD.pictures(scene, a), ...extra], main: open ? [open, launch, { out: true }] : [""], ready: () => { if (!open) ready(); }, receive: look };
}

/** 낱말을 하나씩 넣는 칸. counted 면 낱말 옆에 숫자 자리를 미리 비워 두고, 나중에 숫자만 채운다 (글자를 치는 동안 화면이 움직이지 않게). */
function chips(list, { placeholder, label, clean, changed, counted }) {
  const numbers = new Map(), number = (word) => { const n = seen.get(word); return n || n === 0 ? say(`${n.toLocaleString()}편`, n.toLocaleString()) : ""; };
  const input = h("input", { type: "text", placeholder, ariaLabel: label, autocomplete: "off", spellcheck: false, "data-first": "" });
  const box = h("div", { className: "chips", onclick: () => input.focus() }, input);
  const draw = () => {
    box.querySelectorAll(".chip").forEach((c) => c.remove());
    list.forEach((word, i) => {
      if (counted) numbers.set(word, h("small", {}, number(word)));
      input.before(h("span", { className: "chip" }, word, numbers.get(word), h("button", { type: "button", ariaLabel: say(`${word} 빼기`, `Remove ${word}`), onclick: () => { list.splice(i, 1); update(); input.focus(); } }, "×")));
    });
    input.placeholder = list.length ? "" : placeholder;
  };
  const update = () => { keep(); draw(); changed(); };
  const add = () => {
    for (const word of input.value.split(/[,，;\n]/).map(clean)) if (word && !list.some((x) => x.toLowerCase() === word.toLowerCase())) list.push(word);
    input.value = ""; update();
  };
  input.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    if ((e.key === "Enter" || e.key === ",") && input.value.trim()) { e.preventDefault(); add(); } else if (e.key === "Backspace" && !input.value && list.length) { list.pop(); update(); } else enter(e);
  });
  input.addEventListener("input", () => { if (/[,\n]/.test(input.value)) add(); else changed(); });
  input.addEventListener("blur", () => { if (input.value.trim()) add(); });
  draw();
  return { box, typing: () => input.value.trim(), add, count: (word) => { if (numbers.has(word)) numbers.get(word).textContent = number(word); } };
}

/* ---------------------------------------------------------------- 화면: 시작과 관심사 */

const sheet = () => a.file || PD.fillForm(TEXT.form, a);           // 저장할 관심사 파일
const LAST = TEXT.ask.trimEnd().split("\n").pop();                  // 부탁할 글의 마지막 줄. 이 뒤에 내 연구를 붙인다
const request = () => `${TEXT.ask.trimEnd()}\n${a.research.trim() || say("(아직 적지 않았습니다. 먼저 내 연구를 물어봐 주세요)", "(Nothing yet. Please ask me about my research first)")}\n`;
/** 한 가지를 세 장면에 나눠 하는 일의 차례표. 한 장면에 한 가지만 한다. */
const crumbs = (names, now) => h("ol", { className: "crumbs" }, names.map((name, n) => h("li", { className: n === now ? "now" : n < now ? "done" : "" }, name)));
const CHAT = [say("글 복사", "Copy"), say("붙여 넣고 보내기", "Paste and send"), say("답 가져오기", "Bring the answer")], ALARM = [say("열쇠", "Key"), say("알람 넣기", "Alarm"), say("허락", "Permission")];
const ownWords = () => link(say("그냥 내가 적을래요", "I will type the words myself"), () => { a.file = ""; keep(); go("keywords"); });
const asked = () => small(say("로그인이나 비밀번호를 물으면 그 창에 적으세요.", "If that window asks you to sign in or for a password, enter it there."));

/** 붙여 넣은 GitHub 열쇠를 use(열쇠) 로 써 본다. 안 되면 까닭({ bad, renew }, pasting 의 check 가 주는 것), 되면 null. */
async function tryKey(value, use) {
  const key = value.replace(/\s/g, "");
  if (!/^github_pat_\w{20,}$/.test(key)) return { bad: say("열쇠는 github_pat_ 로 시작해요. 열쇠 옆의 복사 버튼을 다시 눌러 주세요.", "A key starts with github_pat_. Please press the copy button next to the key again.") };
  try { await PD.patiently(() => use(key), 3, nap, ["offline", "busy", "scope"]); return null; } catch (e) {
    return { renew: !["offline", "busy"].includes(e.code), bad: {
      offline: say("GitHub 에 연결하지 못했어요. 인터넷을 확인하고 다시 눌러 주세요.", "Could not reach GitHub. Check your connection and press again."),
      busy: say("GitHub 가 바빠요. 잠시 뒤 다시 눌러 주세요.", "GitHub is busy. Please press again in a moment."),
      key: say("쓸 수 없는 열쇠예요. 새로 만들어 주세요.", "This key does not work. Please make a new one."),
    }[e.code] || say("이 열쇠에는 PaperDigest 저장소가 들어 있지 않아요. 새로 만들면서 ①에서 PaperDigest 를 골라 주세요.", "This key does not open your PaperDigest repository. Please make a new one and pick PaperDigest in step 1.") };
  }
}
const KEY = { open: say("열쇠 만들기 창 열기", "Open the key page"), label: say("github_pat_ 로 시작하는 열쇠", "The key that starts with github_pat_"), checking: say("열쇠를 확인하고 있어요", "Checking the key") };

const screens = {
  start() {
    const about = (question, answer) => [h("dt", {}, question), h("dd", {}, answer)], begin = async () => { await popOut(); go("research"); };
    const stuck = framed ? h("p", { className: "tell warn" }, h("span", {}, say("이 미리보기 안에서는 GitHub 창을 열 수 없어요. ", "GitHub cannot be opened from inside this preview. "), location.protocol === "https:"
      ? h("a", { className: "link", href: location.href, target: "_blank", rel: "noopener" }, say("새 창에서 열기", "Open it in its own window")) : say("이 파일을 내려받아 Chrome 이나 Edge 로 여세요.", "Download this file and open it in Chrome or Edge.")))
      : innerWidth < 920 && h("p", { className: "tell warn" }, h("span", {}, say("컴퓨터에서 열면 훨씬 쉬워요.", "This is much easier on a computer.")));
    return {
      title: say("매일 아침, 내 분야 새 논문이 메일로 와요", "New papers in your field, in your inbox every morning"),
      body: [stuck, h("dl", { className: "about" },
        about(say("무엇을 하는 페이지인가요?", "What is this page for?"), say("논문 메일 프로그램 PaperDigest 를 무료로 설치해요.", "It sets up PaperDigest, a free program that mails new papers.")),
        about(say("왜 필요한가요?", "Why do I need it?"), say("GitHub 와 Google 에서 누를 곳을 하나씩 알려 줘요.", "It shows you where to press on GitHub and Google, one by one.")),
        about(say("어떻게 쓰나요?", "How do I use it?"), canFloat() ? say("이 안내를 옆에 띄워 두고, 열리는 진짜 창에서 따라 하세요.", "Keep it at the side and follow along in the real windows.")
          : say("이 안내를 켜 둔 채, 열리는 진짜 창에서 따라 하세요.", "Keep it open and follow along in the real windows.")),
        h("dt", {}, say("얼마나 걸리나요?", "How long does it take?")), h("dd", {}, h("ul", { className: "times" }, PD.map.times.map(([what, time]) => h("li", {}, what, " ", h("b", {}, time)))))),
        drawn(PD.sideBySide(canFloat() ? "right" : "left")), link(say("어떤 메일이 오는지 보기", "See what the mail looks like"), showMail)],
      main: framed ? [""] : [canFloat() ? say("안내를 옆에 띄우고 시작하기", "Put the guide at the side and start") : say("시작하기", "Start"), begin],
    };
  },

  research() {
    const next = () => go("who"), ready = () => { $("main").disabled = !box.value.trim(); };
    const box = h("textarea", { className: "field", value: a.research, maxLength: 600, "data-first": "", ariaLabel: say("내 연구", "Your research"), onkeydown: enter,
      placeholder: say("예) 파킨슨병 모델에서 손상된 미토콘드리아가 없어지는 원리를 연구해요", "e.g. How damaged mitochondria are cleared in models of Parkinson's disease"),
      oninput: () => { a.research = box.value; keep(); ready(); } });
    return { part: 0, title: say("어떤 연구를 하세요?", "What do you work on?"), note: say("한 문장이면 돼요.", "One sentence is enough."), ready,
             body: [box, link(say("건너뛰기", "Skip"), next), h("p", { className: "hint" }, say("이 안내는 다른 창을 눌러도 늘 위에 떠 있어요. 맨 위를 끌어 오른쪽이나 왼쪽에 두세요.", "This guide stays on top of other windows. Drag it by its top edge to the right or the left."))],
             main: [NEXT, next] };
  },

  who: () => ({
    part: 0, title: say("찾을 낱말은 누가 고를까요?", "Who picks the search words?"),
    body: [h("div", { className: "choices" },
      choice(say("AI 에게 맡길래요", "Let my AI do it"), say("쓰는 AI 채팅에 부탁하고 답을 가져와요", "Ask the AI chat you use and bring back its answer"), () => go("ask"), say("추천", "Best")),
      choice(say("내가 적을래요", "I will"), say("영어 낱말 몇 개면 돼요", "A few words are enough"), () => { a.file = ""; keep(); go("keywords"); }))],
  }),

  ask: () => ({
    part: 0, title: say("어느 AI 에게 부탁할까요?", "Which AI will you ask?"), note: say("평소 쓰는 것으로 고르세요. 무료 계정이면 충분해요.", "Pick the one you use. A free account is enough."),
    body: [h("div", { className: "choices" }, Object.entries(AIS).map(([id, [name]]) => choice(name, "", () => { a.chat = id; keep(); go("chat-0"); })))],
  }),

  "chat-0"() {
    const [name, url] = AIS[a.chat] || AIS.chatgpt;
    return { part: 0, crumbs: crumbs(CHAT, 0), title: say("부탁할 글을 복사해요", "Copy the request"), note: say("제가 미리 써 두었어요. 내 연구도 들어 있어요.", "It is already written, with your research in it."),
             body: [h("div", { className: "letter", ariaHidden: "true" }, request().slice(0, 170), " …")],
             main: [say(`복사하고 ${name} 열기`, `Copy it and open ${name}`), () => { copy(request()); go("chat-1"); openSide(url); }, { out: true }] };
  },

  "chat-1"() {
    const [name, url] = AIS[a.chat] || AIS.chatgpt, list = todo([say("옆 창의 채팅 칸 누르기", "Click the chat box in that window"), say("{Ctrl+V} 로 붙여 넣기", "Paste with {Ctrl+V}"), say("보내기 {Enter}", "Send it {Enter}")]);
    return { part: 0, crumbs: crumbs(CHAT, 1), title: say(`${name} 에 붙여 넣고 보내요`, `Paste it into ${name} and send it`), body: [list, notice(), link(say("다시 복사하고 열기", "Copy and open again"), () => { tell(""); copy(request()); openSide(url); }), asked()],
             main: [say("보냈어요", "I sent it"), () => go("chat-2"), { after: true }], ready: list.live };
  },

  "chat-2": () => pasting({
    part: 0, crumbs: crumbs(CHAT, 2), title: say("답이 다 나오면 복사해 와요", "When the answer is complete, copy it"), long: true, label: say("AI 의 답", "The answer"),
    items: [say("답이 끝까지 나올 때까지 기다리기", "Wait until the answer is complete"), say("맨 아래 ③ 상자의 {copy} 누르기", "Press {copy} on box ③ at the bottom")],
    extra: [more(say("③ 상자가 안 보여요", "I do not see box ③"), say("답 전체를 복사해도 돼요. 답 바로 아래의 복사 버튼을 누르세요. AI 가 무엇을 물었으면 먼저 답해 주세요.", "You can copy the whole answer with the copy button right below it. If the AI asked you something, answer it first.")), ownWords()],
    check(text) {
      const own = text.includes(LAST), file = PD.tidyAnswer(own ? text.slice(text.lastIndexOf(LAST) + LAST.length) : text), it = PD.readInterests(file);
      if (!file || !it.ok) return { bad: own ? say("아직 내가 보낸 글이 복사돼 있어요. AI 의 답에서 ③ 상자의 복사 버튼을 눌러 주세요.", "The copied text is still your own request. Press the copy button of box ③ in the answer.")
        : say("관심사 글이 아니에요. AI 의 답에서 ③ 상자의 복사 버튼을 눌러 주세요.", "This is not the finished file. Press the copy button of box ③ in the answer.") };
      Object.assign(a, { file, counts: it.counts, keywords: [], authors: [] }); keep();
      return { said: say(`잘 받았어요. ${amount(it.counts)}이에요.`, `Got it: ${amount(it.counts)}.`), next: () => go("account") };
    },
  }),

  keywords() {
    const korean = /[ㄱ-ㅎㅏ-ㅣ가-힣]/, changed = () => {
      const busy = a.keywords.find((w) => seen.get(w) > 300);
      if (a.keywords.some((w) => korean.test(w)) || korean.test(words.typing())) tell("warn", say("논문은 영어로 쓰여 있어요. 영어로 적어 주세요.", "Papers are in English, so please use English words."));
      else if (busy) tell("warn", say(`${busy} 은(는) 너무 흔해요. 더 좁은 말이 좋아요.`, `${busy} is very common. A narrower word works better.`));
      else tell("");
      $("main").disabled = !a.keywords.length && !words.typing();
      a.keywords.filter((w) => !korean.test(w)).forEach(count);
    };
    const words = chips(a.keywords, { placeholder: "mitophagy", label: say("찾을 낱말", "Search words"), clean: PD.cleanTerm, changed, counted: true });
    const count = async (word) => {                                // 지난 7일에 몇 편 나왔는지. 덤이라 안 되면 조용히 넘어간다
      if (seen.has(word)) return;
      seen.set(word, null);
      try { seen.set(word, await PD.recent(word)); } catch { return; }
      if (a.step === "keywords") { words.count(word); changed(); }
    };
    return { part: 0, title: say("무엇을 찾을까요?", "What should it look for?"), note: say("영어 낱말을 적고 Enter 를 누르세요. 여러 개면 더 좋아요.", "Type a word and press Enter. Several are better."), ready: changed,
             body: [words.box, small(say("낱말 옆의 숫자는 지난 7일에 나온 논문 수예요.", "The number next to a word: papers of the last 7 days."))], main: [NEXT, () => { words.add(); if (a.keywords.length) go("authors"); }] };
  },

  authors() {
    const next = () => { names.add(); go("account"); }, changed = () => {
      const typed = names.typing(), latin = [...a.authors, typed].filter(Boolean).every((n) => /[A-Za-zÀ-ÿ]/.test(n));
      if (latin) tell(""); else tell("warn", say("영어 이름으로 적어 주세요. 예) Richard Youle", "Please use Latin letters, e.g. Richard Youle"));
      $("main").disabled = !latin;
      const label = a.authors.length || typed ? NEXT : say("없어요, 다음", "None, next");
      if ($("main").textContent !== label) $("main").textContent = label;
    };
    const names = chips(a.authors, { placeholder: "Richard Youle", label: say("연구자", "Researchers"), clean: PD.cleanTerm, changed });
    return { part: 0, title: say("챙겨 보는 연구자가 있나요?", "Any researchers you follow?"), note: say("영어 이름을 적으면, 그분의 새 논문이 점수를 더 받아 위로 올라와요.", "Their new papers score higher and move up in the mail."),
             body: [names.box], main: [NEXT, next], ready: changed };
  },

/* ---------------------------------------------------------------- 화면: GitHub */

  account: () => ({
    part: 1, title: say("GitHub 계정이 있나요?", "Do you have a GitHub account?"), note: say("매일 밤 논문을 대신 찾아 줄 무료 서비스예요.", "It is the free service that looks for papers every night."),
    body: [h("div", { className: "choices" }, choice(say("있어요", "Yes"), "", () => go("repo")), choice(say("없어요", "No"), say("지금 같이 만들어요", "Let us make one now"), () => go("signup")))],
  }),

  signup: () => doing({
    part: 1, title: say("GitHub 에 가입해요", "Sign up for GitHub"), url: "https://github.com/signup", open: say("가입 창 열기", "Open the sign-up page"), done: say("가입했어요", "I signed up"),
    items: [say("이메일, 비밀번호, 영문 아이디 적기", "Enter your email, a password and a username"), say("메일로 온 숫자 적기", "Type the code from the mail"), say("요금제를 물으면 {Free}", "If it asks about plans: {Free}")],
    then: () => go("repo"),
  }),

  repo: () => doing({
    part: 1, title: say("내 저장소를 만들어요", "Make your own repository"), note: say("프로그램과 내 설정이 담기는 나만의 폴더예요.", "A private folder for the program and your settings."),
    scene: "repo", url: "repo", open: say("GitHub 창 열기", "Open GitHub"), done: say("만들었어요", "I made it"), then: () => go(a.byHand ? "user" : "key"),
    extra: [more(say("이미 있다고 나와요", "It says the name already exists"), say("전에 만든 것이 있는 거예요. 새로 만들지 말고 '만들었어요'를 누르세요.", "You made it before. Do not make another one, just press \"I made it\".")), asked()],
  }),

  key: () => pasting({
    part: 1, title: say("열쇠를 하나 만들어요", "Make a key"), note: say("이 열쇠가 있으면 나머지 설정은 제가 대신 해요.", "With this key, the guide does the rest of the setup for you."),
    scene: "key", ...KEY,
    extra: [small(say("이 저장소 하나만 열고, 하루 뒤 저절로 사라져요. 어디에도 저장하지 않아요.", "It opens only this repository and expires in a day. It is not saved anywhere.")), asked(),
            link(say("열쇠 없이 직접 할래요", "I will do it by hand, without a key"), () => { a.byHand = true; keep(); go("user"); })],
    async check(value) {
      const wrong = await tryKey(value, async (key) => {
        const { login, ...repo } = await PD.findRepo(PD.github(key));
        secret.key = key; Object.assign(a, { login, repo, byHand: false, keyed: true }); keep();
      });
      if (wrong) return wrong;
      const next = () => go(a.from && secret.app && a.to ? "install" : "from");
      return a.repo.open ? { kind: "warn", label: say("괜찮아요, 다음", "That is fine, next"), next, said: [say("이 저장소는 누구나 볼 수 있어요. 적은 관심사도 보여요. ", "Anyone can see this repository, and your interests with it. "), away(say("비공개로 바꾸기", "Make it private"), mine("/settings"))] }
        : { said: say("좋아요. 저장소와 이어졌어요.", "Great, your repository is connected."), next };
    },
  }),

  user() {
    const clean = (s) => s.trim().replace(/^(https?:\/\/)?(www\.)?github\.com\//i, "").replace(/^@/, "").split("/")[0], fine = () => /^[a-z\d](?:[a-z\d]|-(?=[a-z\d])){0,38}$/i.test(clean(box.value));
    const next = () => { if (fine()) { a.login = clean(box.value); a.repo = { full: `${a.login}/PaperDigest`, branch: "main", open: false }; keep(); go("from"); } };
    const ready = () => { $("main").disabled = !fine(); };
    const box = h("input", { className: "field", type: "text", value: a.login, autocomplete: "username", spellcheck: false, placeholder: "my-name", "data-first": "", ariaLabel: say("GitHub 아이디", "GitHub username"), onkeydown: enter, oninput: ready });
    return { part: 1, title: say("GitHub 아이디가 뭐예요?", "What is your GitHub username?"), note: say("주소 github.com/ 뒤에 나오는 이름이에요.", "It is the name after github.com/ in the address."), main: [NEXT, next], ready,
             body: [box, link(say("열쇠로 자동으로 할래요", "Use a key and let the guide do it"), () => { a.byHand = false; keep(); go("key"); })] };
  },

/* ---------------------------------------------------------------- 화면: Gmail 과 받을 주소 */

  from() {
    const fine = () => MAIL.test(box.value.trim()) && GMAIL.test(box.value.trim()), next = () => { if (fine()) { a.from = box.value.trim(); keep(); go("app"); } };
    const ready = () => {
      $("main").disabled = !fine();
      const domain = box.value.trim().toLowerCase().split("@")[1] || "", typing = ["gmail.com", "googlemail.com"].some((name) => name.startsWith(domain));      // gmail.co 까지 쳤을 때는 아직 아니다
      if (MAIL.test(box.value.trim()) && !typing) tell("warn", say("보내는 메일은 개인 Gmail 이어야 해요. 회사·학교 계정은 안 돼요.", "The sending address must be a personal Gmail. Work and school accounts do not work.")); else tell("");
    };
    const box = h("input", { className: "field", type: "email", value: a.from, autocomplete: "email", spellcheck: false, placeholder: "name@gmail.com", "data-first": "", ariaLabel: say("보내는 Gmail 주소", "Sending Gmail address"), onkeydown: enter, oninput: ready });
    return { part: 2, title: say("어느 Gmail 로 보낼까요?", "Which Gmail should send it?"), note: say("이 계정이 논문 메일을 보내요. 평소 쓰는 Gmail 이어도 돼요.", "This account sends the paper mails. Your everyday Gmail is fine."), main: [NEXT, next], ready,
             body: [box, away(say("새 Gmail 만들기", "Make a new Gmail"), "https://accounts.google.com/signup")] };
  },

  app: () => pasting({
    part: 2, title: say("앱 비밀번호를 만들어요", "Make an app password"), note: say("Gmail 비밀번호 대신 쓰는 16자리예요.", "16 letters used instead of your Gmail password."),
    scene: "app", open: say("Google 창 열기", "Open Google"), label: say("16자리 앱 비밀번호", "The 16-letter app password"),
    extra: [more(say("만들 수 없다고 나와요", "It says I cannot make one"), say("2단계 인증을 먼저 켜야 해요. 회사·학교 계정에서는 안 돼요. ", "Turn on 2-Step Verification first. Work and school accounts do not work. "),
      away(say("2단계 인증 켜는 창 열기", "Open 2-Step Verification"), "https://myaccount.google.com/signinoptions/two-step-verification")), asked()],
    check(value) {
      const letters = value.replace(/\s/g, "");
      if (!/^[a-z]{16}$/i.test(letters)) return { bad: say("영문자 16자리가 아니에요. 다시 복사해 주세요.", "That is not 16 letters. Please copy them again.") };
      secret.app = letters;
      return { said: say("좋아요. 이제 거의 다 됐어요.", "Great, almost there."), next: () => { if (job.state === "trouble") job.state = "idle"; go("to"); } };
    },
  }),

  to() {
    const next = () => go(a.byHand ? "hand-0" : "install"), use = (address) => { a.to = address; keep(); next(); }, fine = () => MAIL.test(box.value.trim());
    const other = () => { list.hidden = true; box.hidden = false; box.focus(); main(NEXT, () => { if (fine()) use(box.value.trim()); }); ready(); }, ready = () => { $("main").disabled = !fine(); };
    const box = h("input", { className: "field", type: "email", value: a.to === a.from ? "" : a.to, autocomplete: "email", spellcheck: false, placeholder: "name@example.com", hidden: true, ariaLabel: say("받을 메일 주소", "Your mail address"), onkeydown: enter, oninput: ready });
    const list = h("div", { className: "choices" }, choice(say("같은 Gmail 로", "The same Gmail"), a.from, () => use(a.from)), choice(say("다른 메일로", "Another address"), say("학교나 회사 메일도 돼요", "Work or school mail is fine"), other));
    return { part: 3, title: say("메일은 어디로 받을까요?", "Where should the mail go?"), body: [list, box], ready: () => { if (a.to && a.to !== a.from) other(); } };
  },

/* ---------------------------------------------------------------- 화면: 첫 메일 */

  install() {
    if (job.state === "idle") {
      const facts = [[say("찾는 말", "Look for"), words()], [say("저장소", "Repository"), a.repo?.full], [say("보내는 곳", "Sent by"), a.from], [say("받는 곳", "Mail to"), a.to]];
      return { part: 3, title: say("이대로 설치할까요?", "Set it up like this?"), note: say("누르면 제가 저장소에 넣고 첫 메일까지 보내요.", "The guide puts this into your repository and sends the first mail."),
               body: [h("dl", { className: "facts" }, facts.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))], main: [say("설치하기", "Set it up"), () => { work(); show(); }] };
    }
    return { part: 3, title: job.state !== "trouble" ? say("설치하고 있어요", "Setting it up") : later() ? say("조금 늦게 와요", "It will be a little late")
      : ["login", "key", "scope"].includes(job.trouble) ? say("한 가지만 고치면 돼요", "One thing to fix") : say("잠깐 멈췄어요", "It stopped for a moment"), body: [h("ul", { className: "jobs", id: "jobs" }), h("div", { id: "asking", className: "choices" })] };
  },

  mail() {
    const came = () => choice(say("왔어요!", "Yes!"), "", () => { a.came = true; keep(); go(rest()); }), list = h("div", { className: "choices" });
    const late = () => {
      list.replaceChildren(came(),
        ...(a.byHand ? [choice(say("비밀값 고치기", "Fix a secret"), say("이름 옆 연필", "The pencil next to it"), () => openSide(page("/settings/secrets/actions")))]
          : [choice(say("다시 보내기", "Send it again"), "", () => { job.state = "idle"; work(); go("install"); }), choice(say("받는 주소 고치기", "Change the address"), "", () => { job.state = "idle"; go("to"); })]),
        choice(say("실행 기록 보기", "Look at the run"), "GitHub", () => openSide(job.url || page(`/actions/workflows/${FLOW}`))));
      tell("warn", say("스팸함도 보세요. 몇 분 더 걸리기도 해요.", "Look in the spam folder too. It can take a few more minutes."));
    };
    list.append(came(), choice(say("안 왔어요", "Not yet"), "", late));
    return { part: 3, title: say("메일이 왔나요?", "Did the mail arrive?"), body: [notice(), list],
      note: a.byHand ? say(`몇 분 뒤 ${a.to} 로 와요.`, `It comes to ${a.to} in a few minutes.`)
        : job.zero ? say("지난 7일에 맞는 논문이 없어 시험 메일을 보냈어요.", "No papers matched in the last 7 days, so a test mail was sent.") : say(`${a.to} 로 보냈어요.`, `It was sent to ${a.to}.`) };
  },

/* ---------------------------------------------------------------- 화면: 고르는 일. 한 통의 최대 논문 수 (config.toml 의 max_papers) */

  papers: () => ({
    part: 3, title: say("메일에 논문을 몇\u00a0편까지 실을까요?", "How many papers may one mail hold?"), note: say("점수가 높은 논문부터 실려요.", "The papers with the highest scores come first."),
    body: [h("div", { className: "choices", id: "limits" },
      choice(say("모두 받을래요", "Send me all of them"), say("찾은 논문이 빠짐없이 와요", "No paper is left out"), async () => {
        const none = Object.fromEntries(MAILS.map(([id]) => [id, 0])), byHand = () => { a.most = none; keep(); go("papers-1"); };
        if (!chosen(a.papers)) { if (able()) saveMost(none).catch(() => {}); }                      // 처음 설치한 파일에는 바꿀 것이 없다
        else if (!able()) { byHand(); return; }                    // 앞에서 손으로 정한 것은 손으로 되돌린다
        else {                                                     // 앞에서 저장한 수를 푼다. 되었는지 보고 넘어간다
          let trouble = "";
          tell("wait", say("제한을 풀고 있어요", "Removing the limits")); $("limits").inert = true;
          try { await saveMost(none); } catch (e) { trouble = e.code || "other"; }
          if (a.step !== "papers") return;
          if (["key", "scope"].includes(trouble)) { byHand(); return; }
          if (trouble) { $("limits").inert = false; tell("bad", (TROUBLE[trouble] || TROUBLE.busy)[0], say(" 한 번 더 눌러 주세요.", " Please press it once more.")); return; }
        }
        a.papers = "no"; keep(); go(rest());
      }),
      choice(say("최대 편수를 정할래요", "Set a maximum"), say("추천하는 수가 있어요. 약 1분", "We suggest numbers. About 1 minute"), () => go("papers-0"))), notice()],
  }),

  "papers-0"() {
    if (!limited()) { a.most = { ...PD.SUGGESTED }; keep(); }
    const rows = h("ul", { className: "most" }, MAILS.map(mostRow)), SAVE = say("이대로 저장하기", "Save these numbers");
    const save = async () => {
      if (!able() && (limited() || chosen(a.papers))) { go("papers-1"); return; }
      if (!able()) { a.papers = "no"; keep(); go(rest()); return; }                               // 모두 체크를 뺐다: 처음 그대로라 고칠 것이 없다
      tell("wait", say("저장하고 있어요", "Saving")); rows.inert = true; main(SAVE, save, { off: true });
      let there = false, trouble = "";
      try { there = await saveMost(a.most); } catch (e) { trouble = e.code || "other"; }
      if (a.step !== "papers-0") return;                           // 기다리는 동안 다른 화면으로 갔다
      if (trouble) {
        rows.inert = false; tell("bad", (TROUBLE[trouble] || TROUBLE.busy)[0]);
        if (["key", "scope"].includes(trouble)) main(say("직접 바꾸기", "Change them by hand"), () => go("papers-1")); else main(say("다시 저장하기", "Save again"), save);
        return;
      }
      a.papers = there && limited() ? "set" : "no"; keep();
      $("screen").querySelector(".body").classList.add("ok");
      if (there) tell("good", say("저장했어요. ", "Saved. "), mostText()); else tell("warn", say("이 저장소의 설정 파일에는 이 설정이 없어요. 지금처럼 논문이 모두 와요.", "The settings file of this repository does not have this setting. You keep getting all papers."));
      main(NEXT, () => go(rest())); $("main").focus();
    };
    return { part: 3, title: say("메일마다 최대 몇\u00a0편씩 받을까요?", "At most how many papers in each mail?"), note: say("추천하는 수예요. 원하는 대로 바꾸세요.", "Our suggestions. Change them as you like."),
             body: [rows, notice(), small(say("체크를 빼면 그 메일은 제한 없이 와요.", "Untick a mail to get all of its papers."))], main: [able() ? SAVE : NEXT, save] };
  },

  "papers-1": () => doing({
    part: 3, title: say("설정 파일의 숫자를 바꿔요", "Change the numbers in the settings file"), note: Object.values(a.most).includes(0) && say("0 은 제한 없음이에요.", "0 means no limit."), scene: "most",
    url: page("/edit/main/config.toml"), open: say("GitHub 창 열기", "Open GitHub"), done: say("저장했어요", "I saved it"),
    then: () => { closeSide(); a.papers = limited() ? "set" : "no"; keep(); go(rest()); },
    extra: [more(say("max_papers 가 안 보여요", "I do not see max_papers"), say("이 설정이 생기기 전에 만든 저장소예요. 그대로 두면 논문이 모두 와요. ", "Your repository was made before this setting existed. Leave the file as it is and you get all papers. "),
      link(say("그냥 넘어가기", "Skip this"), () => { a.papers = "no"; keep(); go(rest()); })), asked()],
  }),

/* ---------------------------------------------------------------- 화면: 고르는 일. 아침 알람 (tools/morning-alarm.gs) */

  alarm: () => ({
    part: 4, title: say("아침 7시에 꼭 맞춰 받을까요?", "Do you want the mail at 7 sharp?"),
    note: say("GitHub 혼자서는 몇 시간씩 늦는 날이 많아요. 무료 Google 알람을 달면 아침마다 깨워서 7시에 와요.", "On its own, GitHub is often a few hours late. A free Google alarm wakes it every morning, so the mail comes at 7."),
    body: [h("div", { className: "choices" },
      choice(say("네, 7시에 받을래요", "Yes, at 7"), say("약 5분 걸려요", "Takes about 5 minutes"), async () => { if (a.only) await popOut(); go("alarm-0"); }, say("추천", "Best")),
      choice(say("조금 늦어도 괜찮아요", "A little late is fine"), say("나중에 달아도 돼요", "You can add it later"), () => { a.alarm = "no"; keep(); go(rest()); }))],
  }),

  "alarm-0": () => pasting({
    part: 4, crumbs: crumbs(ALARM, 0), title: say("알람용 열쇠를 만들어요", "Make a key for the alarm"), note: say("내 저장소를 깨우는 일만 할 수 있는 열쇠예요.", "All it can do is wake your repository."), scene: "alarm", ...KEY, extra: [asked()],
    async check(value) {
      if (secret.key && value.replace(/\s/g, "") === secret.key) return { bad: say("앞에서 쓴 하루짜리 열쇠예요. 방금 만든 새 열쇠를 복사해 주세요.", "This is the one-day key from before. Please copy the new one you just made.") };
      const wrong = await tryKey(value, async (key) => {
        const call = PD.github(key), full = await PD.findAlarmRepo(call, a.byHand ? "" : a.repo?.full);       // 손으로 적은 이름은 틀릴 수 있어 열쇠로 찾는다
        alarm.before = await PD.startedRuns(call, full);
        secret.alarm = key; a.repo = { branch: "main", open: false, ...a.repo, full }; keep();
      });
      return wrong || { said: say("좋아요. 이 열쇠로 깨울 수 있어요.", "Great, this key can wake it."), next: () => go("alarm-1") };
    },
  }),

  "alarm-1": () => hearing(doing({
    part: 4, crumbs: crumbs(ALARM, 1), title: say("알람을 Google 에 붙여 넣어요", "Paste the alarm into Google"), scene: "script", url: "https://script.new", open: COPY_OPEN,
    text: () => PD.fillAlarm(TEXT.alarm, { REPO: a.repo.full, TOKEN: secret.alarm, TIMEZONE: PD.english ? (a.zone !== "kept" && myZone()) || NEW_YORK : "" }),
    done: say("실행을 눌렀어요", "I pressed Run"), then: () => go("alarm-2"), extra: [asked()],
  })),

  "alarm-2"() {
    const skip = link(say("나중에 달래요", "I will add it later"), () => { a.alarm = "no"; keep(); go(rest()); });
    const wait = async () => {                                     // 울리면 hearing 이 알아채고 화면을 바꾼다
      tell("wait", say("알람이 울리는지 듣고 있어요", "Listening for the alarm")); main(DID, wait, { off: true, after: true });
      await nap(15000);
      if (a.step !== "alarm-2" || a.alarm === "set") return;
      skip.hidden = false; main(DID, wait, { after: true });
      tell("warn", say("아직 울리지 않았어요. 옆 창에서 ▷ 실행을 한 번 더 눌러 보세요.", "Nothing yet. Press ▷ Run once more in the other window."));
    };
    const DID = say("허락했어요", "I allowed it");
    skip.hidden = true;
    return hearing(doing({
      part: 4, crumbs: crumbs(ALARM, 2), title: say("Google 에 허락해요", "Allow it in Google"), note: say("내가 만든 알람이 맞는지 Google 이 확인하는 거예요.", "Google makes sure that this alarm is yours."), scene: "allow", done: DID, then: wait,
      extra: [skip, more(say("무엇을 허락하나요?", "What am I allowing?"), say("GitHub 에 연결하는 것과, 내가 없을 때도 울리는 것 두 가지예요. 메일이나 파일은 볼 수 없어요.", "Two things: connecting to GitHub, and ringing while you are away. It cannot see your mail or files.")),
        more(say("빨간 글이 나와요", "I see red text"), say("▷ 실행을 한 번 더 눌러 보세요. 그래도 나오면 ", "Press ▷ Run once more. If it stays, "), link(say("열쇠부터 다시 만들어요", "start again with a new key"), () => go("alarm-0")))],
    }));
  },

/* ---------------------------------------------------------------- 화면: 고르는 일. AI 요약 */

  ai: () => ({
    part: 5, title: say("AI 요약도 받을까요?", "Add AI summaries?"), note: say("논문마다 점수와 내 연구와의 관련성을 적어 줘요. 약 10분 걸리고, 나중에 해도 돼요.", "A score and a note on your research for each paper. Takes about 10 minutes, and you can do it later."),
    body: [h("div", { className: "choices" },
      choice("ChatGPT", say("유료 요금제", "Paid plans"), () => learn("chatgpt")), choice("Gemini", "Google AI Pro, Ultra", () => learn("gemini")),
      choice("Claude", say("Pro 이상, Team 포함", "Pro and above, including Team"), () => learn("claude")), choice(say("무료 계정만 있어요", "Only free accounts"), "", () => learn("free")),
      choice(say("AI 는 쓰지 않을래요", "No AI"), "", () => { a.ai = "no"; keep(); go(rest()); }))],
  }),

/* ---------------------------------------------------------------- 화면: 끝 */

  done() {
    const onTime = a.alarm === "set", repo = a.repo?.full, key = (label) => away(label, TOKENS);
    const left = [!onTime && choice(say("7시에 꼭 맞춰 받기", "Get it at 7 sharp"), say("약 5분. 달지 않으면 몇 시간 늦는 날이 많아요", "About 5 minutes. Without it, the mail is often a few hours late"), () => go("alarm-0")),
      !a.only && !chosen(a.ai) && choice(say("AI 요약 받기", "Get AI summaries"), say("약 10분", "About 10 minutes"), () => go("ai")),
      !a.only && !chosen(a.papers) && choice(say("최대 논문 수 정하기", "Set a paper limit"), say("약 1분", "About 1 minute"), () => go("papers-0"))].filter(Boolean);
    return {
      part: 6, title: say("다 됐어요!", "All done!"), note: onTime ? say("새 논문이 있는 날 아침 7시에 메일이 와요. 열어 둔 창은 모두 닫아도 돼요.", "On days with new papers, the mail comes at 7 in the morning. You can close all windows.")
        : say("새 논문이 있는 날 아침에 메일이 와요. 열어 둔 창은 모두 닫아도 돼요.", "On days with new papers, the mail comes in the morning. You can close all windows."),
      body: [left.length > 0 && small(say("더 하고 싶으면", "If you want more")), left.length > 0 && h("div", { className: "choices" }, left),
        a.zone === "kept" && small(say("", "The mail follows New York time. "), away(say("", "Change the time zone"), page(`/edit/main/.github/workflows/${FLOW}`))),
        h("div", { className: "links" }, repo && away(say("관심사 고치기", "Change my interests"), page(`/edit/main/${FILE}`)), chosen(a.papers) && link(say("최대 논문 수 바꾸기", "Change the maximum number of papers"), () => go("papers-0")),
          repo && away(say("사용법 보기", "Read the guide"), page(`/blob/main/${GUIDE}`)),
          repo && away(say("잠시 멈추거나 그만두기", "Pause or stop"), page(`/blob/main/${GUIDE}`) + say("#멈추기와-그만두기", "#pause-or-stop")),
          a.keyed && key(say("쓴 열쇠 지금 지우기 (두면 하루 뒤 사라져요)", "Delete the setup key (it expires in a day)")))].filter(Boolean),
      main: float ? [say("안내 닫기", "Close the guide"), () => float.close()] : [""],
    };
  },
};

/* ---------------------------------------------------------------- 최대 논문 수 고르기 (a.most: 메일마다 1~100, 0 은 제한 없음) */

/** 메일마다: [config.toml 의 칸, 이름, 이름 아래에 적을 것] */
const MAILS = [["daily", say("일일", "Daily"), say("매일 아침 · ", "")], ["weekly", say("주간", "Weekly"), say("월요일 · ", "")], ["monthly", say("월간", "Monthly"), say("매달 1일 · ", "")], ["quarterly", say("분기", "Quarterly"), say("석 달마다 · ", "")]];
const limited = () => Boolean(a.most) && Object.values(a.most).some(Boolean);
const able = () => Boolean(secret.key) && !a.byHand;              // 열쇠로 대신 저장할 수 있는지. 새로 고쳐 열쇠가 사라졌으면 직접 바꾼다
const mostText = () => {
  const set = MAILS.filter(([id]) => a.most[id]), list = set.map(([id, name]) => say(`${name} ${a.most[id]}편`, `${name.toLowerCase()} ${a.most[id]}`)).join(", ");
  return !set.length ? say("다음 메일부터 논문이 모두 와요.", "From the next mail on, all papers come.") : say(`다음 메일부터 ${list}까지 실려요.`, `From the next mail on, at most: ${list}.`);
};

/** 한 줄: 체크, 이름, 숫자(− 와 + 로도, 직접 적어서도). 체크를 빼면 숫자 자리에 '제한 없음'이 놓이고 다른 것은 움직이지 않는다. */
function mostRow([id, name, when]) {
  const good = PD.SUGGESTED[id], fit = (n) => Math.min(100, Math.max(1, n)), set = (n) => { a.most[id] = n; keep(); }, read = () => fit(box.value ? Number(box.value) : good);
  const step = (by) => { set(fit(read() + by)); box.value = a.most[id]; };
  const box = h("input", { type: "text", inputMode: "numeric", maxLength: 3, value: String(a.most[id] || good), autocomplete: "off", ariaLabel: say(`${name} 메일의 최대 논문 수`, `Most papers in the ${name.toLowerCase()} mail`),
    oninput: () => { box.value = box.value.replace(/\D/g, ""); set(read()); }, onblur: () => { box.value = read(); },
    onkeydown: (e) => { if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); step(e.key === "ArrowUp" ? 1 : -1); } else enter(e); } });
  const tick = h("input", { type: "checkbox", checked: Boolean(a.most[id]), onchange: () => { row.classList.toggle("off", !tick.checked); set(tick.checked ? read() : 0); } });
  const row = h("li", { className: a.most[id] ? "" : "off" }, h("label", {}, tick, h("span", {}, h("b", {}, name), h("small", {}, when, say(`추천 ${good}편`, `we suggest ${good}`)))),
    h("div", { className: "count" }, h("button", { type: "button", ariaLabel: say(`${name} 줄이기`, `${name}: fewer`), onclick: () => step(-1) }, "−"), box, h("button", { type: "button", ariaLabel: say(`${name} 늘리기`, `${name}: more`), onclick: () => step(1) }, "+")),
    h("em", {}, say("제한 없음", "No limit")));
  return row;
}

/** 저장소의 설정 파일에 적는다. 이미 그대로면 아무것도 하지 않는다. → 적을 자리가 있었는지 */
const saveMost = (most) => PD.patiently(async () => {
  const call = PD.github(secret.key), repo = a.repo.full, old = await PD.readFile(call, repo, "config.toml"), text = old && PD.setMost(old.text, most);
  if (text && text !== old.text) await PD.writeFile(call, repo, "config.toml", text, old.sha, say("최대 논문 수 정하기 (설치 페이지)", "Set the most papers per mail (setup page)"));
  return Boolean(text);
}, 3, nap, ["offline", "busy", "other"]);                          // other: 그사이 다른 커밋이 끼어들었으면 새로 읽어 다시

/* ---------------------------------------------------------------- 알람이 울리는지 듣기 */

const alarm = { before: [], turn: 0 };                           // before: 열쇠를 확인할 때 이미 있던 실행들
/** 알람 글을 실행하면 GitHub 에 새 실행이 생긴다. 이 화면이 떠 있는 동안 그것을 기다렸다가, 생기면 저절로 다음으로 갈 수 있게 한다. */
function hearing(s) {
  const listen = async () => {
    const turn = ++alarm.turn, call = PD.github(secret.alarm), here = () => turn === alarm.turn && /^alarm-[12]$/.test(a.step);
    while (here()) {
      await nap(3000);
      const runs = await PD.startedRuns(call, a.repo.full).catch(() => []);                      // 잠깐 끊겨도 계속 듣는다
      if (!here() || job.starting || !runs.some((id) => !alarm.before.includes(id) && !job.runs.includes(id))) continue;       // 이 페이지가 시작한 실행은 알람이 아니다
      a.alarm = "set"; keep(); closeSide(); $("screen").querySelector(".body").classList.add("ok");
      tell("good", say("알람이 GitHub 를 깨웠어요! 이제 아침 7시에 와요.", "The alarm woke GitHub! From now on the mail comes at 7 in the morning.")); main(NEXT, () => go(rest())); $("main").focus();
      return;
    }
  };
  return { ...s, ready: () => { s.ready?.(); listen(); } };
}

/* ---------------------------------------------------------------- 차례대로 하는 화면들: AI 마다, 그리고 열쇠 없이 직접 할 때 */

const PICK = say("{Only select repositories} 에서 {PaperDigest} 고르기", "{Only select repositories}, then {PaperDigest}");
const COPY_OPEN = say("복사하고 열기", "Copy and open"), NOTHING = say("'할 일이 없었다'고 나오면 잘 된 거예요.", "If it says there was nothing to do, it works.");
const MADE = say("논문 요약", "Paper summaries");
const LESSONS = {
  claude: () => [
    { title: say("Claude 에 GitHub 를 이어요", "Connect GitHub to Claude"), url: "https://claude.ai/code", open: say("Claude 창 열기", "Open Claude"), items: [say("로그인하기", "Sign in"), say("GitHub 연결이 나오면 {Authorize}", "When it asks about GitHub: {Authorize}")],
      extra: [more(say("Team 요금제예요", "I am on a Team plan"), say("조직 관리자가 GitHub 커넥터와 Scheduled tasks 를 켜 두어야 해요.", "Your organization owner has to turn on the GitHub connector and Scheduled tasks."))] },
    { title: say("Claude 가 저장소를 보게 해요", "Let Claude see the repository"), url: "https://github.com/apps/claude/installations/new", open: say("설치 창 열기", "Open the install page"), items: [say("내 계정 고르기", "Pick your account"), PICK, say("{!Install} 누르기", "Press {!Install}")] },
    { title: say("아침마다 할 일을 맡겨요", "Give it the morning task"), url: "https://claude.ai/code/routines", open: COPY_OPEN, text: () => TEXT.claude, items: [say("{New task}, 그리고 {Set up manually}", "{New task}, then {Set up manually}"), say(`이름에 ${MADE}`, `Name it ${MADE}`), say("지시문 칸에 {Ctrl+V}", "{Ctrl+V} in the instructions box")] },
    { title: say("시간과 저장소를 골라요", "Pick the time and the repository"), note: say("같은 창에서 이어서 해요.", "Stay in the same window."), items: [say("{Daily}, 오전 {5:17}", "{Daily} at {5:17} AM"), say("{Repository} 는 {PaperDigest}", "{Repository}: {PaperDigest}"), say("{Advanced settings} 에서 {Connectors} 모두 빼기", "{Advanced settings}: remove all {Connectors}"), say("{Create} 누르기", "Press {Create}")] },
    { title: say("한 번 돌려 봐요", "Try it once"), note: NOTHING, items: [say("만든 작업에서 {Run now}", "{Run now} on the new task"), say("{History} 에서 끝나는지 보기", "See it finish in {History}")] },
  ],
  gemini: () => [
    { title: say("Antigravity 에 로그인해요", "Sign in to Antigravity"), note: say("Gemini 가 저장소에서 일하게 해 주는 Google 서비스예요.", "The Google service that lets Gemini work in your repository."), url: "https://antigravity.google.com", open: say("Antigravity 창 열기", "Open Antigravity"), items: [say("Gemini 를 구독하는 개인 계정으로 로그인", "Sign in with the personal account that has Gemini")] },
    { title: say("내 저장소를 이어요", "Connect your repository"), note: say("같은 창에서 이어서 해요.", "Stay in the same window."), items: [say("{Projects} 옆 새 프로젝트 버튼", "The new project button next to {Projects}"), say("{Add Resource}, {GitHub}, {Connect GitHub}", "{Add Resource}, {GitHub}, {Connect GitHub}"), say("{PaperDigest} 하나만 고르고 {Next}", "Pick only {PaperDigest}, then {Next}"), say(`이름에 ${MADE}, 그리고 {Create}`, `Name it ${MADE}, then {Create}`)] },
    { title: say("올릴 수 있는지 먼저 봐요", "Check that it can upload"), text: () => TEXT.gemini_try, items: [say("새 대화에 {Ctrl+V}, 보내기", "{Ctrl+V} in a new chat, then send"), say("됐다고 하면 다음으로", "When it says it worked, go on")] },
    { title: say("아침마다 할 일을 맡겨요", "Give it the morning task"), text: () => TEXT.gemini, items: [say("{Automations} 에서 {Create with Prompt}", "{Create with Prompt} under {Automations}"), say("{Ctrl+V} 로 붙여 넣어 만들기", "Paste with {Ctrl+V} and create it")] },
    { title: say("켜고 한 번 돌려 봐요", "Turn it on and try it once"), note: NOTHING, items: [say("{Paused} 에 있는 작업 켜기", "Turn on the task under {Paused}"), say("{Run Now} 누르기", "Press {Run Now}")] },
  ],
  chatgpt: () => [
    { title: say("ChatGPT 에 GitHub 를 이어요", "Connect GitHub to ChatGPT"), url: "https://chatgpt.com", open: say("ChatGPT 창 열기", "Open ChatGPT"), items: [say("{Settings}, {Plugins} (또는 {Apps}), {GitHub}", "{Settings}, {Plugins} (or {Apps}), {GitHub}"), PICK] },
    { title: say("요청문을 보내요", "Send the request"), url: "https://chatgpt.com", open: COPY_OPEN, text: () => TEXT.chatgpt.replace(/github\.com\/[^/\s]+\/PaperDigest/, `github.com/${a.repo?.full || "PaperDigest"}`), note: say("GitHub 를 이은 지 5분쯤 지나서 하세요.", "Wait about 5 minutes after connecting GitHub."),
      items: [say("새 채팅에 {Ctrl+V}, 보내기", "{Ctrl+V} in a new chat, then send"), say("파일을 저장해도 되는지 물으면 허락하기", "If it asks to save a file, allow it")] },
    { title: say("매일 하게 해요", "Make it daily"), text: () => say("이걸 매일 오전 6시 30분에 해 줘", "Do this every day at 6:30 AM"), items: [say("같은 채팅에 {Ctrl+V}, 보내기", "{Ctrl+V} in the same chat, then send"), say("왼쪽 {Scheduled} 에 생겼는지 보기", "See it under {Scheduled} on the left")] },
  ],
  free: () => [
    { title: say("메일에 붙은 파일을 받아요", "Download the file from the mail"), note: say("요약 없이 온 메일마다 붙어 있어요.", "Every mail without summaries has one."), here: say("받은 메일에서", "In the mail you got"), items: [say("{papers-for-ai-….txt} 내려받기", "Download {papers-for-ai-….txt}")] },
    { title: say("AI 채팅에 올려요", "Upload it to an AI chat"), text: () => say("첨부 파일에 적힌 대로 해 줘", "Do what the attached file says"), here: say("쓰는 AI 의 채팅에서", "In the chat of your AI"), items: [say("새 채팅에 파일 올리기", "Upload the file to a new chat"), say("{Ctrl+V}, 보내기", "{Ctrl+V}, then send")], extra: [small(say("앞으로 메일이 올 때마다 이렇게 하면 돼요.", "Do the same whenever a mail comes."))] },
  ],
  hand: () => {
    const opening = say("이름 복사하고 열기", "Copy the name and open"), zone = myZone();
    const secretPage = ([name, value, what], i) => ({ part: 1, title: say(`비밀값 넣기 ${i + 1}/3`, `Add a secret ${i + 1}/3`), note: what, url: page("/settings/secrets/actions/new"), scene: "secret", fill: { name }, open: opening, text: () => name,
      paste: [value, say("값 복사", "Copy the value")] });
    return [
      { part: 1, title: say("관심사를 저장해요", "Save your interests"), url: page(`/edit/main/${FILE}`), scene: "save", open: COPY_OPEN, text: sheet },
      PD.english && zone && { part: 1, title: say("", "Set your time zone"), note: zone, url: page(`/edit/main/.github/workflows/${FLOW}`), scene: "zone", open: COPY_OPEN, text: () => zone },
      ...[["DIGEST_TO", () => a.to, say("받을 주소", "Where the mail goes")], ["SMTP_USER", () => a.from, say("보내는 Gmail", "The sending Gmail")], ["SMTP_PASSWORD", () => secret.app, say("16자리 앱 비밀번호", "The 16-letter app password")]].map(secretPage),
      { part: 3, title: say("첫 메일을 보내요", "Send the first mail"), url: page(`/actions/workflows/${FLOW}`), scene: "run", open: say("GitHub 창 열기", "Open GitHub") },
    ].filter(Boolean);
  },
};
const learn = (name) => { a.ai = name; keep(); go(`${name}-0`); };

/** "claude-2" 같은 이름의 화면: LESSONS 의 셋째 장. */
function lesson(id) {
  const [name, n] = id.split("-"), pages = LESSONS[name](), last = +n === pages.length - 1;
  return doing({ part: 5, then: () => { if (last) closeSide(); go(!last ? `${name}-${+n + 1}` : name === "hand" ? "mail" : rest()); }, ...pages[+n] });
}
for (const [name, pages] of Object.entries(LESSONS)) for (let n = 0; n < 8; n++) screens[`${name}-${n}`] = () => (pages()[n] ? lesson(`${name}-${n}`) : screens.done());

/* ---------------------------------------------------------------- 열쇠로 대신 하는 일: 관심사 저장 → 비밀값 → 첫 메일 */

const job = { state: "idle", at: 0, since: 0, url: "", zero: false, trouble: "", question: null, runs: [], starting: false };
const myZone = () => { const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; return /^[A-Z][\w+-]*(\/[\w+-]+)*$/.test(zone) && !/Unknown/.test(zone) ? zone : ""; };
const question = (title, yes, no) => new Promise((answer) => { job.question = { title, yes, no, answer: (v) => { job.question = null; answer(v); paintJob(); } }; paintJob(); });

async function work() {
  const call = PD.github(secret.key), repo = a.repo, calmly = (what) => PD.patiently(what, 4, nap), today = new Date().toDateString();
  const move = (at) => { job.at = at; job.since = Date.now(); paintJob(); };
  const run = async (action) => {
    for (let n = 1; ; n++) {
      job.starting = true;
      const id = await calmly(() => PD.startRun(call, repo, action, nap)).finally(() => { job.starting = false; });
      job.runs.push(id); job.url = `https://github.com/${repo.full}/actions/runs/${id}`;
      const result = await PD.watchRun(call, repo.full, id, nap);
      if (n > 2 || !result.problems.includes("cancelled")) return result;      // 기다리다 알람의 실행에 밀려났으면 다시
    }
  };
  Object.assign(job, { state: "busy", zero: false, trouble: "", question: null }); move(0);
  try {
    const text = sheet(), old = await PD.patiently(() => PD.readFile(call, repo.full, FILE), 4, nap, ["offline", "busy", "scope"]);
    const taken = old && old.text !== text && old.text !== a.saved && !PD.readInterests(old.text).blank;
    if (old?.text !== text && (!taken || await question(say("저장소에 적어 둔 관심사가 있어요.", "The repository already has interests."), say("방금 고른 것으로 바꾸기", "Replace them with the new ones"), say("있던 것 그대로 두기", "Keep what is there")))) {
      await calmly(() => PD.writeFile(call, repo.full, FILE, text, old?.sha, say("관심사 저장 (설치 페이지)", "Save my interests (setup page)")));
      a.saved = text; keep();
    }
    if (PD.english) await setZone(call, repo.full);
    move(1);
    const values = { SMTP_USER: a.from, SMTP_PASSWORD: secret.app, DIGEST_TO: a.to }, there = (await calmly(() => PD.secretNames(call, repo.full))).filter((n) => n in values);
    if (!there.length || a.filled || await question(say("저장소에 넣어 둔 메일 비밀값이 있어요.", "The repository already has mail secrets."), say("방금 적은 것으로 바꾸기", "Replace them with the new ones"), say("있던 것 그대로 두기", "Keep what is there"))) {
      await calmly(() => PD.putSecrets(call, repo.full, values));
      a.filled = true; keep();
    } else {                                                     // 있던 것은 두고, 빠진 것만 채운다
      for (const name of there) delete values[name];
      if (Object.keys(values).length) await calmly(() => PD.putSecrets(call, repo.full, values));
    }
    move(2);
    let result = await run(a.sentOn === today ? TEST : NOW);
    if (!result.problems.length) {
      a.sentOn = today; keep();
      if (result.sent === 0) { job.zero = !result.found; paintJob(); result = await run(TEST); }        // 새 논문이 없거나 오늘 이미 보냈으면 시험 메일로
    }
    Object.assign(job, result.problems.length ? { state: "trouble", trouble: result.problems[0] } : { state: "sent" });
  } catch (e) {
    Object.assign(job, { state: "trouble", trouble: e.code || "other" });
  }
  if (job.state === "sent" && a.step === "install") go("mail", { replace: true }); else if (a.step === "install") show(); else paintJob();
}

/** 영어판: 자동 실행 파일의 시간대를 이 컴퓨터의 것으로. 고칠 수 없으면 끝 화면에서 알려 준다. */
async function setZone(call, repo) {
  const path = `.github/workflows/${FLOW}`, zone = myZone();
  try {
    const old = await PD.patiently(() => PD.readFile(call, repo, path), 3, nap), text = old?.text.replace(/timezone: 'America\/New_York'/g, `timezone: '${zone}'`);
    if (zone && old && text !== old.text) await PD.patiently(() => PD.writeFile(call, repo, path, text, old.sha, say("시간대 맞추기 (설치 페이지)", "Set the time zone (setup page)")), 3, nap);
  } catch { a.zone = "kept"; keep(); }
}

const TROUBLE = {
  login: [say("Gmail 이 앱 비밀번호를 받지 않아요.", "Gmail did not accept the app password."), say("앱 비밀번호 다시 만들기", "Make the app password again"), () => { secret.app = ""; go("app"); }],
  search: [say("논문 검색 서버가 잠시 쉬고 있어요. 설정은 다 됐고, 서버가 돌아오면 아침 메일로 와요.", "The paper search server is taking a break. Everything is set, and the mail comes in the morning once it is back."), NEXT, () => go(rest())],
  mail: [say("메일 서버에 연결하지 못했어요.", "Could not reach the mail server."), say("다시 보내기", "Send it again"), () => { work(); show(); }],
  key: [say("열쇠가 만료되었어요.", "The key has expired."), say("새 열쇠 만들기", "Make a new key"), () => { secret.key = ""; job.state = "idle"; go("key"); }],
  scope: [say("열쇠로 할 수 없는 일이 있어요.", "The key is not allowed to do this."), say("새 열쇠 만들기", "Make a new key"), () => { secret.key = ""; job.state = "idle"; go("key"); }],
  offline: [say("인터넷이 끊겼어요.", "The connection was lost."), say("다시 하기", "Try again"), () => { work(); show(); }],
  busy: [say("GitHub 가 바빠요.", "GitHub is busy."), say("다시 하기", "Try again"), () => { work(); show(); }],
  slow: [say("평소보다 오래 걸리고 있어요. 메일함을 보며 기다려 주세요.", "This takes longer than usual. Please keep an eye on your inbox."), NEXT, () => go("mail")],
  run: [say("GitHub 에서 실행이 멈췄어요. ", "The run stopped on GitHub. "), say("다시 하기", "Try again"), () => { work(); show(); }],
};

const later = () => ["search", "slow"].includes(job.trouble);     // 고칠 것 없이 기다리면 되는 일

/** 설치 화면의 목록. 다른 화면으로 가 있으면 아래 줄에 짧게. */
function paintJob() {
  const names = [say("관심사 저장", "Save the interests"), say("메일 주소와 비밀번호 잠가 넣기", "Lock in the addresses and password"), say("논문 찾아 첫 메일 보내기", "Find papers and send the first mail")];
  const list = $("jobs"), ask = $("asking"), waiting = job.state === "busy" && job.at === 2, [what, fix, act] = TROUBLE[job.trouble] || TROUBLE.run;
  paintMap();
  if (list) {
    list.replaceChildren(...names.map((name, i) => h("li", { className: job.state === "trouble" && i === job.at ? (later() ? "late" : "bad") : i < job.at || job.state === "sent" ? "done" : i === job.at ? "now" : "" }, name, i === 2 && waiting && h("small", { id: "clock" }, clock()))));
    ask.replaceChildren(...(job.question ? [h("p", { className: "tell warn" }, h("span", {}, job.question.title)), choice(job.question.no, "", () => job.question.answer(false)), choice(job.question.yes, "", () => job.question.answer(true))] : []));
    if (job.state === "trouble") { tell(later() ? "warn" : "bad", what, job.trouble === "run" && job.url && away(say("무슨 일인지 보기", "See what happened"), job.url)); main(fix, act); }
    else if (waiting) { tell("", job.zero ? say("지난 7일에 맞는 논문이 없어, 시험 메일을 보내고 있어요.", "No papers matched in the last 7 days, so a test mail is on its way.") : say("몇 분 걸려요. 기다리지 말고 다음으로 가도 돼요.", "This takes a few minutes. No need to wait, you can go on.")); main(NEXT, () => go(rest())); }
    else main("");
  }
  const strip = $("strip"), elsewhere = !list && !["mail", "start"].includes(a.step) && ["busy", "sent", "trouble"].includes(job.state) && job.at === 2 && !(job.state === "sent" && a.came);
  strip.hidden = !elsewhere;
  if (!elsewhere) return;
  strip.className = job.state;
  strip.replaceChildren(job.state === "busy" ? h("span", {}, say("첫 메일 보내는 중 ", "Sending the first mail "), h("small", { id: "clock" }, clock())) : job.state === "sent" ? h("span", {}, say("첫 메일을 보냈어요. 메일함을 보세요.", "The first mail was sent. Check your inbox.")) : h("span", {}, say("첫 메일을 보내지 못했어요.", "The first mail was not sent.")),
    ...(job.state === "trouble" ? [link(say("고치기", "Fix it"), () => go("install"))] : []));
}
const clock = () => { const s = Math.floor((Date.now() - job.since) / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
(async () => { for (;;) { await nap(1000); if ($("clock")) $("clock").textContent = clock(); } })();

/* ---------------------------------------------------------------- 시작 */

window.addEventListener("beforeunload", (e) => { if (job.state === "busy" || (float && a.step !== "done")) e.preventDefault(); });      // 이 탭을 닫으면 띄운 안내도 닫힌다
document.addEventListener("paste", onPaste);
$("back").addEventListener("click", () => history.back());
$("float").addEventListener("click", popOut);
$("home").addEventListener("click", () => float?.close());
$("guide").querySelector("header").append(PD.map.mini());
$("stage").prepend(PD.map.big());
if (location.hash === "#alarm" && a.step === "start") Object.assign(a, { step: "alarm", only: true, came: true, far: 4 });        // 이미 설치한 사람이 알람만 달러 온 주소
go(framed ? "start" : a.step, { replace: true });
})();
