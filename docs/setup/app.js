/* 설치 페이지의 화면들. 한 화면에 할 일 하나.
   첫 화면(#intro, about.js)은 이 탭을 다 쓴다. 시작하면 사라지고, 안내(#guide)와 전체 구조 그림이 나온다.
   안내(#guide)는 작은 창으로 따로 띄워 두고(Document Picture-in-Picture, 다른 창을 눌러도 늘 위에 보인다), 진짜 GitHub·Google·AI 창은 그 옆 빈자리에 연다.
   창을 띄울 수 없는 브라우저(Safari)에서는 안내가 이 탭의 왼쪽에 있고, 진짜 창이 그 오른쪽에 놓인다.
   뒤에 남는 탭에는 전체 구조 그림(map.js)이 늘 그대로 있고, 지금 설정하는 곳의 표시만 옮겨 간다.
   꼭 지킬 것
   - 열쇠(GitHub)와 앱 비밀번호(Google)는 secret 에만 둔다. 저장소, 주소, 기록, 오류 글에 남기지 않고 이 창을 닫으면 사라진다.
     (알람용 열쇠만은 사용자가 자기 Google 에 붙여 넣는 알람 글에 들어간다. 그래서 그 저장소를 깨우는 일밖에 못 하는 것으로 따로 만든다)
   - 저장소에 이미 적혀 있는 관심사와 비밀값은 물어보지 않고 덮어쓰지 않는다.
   - 첫 설정을 마친 사람은 '설정 바꾸기'(settings)로 온다. 메일 맨 아래의 링크(render.py 의 settings_url)가 #settings/저장소이름 으로 연다. 열쇠는 하루면 끝나므로 올 때마다 새로 만든다.
   - 열쇠를 넣지 않아도 끝까지 갈 수 있어야 한다 (직접 하는 길). 어느 AI 를 써도, 쓰지 않아도, 알람을 달지 않아도 끝나야 한다.
   - 열쇠나 비밀번호를 부탁하는 화면에는 그것이 무엇을 할 수 있고 없는지(trust)를 함께 보여 준다.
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

const BLANK = { step: "start", research: "", keywords: [], authors: [], many: false, themes: [], file: "", counts: null, chat: "", to: "", login: "", repo: null, byHand: false, from: "", time: "07:00", was: "07:00", papers: "", most: null, alarm: "", ai: "", far: 0,
  // many: 연구 주제가 여럿이다. 그러면 themes 에 주제마다 { name, research, keywords, authors }. was: 시각을 바꾸기 전에 받던 시각
  have: null,                                                    // 저장소에 지금 정해져 있는 것 { time, most, file, counts }. 열쇠를 넣으면 읽는다
  adding: null,                                                  // 설정 바꾸기에서 더하고 있는 새 주제 { now: 지금 관심사에 붙일 이름, name, research, keywords, authors }
  only: "", hub: false };                                        // only: 바꾸러만 온 사람(settings)이나 알람만 달러 온 사람(alarm). hub: '무엇을 바꿀까요?'에서 온 길이라 끝나면 거기로 돌아간다
let a = structuredClone(BLANK);
const secret = { key: "", app: "", alarm: "" };
const keep = () => { try { sessionStorage.setItem("paperdigest-setup", JSON.stringify(a)); } catch { /* 저장이 막힌 브라우저 */ } };
try { a = { ...a, ...JSON.parse(sessionStorage.getItem("paperdigest-setup") || "{}") }; } catch { /* 처음부터 */ }
/** 받는 시각의 early 분 전을 읽는 말로: "오전 7시" */
const at = (early = 0) => PD.clock(a.time, early).words;
/** AI 의 예약 작업이 메일보다 몇 분 먼저 시작하는지. (알람은 15분, lib.js 의 PD.ring) */
const AHEAD = { claude: 103, gemini: 50, chatgpt: 30 };
const known = () => Boolean(a.have || a.timed);                   // 받는 시각을 저장소에서 읽었거나 물어본 뒤인지

/* ---------------------------------------------------------------- 화면 그리기 도구 */

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) el.addEventListener(name.slice(2), value);
    else if (name in el) el[name] = value;
    else el.setAttribute(name, value);
  }
  el.append(...kids.flat(2).filter((x) => x || x === 0).map((x) => typeof x === "string" ? PD.tie(x) : x));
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

/** 안내 창 안에 뜨는 창. 바깥이나 닫기를 누르면 사라진다. */
function pop(className, inside, label) {
  const doc = $("guide").ownerDocument, close = h("button", { type: "button", className: "pill", onclick: () => box.close() }, label), box = h("dialog", { className, onclick: (e) => { if (e.target === box) box.close(); }, onclose: () => box.remove() }, inside, h("footer", {}, close));
  doc.body.append(box); box.showModal(); close.focus();
}
/** 설명(about.js 의 SHEETS). explain 은 그것을 펴는 링크, trust 는 연구 내용, 열쇠, 비밀번호를 부탁하는 화면에 놓는 세 마디. */
const openSheet = (name) => pop("sheet", drawn(PD.sheet(name)), say("알겠어요", "Got it"));
const explain = (label, name) => { const b = link(label, () => openSheet(name)); b.classList.add("go"); return b; };
const trust = (name) => { const b = drawn(PD.trust(name)); b.onclick = () => openSheet(name); return b; };

/** 할 일 안에 놓는 작은 복사 버튼. */
function copier(text, label) {
  const b = h("button", { type: "button", className: "copier", onclick: () => { copy(text()); b.replaceChildren(drawn(TICK), label); } }, drawn(PD.copyIcon), label);
  return b;
}
/** 옆 창에서 차례로 할 일. here 는 옆 창이 아닌 곳에서 하는 일일 때 그곳의 이름. live() 하면 '지금 할 일'로 눈에 띈다. again 은 오른쪽 위에 놓을 '다시 열기'. */
function todo(items, { here, paste, again, before = say("창이 열리면 할 일", "When the window opens") } = {}) {
  const where = h("p", { className: "where" }, here || before);
  const box = h("div", { className: "todo" }, h("header", {}, where, again), h("ol", {}, items.map((text) => h("li", {}, h("div", {}, ...rich(text, paste))))));
  box.live = () => { box.classList.add("live"); if (!here) where.textContent = say("지금 옆 창에서 할 일", "Now, in the other window"); };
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
/** 띄운 창으로 옮길 규칙. 확장 프로그램이 넣은 읽지 못하는 것은 건너뛴다. */
function rulesOf(sheet) {
  try { return [...sheet.cssRules].map((rule) => rule.cssText).join("\n"); } catch { return ""; }
}
async function popOut() {
  if (float || !canFloat()) return;
  let win;
  try { win = await window.documentPictureInPicture.requestWindow({ width: 400, height: Math.round(screen.availHeight * .8) - 40, preferInitialWindowPlacement: true }); } catch { return; }      // 띄우지 못하면 이 탭에서 그대로
  const doc = win.document, guide = $("guide");
  doc.documentElement.lang = root.lang; doc.documentElement.className = "float"; doc.title = document.title;
  const look = new win.CSSStyleSheet();                          // 모습은 규칙째 옮긴다. 다시 내려받지 않아 곧바로 제 모습으로 보인다
  look.replaceSync([...document.styleSheets].map(rulesOf).join("\n"));
  doc.adoptedStyleSheets = [look];
  doc.body.append(guide); float = win; root.classList.add("apart");
  doc.addEventListener("paste", onPaste);
  win.addEventListener("pagehide", () => {                       // 닫으면 이 탭으로 돌아와 이어진다
    float = null; document.body.prepend(guide); root.classList.remove("apart"); paintFloat();
    if (/^(done|changed)$/.test(a.step)) main("");
  }, { once: true });
  paintFloat();
}
const paintFloat = () => { $("float").hidden = Boolean(float) || !canFloat(); };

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
  if (name === "alarm") return ask(`${TOKENS}/new`, { name: `PaperDigest alarm ${stamp}`, description: say("날마다 논문 메일을 깨우는 알람의 열쇠", "Lets the daily alarm wake PaperDigest"), expires_in: "none", actions: "write" });
  if (name === "key") return ask(`${TOKENS}/new`,
    { name: `PaperDigest setup ${stamp}`, description: say("PaperDigest 설치 페이지가 하루 동안 쓰는 열쇠", "Used for one day by the PaperDigest setup page"),
      expires_in: "1", contents: "write", secrets: "write", actions: "write", ...(PD.english && { workflows: "write" }) });
  return name === "app" ? "https://myaccount.google.com/apppasswords" : name;
}

/* ---------------------------------------------------------------- 뒤에 남는 탭: 전체 구조 그림 */

const amount = ({ themes: t, keywords: k, authors: n }) => (t > 1 ? say(`주제 ${t}개, `, `${t} topics, `) : "") + say(`키워드 ${k}줄, 연구자 ${n}명`, `${k} line${k === 1 ? "" : "s"} of keywords, ${n} researcher${n === 1 ? "" : "s"}`);
const topicNames = () => a.themes.map((theme) => theme.name);
const words = () => { const counts = a.hub ? a.have?.counts : a.counts; return counts ? amount(counts) : a.many ? topicNames().join(", ") : [...a.keywords, ...a.authors].join(", "); };
const daily = (early = 0) => say(`매일 ${at(early)}`, `Every day at ${at(early)}`);
let part;                                                        // 지금 설정하는 곳 (map.js 의 번호). 시작 화면에서는 없다
const chosen = (x) => Boolean(x) && x !== "no";                   // 고르는 일(a.papers, a.alarm, a.ai): "" 아직 묻지 않음, "no" 하지 않음, 나머지는 한 것
/** 그림의 표시만 옮긴다. 메일함은 첫 메일이 나가야, 알람과 AI 는 달아야 끝난 곳이다. */
const paintMap = () => PD.map.show(part, (n) => n < a.far && (n !== 3 || job.state === "sent" || Boolean(a.came)) && (n !== 4 || chosen(a.alarm)) && (n !== 5 || chosen(a.ai)),
                                   [words(), a.repo?.full, a.from, [known() && daily(), a.to].filter(Boolean).join("\n"), say(`매일 ${at(15)} 무렵`, `Every day around ${at(15)}`), AIS[a.ai]?.[0]]);
/** 고르는 일 가운데 아직 묻지 않은 것. 다 물었으면 끝. 설정을 바꾸던 사람은 '무엇을 바꿀까요?'로 돌아간다. */
const rest = () => a.hub ? "settings" : (!a.only && ["papers", "alarm", "ai"].find((what) => !a[what])) || "done";

/** 받게 될 메일의 예시. 첫 화면에서 눌러야 보인다. */
const showMail = () => pop("sheet mail", h("div", { className: "page" }, h("header", {}, h("img", { src: "setup/plane.svg", alt: "" }), h("b", {}, say("논문 알리미", "PaperDigest")), h("em", {}, say("예시", "Example"))),
  h("h2", {}, say("일일 새 논문 1편", "Daily new papers: 1")),
  h("article", {}, h("span", { className: "tag" }, "AI 9/10"), h("h3", {}, h("mark", {}, "PINK1"), " activity sets the pace of ", h("mark", {}, "mitophagy"), " in human neurons"), h("p", {}, "Example J Cell Biol"),
    h("p", { className: "point" }, say("PINK1 활성이 손상된 미토콘드리아를 없애는 속도를 정한다.", "PINK1 activity sets how fast damaged mitochondria are cleared.")),
    h("div", { className: "mine" }, h("b", {}, say("내 연구와의 관련성", "How it relates to your research")), say("내 연구 주장(PINK1 활성이 먼저 필요함)을 뒷받침한다.", "Supports your claim that PINK1 activity is needed first."))),
  h("p", { className: "end" }, say("지어낸 논문이에요. 진짜 메일에는 내 낱말로 찾은 새 논문이 와요.", "This paper is made up. Your mail brings real new papers with your words."))), say("닫기", "Close"));

/* ---------------------------------------------------------------- 화면 옮기기 */

const depth = () => history.state?.depth || 0;
function go(step, { replace = false } = {}) {
  history[replace ? "replaceState" : "pushState"]({ step, depth: depth() + (replace ? 0 : 1) }, "");
  a.step = step; keep(); show();
}
window.addEventListener("popstate", (e) => { a.step = e.state?.step || "start"; keep(); show(); });

/** 첫 화면. 한 번만 그리고, 시작하면 숨긴다. */
function land() {
  const intro = $("intro"), floats = canFloat(), here = location.protocol === "https:";
  if (float) float.close();                                      // 처음으로 돌아왔다. 안내는 이 탭으로 돌아와 숨는다
  if (intro.firstChild) return;
  intro.innerHTML = PD.intro({ floats, made: PD.made(TEXT), aside: innerWidth < 920 && !framed ? say("컴퓨터에서 열면 훨씬 쉬워요.", "This is much easier on a computer.") : "",
    blocked: !framed ? "" : say("이 미리보기 안에서는 GitHub 창을 열 수 없어요. ", "GitHub cannot be opened from inside this preview. ") + (here ? `<a class="link" href="${location.href}" target="_blank" rel="noopener">${say("새 창에서 열기", "Open it in its own window")}</a>` : say("이 파일을 내려받아 Chrome 이나 Edge 로 여세요.", "Download this file and open it in Chrome or Edge.")) });
  window.addEventListener("scroll", () => intro.classList.toggle("moved", scrollY > 10), { passive: true });      // 내려가면 위의 줄이 글과 겹치지 않게
  const acts = { mail: showMail, privacy: () => $("privacy").scrollIntoView({ behavior: "smooth" }), begin: async () => { await popOut(); go("research"); }, settings: async () => { await popOut(); visit("settings"); go("settings"); } };
  for (const b of intro.querySelectorAll("[data-act]")) b.onclick = acts[b.dataset.act];
}
/** 이미 설정을 마친 사람: 설정을 바꾸러(settings) 왔거나 알람만 달러(alarm) 왔다. repo 는 링크에 적힌 저장소 이름이고, 열쇠를 넣으면 그 열쇠가 여는 곳으로 바뀐다. */
function visit(only, repo = "") {
  a = { ...structuredClone(BLANK), step: only, only, hub: only === "settings", came: true, far: only === "alarm" ? 4 : 6, repo: repo ? { full: repo, branch: "main", open: false } : null };
}

function show() {
  if (!screens[a.step]) a.step = "start";                         // 이름이 바뀐 화면
  const first = a.step === "start";
  root.classList.toggle("landing", first); $("intro").hidden = !first;
  if (first) { land(); return; }
  if (a.step === "install" && job.state === "idle" && (!secret.key || !secret.app)) a.step = secret.key ? "app" : "key";        // 새로 고쳐 열쇠가 사라졌으면
  if (/^alarm-[12]$/.test(a.step) && !secret.alarm) a.step = "alarm-0";
  if (a.hub && !able() && !a.byHand && /^(interests|topic(-\w+)?|theme|lines|wish|ask|chat-\d|time|papers-0|address)$/.test(a.step)) a.step = "settings";
  const s = screens[a.step](), begun = $("screen").dataset.shown;
  $("screen").dataset.shown = "yes";
  $("back").hidden = !depth() || (float && a.step === "research") || (a.step === "settings" && Boolean(a.only));      // 띄운 안내에서 첫 화면으로 돌아가면 안내가 닫혀 버린다
  receive = s.receive || null;
  const title = h("h1", { tabIndex: -1 }, s.title);
  $("screen").replaceChildren(...[s.crumbs, title, s.note && h("p", { className: "note" }, s.note), h("div", { className: "body" }, ...(s.body || []), !s.body?.some?.((el) => el?.id === "tell") && notice())].filter(Boolean));
  $("screen").scrollTop = 0;
  main(...(s.main || [""]));
  part = s.part; a.far = Math.max(a.far, part); keep();
  paintJob(); paintFloat();
  const input = $("screen").querySelector("[data-first]");
  if (begun || input) (input || title).focus({ preventScroll: true });
  s.ready?.();
}

const NEXT = say("다음", "Next"), SAVE = say("저장하기", "Save");
const enter = (e) => { if (e.key === "Enter" && !e.isComposing && !(e.target.tagName === "TEXTAREA" && !e.ctrlKey && !e.metaKey)) { e.preventDefault(); if (!$("main").disabled) $("main").click(); } };

/** 옆 창에서 하는 일: 창 열기(또는 보낼 글 복사) → 옆 창에서 차례로 → 했어요.
    text 는 창을 열면서 복사해 둘 글, url 이 없으면 이미 열어 둔 창에서 이어서 하는 일. safe 는 할 일 아래에 놓을 안심하는 말(trust)의 이름. */
function doing({ items, scene, url, open, text, paste, safe, done = say("했어요", "Done"), then, extra = [], fill = a, here, ...s }) {
  const again = link(!text ? say("창 다시 열기", "Open the window again") : url ? say("다시 복사하고 열기", "Copy and open again") : say("다시 복사하기", "Copy it again"), () => launch());
  const list = todo(items || PD.scenes(fill)[scene].todo, { here, paste, again, ...(!url && { before: say("복사한 뒤 할 일", "After copying") }) });
  const launch = () => {
    tell("");
    if (text) copy(text());
    if (url) openSide(url); else tell("good", say("복사했어요. 이제 붙여 넣으세요.", "Copied. Now paste it."));
    list.live(); again.hidden = false; main(done, then, { after: true });
  };
  again.hidden = true;
  return { ...s, body: [list, notice(), safe && trust(safe), scene && PD.pictures(scene, fill), ...extra], ready: () => { if (!url && !text) list.live(); },
           main: url || text ? [open || say("보낼 글 복사하기", "Copy the text"), launch, { out: Boolean(url) }] : [done, then, { after: true }] };
}

/** 옆 창에서 복사해 오는 일 (열쇠, 앱 비밀번호, AI 의 답): 창 열기 → 옆 창에서 차례로 → 복사했어요 → 맞는지 보고 다음.
    붙여 넣는 칸은 클립보드를 읽지 못할 때만 보인다. 처음부터 보이면 그것부터 눌러야 하는 줄 안다.
    check(글) 은 { bad 까닭, renew 새로 만들어야 하는지 } 또는 { kind, said 할 말, label, next } 를 준다. */
function pasting({ items, scene, open, label, check, checking, safe, long = false, extra = [], ...s }) {
  let busy = false, turn = 0, wrong = "";
  const step = a.step, again = link(say("창 다시 열기", "Open the window again"), () => launch()), list = todo(items || PD.scenes()[scene].todo, { again });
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
  return { ...s, body: [list, box, notice(), safe && trust(safe), scene && PD.pictures(scene, a), ...extra], main: open ? [open, launch, { out: true }] : [""], ready: () => { if (!open) ready(); }, receive: look };
}

/** '저장하기'를 눌렀을 때: 그동안 box 를 잠그고 what() 을 한다. 되면 said(결과) 를 알리고 next 로. 안 되면 까닭을 알리고 다시 누르게, 열쇠로 할 수 없는 일이면 byHand 로. */
async function saving(box, label, what, said, next, byHand) {
  const step = a.step, again = () => saving(box, label, what, said, next, byHand);
  tell("wait", say("저장하고 있어요", "Saving")); box.inert = true; main(label, again, { off: true });
  let result, trouble = "";
  try { result = await what(); } catch (e) { trouble = e.code || "other"; }
  if (a.step !== step) return;                                     // 기다리는 동안 다른 화면으로 갔다
  if (!trouble) { a.touched = true; keep(); $("screen").querySelector(".body").classList.add("ok"); tell(...said(result)); main(NEXT, next); $("main").focus(); return; }
  box.inert = false; tell("bad", (TROUBLE[trouble] || TROUBLE.busy)[0]);
  if (byHand && ["key", "scope"].includes(trouble)) main(say("직접 바꾸기", "Change it by hand"), byHand); else main(say("다시 저장하기", "Save again"), again);
}

/** 받는 시각 고르기: 시계와 −, +, 그 아래 해를 끄는 막대(오전 5시 ~ 오후 9시). 숫자만 바뀌고 다른 것은 움직이지 않는다. */
function dial() {
  const [FIRST, LAST] = [5, 21], hour = () => parseInt(a.time, 10), fit = (n) => Math.min(LAST, Math.max(FIRST, n));
  const half = h("small"), digits = h("b"), bar = h("input", { type: "range", min: FIRST, max: LAST, step: 1, value: fit(hour()), ariaLabel: say("받는 시각", "Mail time"), "data-first": "", oninput: () => set(Number(bar.value)), onkeydown: enter });
  const paint = () => { const now = PD.clock(a.time); half.textContent = now.half; digits.textContent = now.time; bar.ariaValueText = now.words; bar.style.setProperty("--at", (fit(hour()) - FIRST) / (LAST - FIRST)); };
  const set = (n) => { a.time = `${String(fit(n)).padStart(2, "0")}:00`; bar.value = n; keep(); paint(); };
  const button = (sign, by, label) => h("button", { type: "button", ariaLabel: label, onclick: () => set(by < 0 && !a.time.endsWith(":00") ? hour() : hour() + by) }, sign);      // 07:30 에서 − 는 7시
  paint();
  return h("div", { className: "dial" }, h("div", { className: "now" }, button("−", -1, say("한 시간 일찍", "One hour earlier")), h("p", {}, half, digits), button("+", 1, say("한 시간 늦게", "One hour later"))), bar,
    h("div", { className: "ends", ariaHidden: "true" }, h("span", {}, PD.clock(`0${FIRST}:00`).words), h("span", {}, PD.clock(`${LAST}:00`).words)));
}

const seen = new Map(), papersOf = (n) => (n || n === 0 ? say(`${n.toLocaleString()}편`, n.toLocaleString()) : "");       // 낱말 → 지난 7일에 나온 논문 수 (Europe PMC)
/** 지난 7일에 몇 편 나왔는지 세어 두고 then 을 부른다. 덤이라 안 되면 조용히 넘어간다. */
async function count(word, then) {
  if (seen.has(word)) return;
  seen.set(word, null);
  try { seen.set(word, await PD.recent(word)); } catch { return; }
  then();
}
const KOREAN = /[ㄱ-ㅎㅏ-ㅣ가-힣]/;
/** 새로 넣은 낱말들을 보고 하는 말. 괜찮으면 아무 말도 하지 않는다. */
function judge(list, typing) {
  const busy = list.find((w) => seen.get(w) > 300);
  if ([...list, typing].some((w) => KOREAN.test(w.replace(/[(（][^]*$/, "")))) tell("warn", say("논문은 영어로 쓰여 있어요. 영어로 적어 주세요.", "Papers are in English, so please use English words."));
  else if (busy) tell("warn", say(`${busy} 은(는) 너무 흔해요. 더 좁은 말이 좋아요.`, `${busy} is very common. A narrower word works better.`));
  else tell("");
}

/** 저장소에 적혀 있는 줄들(have)에 더하고 빼는 칸. 새 줄은 맨 위에 놓이고, 뺀 줄은 저장할 때까지 흐리게 남아 있어 되돌릴 수 있다. */
function entries(have, { placeholder, label, changed, counted }) {
  const add = [], drop = [], notes = new Map(), list = h("ul", { className: "entries" }), input = h("input", { className: "field", type: "text", placeholder, ariaLabel: label, autocomplete: "off", spellcheck: false, "data-first": "" });
  const without = (from, x) => from.splice(from.indexOf(x), 1);
  const row = (text, fresh) => {
    const b = h("button", { type: "button", onclick: () => {
      if (fresh) { without(add, text); li.remove(); } else if (li.classList.toggle("off")) drop.push(text); else without(drop, text);
      name(); changed();
    } }), note = h("small", {}, counted && papersOf(seen.get(text))), li = h("li", { className: fresh ? "new" : "" }, h("span", {}, text), note, b);
    const name = () => { const off = li.classList.contains("off"); b.textContent = off ? say("되돌리기", "Undo") : "×"; b.ariaLabel = off ? say(`${text} 되돌리기`, `Keep ${text}`) : say(`${text} 빼기`, `Remove ${text}`); };
    name(); notes.set(text, note);
    return li;
  };
  const take = () => {
    for (const word of input.value.split(/[,，;\n](?![^()（）]*[)）])/).map((s) => s.replace(/^[-+•·#>\s]+/, "").trim())) {       // (함께: …) 안의 쉼표에서는 나누지 않는다
      if (!word || [...have, ...add].some((x) => x.toLowerCase() === word.toLowerCase())) continue;
      add.push(word); list.prepend(row(word, true));
      if (counted && !KOREAN.test(word) && !/[(（]/.test(word)) count(word, () => { notes.get(word).textContent = papersOf(seen.get(word)); changed(); });
    }
    input.value = ""; changed();
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing && input.value.trim()) { e.preventDefault(); take(); } else enter(e); });
  input.addEventListener("input", () => changed());
  list.append(...have.map((text) => row(text, false)));
  return { box: h("div", { className: "editing" }, input, list), add, drop, take, typing: () => input.value.trim() };
}

/** 낱말을 하나씩 넣는 칸. counted 면 낱말 옆에 숫자 자리를 미리 비워 두고, 나중에 숫자만 채운다 (글자를 치는 동안 화면이 움직이지 않게). */
function chips(list, { placeholder, label, clean, changed, counted }) {
  const numbers = new Map(), number = (word) => papersOf(seen.get(word));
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

const sheet = () => a.file || PD.fillForm(TEXT.form, a.many ? { themes: a.themes } : { ...a, themes: [] });           // 저장할 관심사 파일
const LAST = TEXT.ask.trimEnd().split("\n").pop();                  // 부탁할 글의 마지막 줄. 이 뒤에 내 연구를 붙인다
const request = () => `${TEXT.ask.trimEnd()}\n${!a.hub ? a.many ? divided() : a.research.trim() || say("(아직 적지 않았습니다. 먼저 내 연구를 물어봐 주세요)", "(Nothing yet. Please ask me about my research first)")
  : say(`■ 바꾸고 싶은 것\n${a.adding ? oneMore() : a.wish.trim()}\n\n■ 지금 쓰고 있는 관심사.md\n${a.have.file.trim()}`, `■ What I want to change\n${a.adding ? oneMore() : a.wish.trim()}\n\n■ My interests.md as it is now\n${a.have.file.trim()}`)}\n`;
const themeLine = (name) => say(`# 테마: ${name}`, `# Theme: ${name}`), onlyName = say("(이름만 적었어요. 이 이름에 맞게 채워 주세요)", "(Only a name so far. Please fill it in to fit the name)");
/** 연구 주제가 여럿일 때 부탁할 말. 테마로 나누는 것은 이렇게 적었을 때만 하라고 부탁해 두었다 (README.md 의 요청문). */
const divided = () => [say("분야마다 메일을 따로 받고 싶어요. 아래 이름 그대로 테마로 나눠 주세요.", "I want a separate mail for each field. Please divide the file into themes with exactly these names."),
  ...a.themes.map(({ name, research }) => `${themeLine(name)}\n${research.trim() || onlyName}`)].join("\n\n");
/** 지금 관심사에 새 주제(a.adding)를 더해 달라는 말. */
function oneMore() {
  const { now, name, research } = a.adding, first = !PD.readInterests(a.have.file).themes.length;
  return [say("연구 주제를 하나 더해서, 분야마다 메일을 따로 받고 싶어요.", "I want to add a research topic and get a separate mail for each field."),
    first ? say(`- 지금 관심사는 고치지 말고 "${themeLine(now.name)}" 줄 아래에 그대로 두세요.`, `- Do not change my present interests. Just put them under a line "${themeLine(now.name)}".`) : say("- 지금 있는 테마는 고치지 말고 그대로 두세요.", "- Do not change the themes that are there now."),
    say(`- 맨 아래에 "${themeLine(name)}" 을 새로 만들고 채워 주세요: ${research.trim() || onlyName}`, `- Add "${themeLine(name)}" at the end and fill it in: ${research.trim() || onlyName}`)].join("\n");
}
/** 나누기로 한 주제가 AI 의 답에 다 들어 있지 않으면, 다시 부탁할 말. 다 있으면 "". */
function missing(file) {
  const names = a.hub ? (a.adding ? [...(PD.readInterests(a.have.file).themes.length ? PD.readInterests(a.have.file).themes : [a.adding.now.name]), a.adding.name] : []) : a.many ? topicNames() : [];
  return PD.readInterests(file).themes.length >= names.length && (!a.adding || PD.hasTheme(file, a.adding.name)) ? "" : say(`관심사.md 전체를 다시 주세요. 이번에는 이 줄들로 나눠 주세요: ${names.map(themeLine).join(" / ")}`, `Please give me the whole interests.md again, divided by these lines: ${names.map(themeLine).join(" / ")}`);
}
/** 한 가지를 세 장면에 나눠 하는 일의 차례표. 한 장면에 한 가지만 한다. */
const crumbs = (names, now) => h("ol", { className: "crumbs" }, names.map((name, n) => h("li", { className: n === now ? "now" : n < now ? "done" : "" }, name)));
const CHAT = [say("글 복사", "Copy"), say("붙여 넣고 보내기", "Paste and send"), say("답 가져오기", "Bring the answer")], ALARM = [say("열쇠", "Key"), say("알람 넣기", "Alarm"), say("허락", "Permission")];
const byMyself = () => { a.file = ""; a.counts = null; keep(); go("keywords"); };
const ownWords = () => link(say("그냥 내가 적을래요", "I will type the words myself"), byMyself);
const asked = () => small(say("로그인은 그 창에서만 하세요. 이 안내는 볼 수 없어요.", "Sign in only in that window. This guide cannot see it."));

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

/** 찾을 낱말은 누가 고를지. */
const whoPicks = (ai, mine) => ({
  part: 0, title: say("찾을 낱말은 누가 고를까요?", "Who picks the search words?"),
  body: [h("div", { className: "choices" }, choice(say("AI 에게 맡길래요", "Let my AI do it"), say("쓰는 AI 채팅에 부탁하고 답을 가져와요", "Ask the AI chat you use and bring back its answer"), ai, say("추천", "Best")),
    choice(say("내가 적을래요", "I will"), say("영어 낱말 몇 개면 돼요", "A few words are enough"), mine))],
});

const MOST_TOPICS = 5, blankTheme = () => ({ name: "", research: "", keywords: [], authors: [] });
/** 주제 이름이 왜 안 되는지. 비어 있는 것은 보면 알아서 말하지 않는다. */
const sayName = (bad, names) => (!bad || bad.why === "empty" ? tell("") : tell("warn", bad.why === "same" ? say("주제마다 이름이 달라야 해요.", "Each topic needs a different name.") : say(`'${names[bad.at].trim()}' 은(는) 이름으로 쓸 수 없어요.`, `"${names[bad.at].trim()}" cannot be used as a name.`)));
/** 연구 주제 하나를 적는 칸: 이름과, 어떤 연구인지. research 가 없는 것(지금 관심사)은 이름만. */
function topicBox(topic, { example, changed, remove }) {
  const next = (e) => {                                          // Enter 는 아래의 빈칸으로, 다 찼으면 다음으로
    if (e.key !== "Enter" || e.isComposing) return;
    e.preventDefault();
    const boxes = [...$("screen").querySelectorAll(".topic input, .topic textarea")], empty = boxes.slice(boxes.indexOf(e.target) + 1).find((x) => !x.value.trim());
    if (empty) empty.focus(); else if (!$("main").disabled) $("main").click();
  };
  const name = h("input", { type: "text", value: topic.name, maxLength: 40, autocomplete: "off", spellcheck: false, placeholder: example ? say(`이름. 예) ${example}`, `Name, e.g. ${example}`) : say("이름", "Name"), ariaLabel: say("주제의 이름", "Name of the topic"), oninput: () => { topic.name = name.value; changed(); }, onkeydown: next });
  const about = "research" in topic && h("textarea", { value: topic.research, maxLength: 600, rows: 2, placeholder: say("어떤 연구인지 한 문장 (비워도 돼요)", "One sentence about it (optional)"), ariaLabel: say("어떤 연구인지", "What it is about"), oninput: () => { topic.research = about.value; changed(); }, onkeydown: next });
  return h("div", { className: "topic" }, name, remove && h("button", { type: "button", ariaLabel: say("이 주제 빼기", "Remove this topic"), onclick: remove }, "×"), about);
}

/** 찾을 낱말을 직접 적는 화면. 담을 곳은 topic(주제 하나, 나누지 않았으면 a). */
function pickWords(topic, crumbs, next) {
  const step = a.step, changed = () => {
    judge(topic.keywords, list.typing());
    $("main").disabled = !topic.keywords.length && !list.typing();
    for (const w of topic.keywords) if (!KOREAN.test(w)) count(w, () => { if (a.step === step) { list.count(w); changed(); } });
  };
  const list = chips(topic.keywords, { placeholder: "mitophagy", label: say("찾을 낱말", "Search words"), clean: PD.cleanTerm, changed, counted: true });
  return { part: 0, crumbs, title: say("무엇을 찾을까요?", "What should it look for?"), note: say("영어 낱말을 적고 Enter 를 누르세요. 여러 개면 더 좋아요.", "Type a word and press Enter. Several are better."), ready: changed,
           body: [list.box, small(say("낱말 옆의 숫자는 지난 7일에 나온 논문 수예요.", "The number next to a word: papers of the last 7 days."))], main: [NEXT, () => { list.add(); if (topic.keywords.length) next(); }] };
}
/** 챙겨 보는 연구자를 적는 화면. 버튼은 적은 분이 있으면 some, 없으면 none. next(칸) 로 간다. */
function pickPeople(topic, crumbs, next, [none, some] = [say("없어요, 다음", "None, next"), NEXT]) {
  const changed = () => {
    const typed = list.typing(), latin = [...topic.authors, typed].filter(Boolean).every((n) => /[A-Za-zÀ-ÿ]/.test(n)), label = topic.authors.length || typed ? some : none;
    if (latin) tell(""); else tell("warn", say("영어 이름으로 적어 주세요. 예) Richard Youle", "Please use Latin letters, e.g. Richard Youle"));
    $("main").disabled = !latin;
    if ($("main").textContent !== label) $("main").textContent = label;
  };
  const list = chips(topic.authors, { placeholder: "Richard Youle", label: say("연구자", "Researchers"), clean: PD.cleanTerm, changed });
  return { part: 0, crumbs, title: say("챙겨 보는 연구자가 있나요?", "Any researchers you follow?"), note: say("영어 이름을 적으면, 그분의 새 논문이 점수를 더 받아 위로 올라와요.", "Their new papers score higher and move up in the mail."),
           body: [list.box], main: [some, () => { list.add(); if (!$("main").disabled) next(list.box); }], ready: changed };
}

const screens = {
  start: null,                                                     // 첫 화면은 land()

  research() {
    const next = () => go("others"), ready = () => { $("main").disabled = !box.value.trim(); };
    const box = h("textarea", { className: "field", value: a.research, maxLength: 600, "data-first": "", ariaLabel: say("내 연구", "Your research"), onkeydown: enter,
      placeholder: say("예) 파킨슨병 모델에서 손상된 미토콘드리아가 없어지는 원리를 연구해요", "e.g. How damaged mitochondria are cleared in models of Parkinson's disease"),
      oninput: () => { a.research = box.value; if (a.themes[0]) a.themes[0].research = box.value; keep(); ready(); } });
    return { part: 0, title: say("어떤 연구를 하세요?", "What do you work on?"), note: say("한 문장이면 돼요.", "One sentence is enough."), ready,
             body: [box, link(say("건너뛰기", "Skip"), next), trust("mine"), h("p", { className: "hint" }, say("이 안내는 다른 창을 눌러도 늘 위에 떠 있어요. 맨 위를 끌어 오른쪽이나 왼쪽에 두세요.", "This guide stays on top of other windows. Drag it by its top edge to the right or the left."))],
             main: [NEXT, next] };
  },

  others: () => ({
    part: 0, title: say("다른 연구 주제도 있나요?", "Do you have another research topic?"),
    body: [h("div", { className: "choices" },
      choice(say("아니요, 하나예요", "No, just this one"), say("모두 메일 한 통으로 와요", "Everything comes in one mail"), () => { a.many = false; keep(); go("who"); }),
      choice(say("네, 더 있어요", "Yes, I have more"), say("주제마다 메일이 따로 와요", "Each topic gets its own mail"), () => { a.many = true; keep(); go("topics"); })),
      small(say("서로 가까운 주제라면 하나로 두고, 낱말만 더 적는 편이 나아요.", "If your topics are close to each other, keep them as one and just use more words."))],
  }),

  topics() {
    a.themes[0] ||= { name: "", research: a.research, keywords: a.keywords, authors: a.authors };
    while (a.themes.length < 2) a.themes.push(blankTheme());
    const used = () => a.themes.filter((theme) => theme.name.trim() || theme.research.trim()), examples = [say("미토파지", "Mitophagy"), say("리소좀", "Lysosomes")];
    const check = () => { const bad = PD.wrongName(used().map((theme) => theme.name)); $("main").disabled = Boolean(bad) || used().length < 2; sayName(bad, used().map((theme) => theme.name)); };
    const row = (theme, n) => {
      const box = topicBox(theme, { example: examples[n], changed: () => { a.research = a.themes[0].research; keep(); check(); }, remove: n > 1 && (() => { a.themes.splice(a.themes.indexOf(theme), 1); box.remove(); plus.hidden = false; keep(); check(); }) });
      return box;
    };
    const list = h("div", { className: "topics" }, a.themes.map(row));
    const plus = link(say("+ 주제 더하기", "+ Add a topic"), () => { a.themes.push(blankTheme()); const box = row(a.themes.at(-1), a.themes.length - 1); list.append(box); box.querySelector("input").focus(); plus.hidden = a.themes.length >= MOST_TOPICS; keep(); check(); });
    plus.hidden = a.themes.length >= MOST_TOPICS;
    return { part: 0, title: say("주제마다 이름을 붙여 주세요", "Give each topic a name"), note: say("이름은 메일 제목에 보여요. 짧을수록 좋아요.", "The name appears in the mail subject, so keep it short."), body: [list, plus, notice()], ready: check,
             main: [NEXT, () => { a.themes = used(); for (const theme of a.themes) theme.name = PD.cleanName(theme.name); keep(); go("who"); }] };
  },

  who: () => whoPicks(() => go("ask"), byMyself),

  ask: () => ({
    part: 0, title: say("어느 AI 에게 부탁할까요?", "Which AI will you ask?"), note: say("평소 쓰는 것으로 고르세요. 무료 계정이면 충분해요.", "Pick the one you use. A free account is enough."),
    body: [h("div", { className: "choices" }, Object.entries(AIS).map(([id, [name]]) => choice(name, "", () => { a.chat = id; keep(); go("chat-0"); })))],
  }),

  "chat-0"() {
    const [name, url] = AIS[a.chat] || AIS.chatgpt;
    return { part: 0, crumbs: crumbs(CHAT, 0), title: say("부탁할 글을 복사해요", "Copy the request"), note: a.hub ? say("제가 미리 써 두었어요. 지금 관심사도 들어 있어요.", "It is already written, with your current interests in it.") : say("제가 미리 써 두었어요. 내 연구도 들어 있어요.", "It is already written, with your research in it."),
             body: [h("div", { className: "letter", ariaHidden: "true" }, request().slice(0, 170), " …")],
             main: [say(`복사하고 ${name} 열기`, `Copy it and open ${name}`), () => { copy(request()); go("chat-1"); openSide(url); }, { out: true }] };
  },

  "chat-1"() {
    const [name, url] = AIS[a.chat] || AIS.chatgpt, list = todo([say("옆 창의 채팅 칸 누르기", "Click the chat box in that window"), say("{Ctrl+V} 로 붙여 넣기", "Paste with {Ctrl+V}"), say("보내기 {Enter}", "Send it {Enter}")],
      { again: link(say("다시 복사하고 열기", "Copy and open again"), () => { tell(""); copy(request()); openSide(url); }) });
    return { part: 0, crumbs: crumbs(CHAT, 1), title: say(`${name} 에 붙여 넣고 보내요`, `Paste it into ${name} and send it`), body: [list, notice(), asked()],
             main: [say("보냈어요", "I sent it"), () => go("chat-2"), { after: true }], ready: list.live };
  },

  "chat-2": () => pasting({
    part: 0, crumbs: crumbs(CHAT, 2), title: say("답이 다 나오면 복사해 와요", "When the answer is complete, copy it"), long: true, label: say("AI 의 답", "The answer"),
    items: [say("답이 끝까지 나올 때까지 기다리기", "Wait until the answer is complete"), say("맨 아래 ③ 상자의 {copy} 누르기", "Press {copy} on box ③ at the bottom")],
    extra: [more(say("③ 상자가 안 보여요", "I do not see box ③"), say("답 전체를 복사해도 돼요. 답 바로 아래의 복사 버튼을 누르세요. AI 가 무엇을 물었으면 먼저 답해 주세요.", "You can copy the whole answer with the copy button right below it. If the AI asked you something, answer it first.")), !a.hub && ownWords()],
    check(text) {
      const own = text.includes(LAST), file = PD.tidyAnswer(own ? text.slice(text.lastIndexOf(LAST) + LAST.length) : text), it = PD.readInterests(file), same = a.hub && file === PD.tidyAnswer(a.have.file);
      if (!file || !it.ok || same) return { bad: own ? say("아직 내가 보낸 글이 복사돼 있어요. AI 의 답에서 ③ 상자의 복사 버튼을 눌러 주세요.", "The copied text is still your own request. Press the copy button of box ③ in the answer.")
        : say("관심사 글이 아니에요. AI 의 답에서 ③ 상자의 복사 버튼을 눌러 주세요.", "This is not the finished file. Press the copy button of box ③ in the answer.") };
      const again = missing(file), take = () => { Object.assign(a, { file, counts: it.counts }); keep(); };
      if (again) return { bad: [say("주제가 다 나뉘어 있지 않아요. AI 에게 이 말을 보내고, 새 답을 복사해 오세요. ", "The answer does not have all of your topics. Send this to the AI, then copy its new answer. "), copier(() => again, say("보낼 말 복사", "Copy the message")),
        !a.hub && link(say("이대로 쓸래요", "Use it as it is"), () => { closeSide(); take(); go("account"); })].filter(Boolean) };
      const said = say(`잘 받았어요. ${amount(it.counts)}이에요.`, `Got it: ${amount(it.counts)}.`);
      if (a.hub) return { said, label: SAVE, next: () => saveInterests($("screen").querySelector(".body"), () => file) };
      take();
      return { said, next: () => go("account") };
    },
  }),

/* ---------------------------------------------------------------- 화면: GitHub */

  account: () => ({
    part: 1, title: say("GitHub 계정이 있나요?", "Do you have a GitHub account?"), note: say("밤마다 논문을 대신 찾아 줄 무료 서비스예요.", "It is the free service that looks for papers every night."),
    body: [h("div", { className: "choices" }, choice(say("있어요", "Yes"), "", () => go("repo")), choice(say("없어요", "No"), say("지금 같이 만들어요. 무료예요", "Let us make one now. It is free"), () => go("signup"))), explain(say("GitHub 가 뭐예요?", "What is GitHub?"), "github")],
  }),

  signup: () => doing({
    part: 1, title: say("GitHub 에 가입해요", "Sign up for GitHub"), url: "https://github.com/signup", open: say("가입 창 열기", "Open the sign-up page"), done: say("가입했어요", "I signed up"),
    items: [say("이메일, 비밀번호, 영문 아이디 적기", "Enter your email, a password and a username"), say("메일로 온 숫자 적기", "Type the code from the mail"), say("요금제를 물으면 {Free}", "If it asks about plans: {Free}")],
    then: () => go("repo"), extra: [asked()],
  }),

  repo: () => doing({
    part: 1, title: say("내 저장소를 만들어요", "Make your own repository"), note: say("프로그램과 내 설정이 담기는 내\u00a0폴더예요. 비공개라 나만\u00a0봐요.", "Your folder for the program and your settings. It is private, so only you can see it."),
    scene: "repo", url: "repo", open: say("GitHub 창 열기", "Open GitHub"), done: say("만들었어요", "I made it"), then: () => go(a.byHand ? "user" : "key"),
    extra: [more(say("이미 있다고 나와요", "It says the name already exists"), say("전에 만든 것이 있는 거예요. 새로 만들지 말고 '만들었어요'를 누르세요.", "You made it before. Do not make another one, just press \"I made it\".")), asked()],
  }),

  key: () => pasting({
    part: 1, title: say("열쇠를 하나 만들어요", "Make a key"), note: a.hub ? say("바꾸러 올 때마다 하루짜리를 새로 만들어요. 지난번 것은 이미 끝났어요.", "You make a new one-day key for each visit. The last one has ended.") : say("나머지 설정을 제가 대신 하도록 잠깐 빌려주는 출입증이에요. GitHub 에서는 token 이라고 해요.", "A pass you lend to this guide, so that it can do the rest for you. GitHub calls it a token."),
    scene: "key", ...KEY,
    safe: "key", extra: [link(a.hub ? say("열쇠 없이 GitHub 에서 직접 바꿀래요", "I will change it on GitHub myself, without a key") : say("열쇠 없이 직접 할래요", "I will do it by hand, without a key"), () => { a.byHand = true; keep(); if (a.hub) onward(); else go("user"); })],
    async check(value) {
      const wrong = await tryKey(value, async (key) => {
        const call = PD.github(key), { login, ...repo } = await PD.findRepo(call), have = await PD.readSettings(call, repo.full, FILE);
        secret.key = key; Object.assign(a, { login, repo, have, byHand: false, keyed: true });
        if (a.hub || !a.timed) a.time = have.time;                 // 전에 정해 둔 것이 있으면 거기서부터 고르게
        if (!a.most && have.most && Object.values(have.most).some(Boolean)) a.most = have.most;
        keep();
      });
      if (wrong) return wrong;
      const next = () => { if (a.hub) onward(); else go(a.from && secret.app && a.to ? "install" : "from"); };
      return a.repo.open ? { kind: "warn", label: say("괜찮아요, 다음", "That is fine, next"), next, said: [say("이 저장소는 누구나 볼 수 있어요. 적은 관심사도 보여요. ", "Anyone can see this repository, and your interests with it. "), away(say("비공개로 바꾸기", "Make it private"), mine("/settings"))] }
        : { said: say("좋아요. 저장소와 이어졌어요.", "Great, your repository is connected."), next };
    },
  }),

  user() {
    const clean = (s) => s.trim().replace(/^(https?:\/\/)?(www\.)?github\.com\//i, "").replace(/^@/, "").split("/")[0], fine = () => /^[a-z\d](?:[a-z\d]|-(?=[a-z\d])){0,38}$/i.test(clean(box.value));
    const next = () => { if (fine()) { a.login = clean(box.value); a.repo = { full: `${a.login}/PaperDigest`, branch: "main", open: false }; keep(); if (a.hub) onward(); else go("from"); } };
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
             body: [box, notice(), small(say("내 메일과 따로 두고 싶으면, 논문 메일만 보낼 Gmail 을 새로 만드세요. 무료예요.", "To keep it apart from your own mail, make a new Gmail just for the paper mails. It is free.")), away(say("새 Gmail 만들기", "Make a new Gmail"), "https://accounts.google.com/signup")] };
  },

  app: () => pasting({
    part: 2, title: say("앱 비밀번호를 만들어요", "Make an app password"), note: say("진짜 비밀번호 대신 쓰는 16자리예요.", "16 letters to use instead of your real password."),
    scene: "app", open: say("Google 창 열기", "Open Google"), label: say("16자리 앱 비밀번호", "The 16-letter app password"),
    safe: "app", extra: [more(say("만들 수 없다고 나와요", "It says I cannot make one"), say("2단계 인증을 먼저 켜야 해요. 회사·학교 계정에서는 안 돼요. ", "Turn on 2-Step Verification first. Work and school accounts do not work. "),
      away(say("2단계 인증 켜는 창 열기", "Open 2-Step Verification"), "https://myaccount.google.com/signinoptions/two-step-verification")), asked()],
    check(value) {
      const letters = value.replace(/\s/g, "");
      if (!/^[a-z]{16}$/i.test(letters)) return { bad: say("영문자 16자리가 아니에요. 다시 복사해 주세요.", "That is not 16 letters. Please copy them again.") };
      secret.app = letters;
      return { said: say("좋아요. 이제 거의 다 됐어요.", "Great, almost there."), next: () => { if (job.state === "trouble") job.state = "idle"; go("to"); } };
    },
  }),

  to() {
    const next = () => go(a.timed ? begins() : "time"), use = (address) => { a.to = address; keep(); next(); }, fine = () => MAIL.test(box.value.trim());      // 주소만 고치러 왔으면 시각은 다시 묻지 않는다
    const other = () => { list.hidden = true; box.hidden = false; box.focus(); main(NEXT, () => { if (fine()) use(box.value.trim()); }); ready(); }, ready = () => { $("main").disabled = !fine(); };
    const box = h("input", { className: "field", type: "email", value: a.to === a.from ? "" : a.to, autocomplete: "email", spellcheck: false, placeholder: "name@example.com", hidden: true, ariaLabel: say("받을 메일 주소", "Your mail address"), onkeydown: enter, oninput: ready });
    const list = h("div", { className: "choices" }, choice(say("같은 Gmail 로", "The same Gmail"), a.from, () => use(a.from)), choice(say("다른 메일로", "Another address"), say("학교나 회사 메일도 돼요", "Work or school mail is fine"), other));
    return { part: 3, title: say("메일은 어디로 받을까요?", "Where should the mail go?"), body: [list, box], ready: () => { if (a.to && a.to !== a.from) other(); } };
  },

  time() {
    const box = dial(), old = a.have?.time, pick = () => { a.timed = true; keep(); go(a.hub ? "time-1" : begins()); };
    const save = () => saving(box, SAVE, saveTime, () => ["good", say(`저장했어요. 다음 메일부터 ${at()}에 와요.`, `Saved. From the next mail on, it comes at ${at()}.`)], () => moveOn(old), () => go("time-1"));
    return { part: 3, title: say("몇 시에 받을까요?", "What time should the mail come?"), note: say("새 논문이 있는 날, 이 시각에 맞춰 보내요.", "On days with new papers, it is sent at this time."), main: a.hub && able() ? [SAVE, save] : [NEXT, pick],
             body: [box, notice(), !a.hub && small(say("첫 메일은 설정이 끝나면 바로 와요. 시각은 나중에도 바꿀 수 있어요.", "The first mail comes right after the setup. You can change the time later."))] };
  },

  "time-1": () => doing({ ...timeByHand(), done: say("저장했어요", "I saved it"), then: () => { closeSide(); a.touched = true; moveOn(a.have?.time); }, extra: [asked()] }),

/* ---------------------------------------------------------------- 화면: 첫 메일 */

  install() {
    if (job.state === "idle") {
      const facts = [[a.many ? say("연구 주제", "Topics") : say("찾는 말", "Look for"), a.many ? topicNames().join(", ") : words()], [say("저장소", "Repository"), a.repo?.full], [say("보내는 곳", "Sent by"), a.from], [say("받는 곳", "Mail to"), a.to], [say("받는 시각", "Mail time"), daily()]];
      return { part: 3, title: say("이대로 설정할까요?", "Set it up like this?"), note: say("누르면 제가 저장소에 넣고 첫 메일까지 보내요.", "The guide puts this into your repository and sends the first mail."),
               body: [h("dl", { className: "facts" }, facts.map(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])), small(say("주소와 비밀번호는 잠근 채로 내 저장소에만 넣어요. 넣은 뒤에는 아무도 다시 볼 수 없어요.", "The addresses and the password are locked and go only into your repository. Once they are in, nobody can read them again."))], main: [say("설정하기", "Set it up"), () => { work(); show(); }] };
    }
    return { part: 3, title: job.state !== "trouble" ? say("설정하고 있어요", "Setting it up") : later() ? say("조금 늦게 와요", "It will be a little late")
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
        : job.zero ? say("지난 7일에 맞는 논문이 없어 시험 메일을 보냈어요.", "No papers matched in the last 7 days, so a test mail was sent.") : a.many ? say(`${a.to} 로 보냈어요. 새\u00a0논문이 있는 주제마다 한\u00a0통씩이에요.`, `It was sent to ${a.to}, one mail for each topic with new papers.`) : say(`${a.to} 로 보냈어요.`, `It was sent to ${a.to}.`) };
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
      choice(say("최대 편수를 정할래요", "Set a maximum"), say("추천하는 수가 있어요. 설정 약 1분", "We suggest numbers. Setup: about 1 min"), () => go("papers-0"))), notice()],
  }),

  "papers-0"() {
    if (a.hub ? !a.most : !limited()) { a.most = { ...PD.SUGGESTED }; keep(); }
    const rows = h("ul", { className: "most" }, MAILS.filter(([id]) => id in a.most).map(mostRow)), byHand = () => go("papers-1");
    const save = () => {
      if (!able() && (a.hub || limited() || chosen(a.papers))) byHand();
      else if (!able()) { a.papers = "no"; keep(); go(rest()); }                                  // 모두 껐다: 처음 그대로라 고칠 것이 없다
      else saving(rows, SAVE, () => saveMost(a.most), (there) => {
        a.papers = there && limited() ? "set" : "no"; keep();
        return there ? ["good", say("저장했어요. ", "Saved. "), mostText()] : ["warn", say("이 저장소의 설정 파일에는 이 설정이 없어요. 지금처럼 논문이 모두 와요.", "The settings file of this repository does not have this setting. You keep getting all papers.")];
      }, () => go(rest()), byHand);
    };
    return { part: 3, title: say("메일마다 최대 몇\u00a0편씩 받을까요?", "At most how many papers in each mail?"), note: a.hub ? say("점수가 높은 논문부터 이만큼 실려요.", "The papers with the highest scores come first.") : say("추천하는 수예요. 원하는 대로 바꾸세요.", "Our suggestions. Change them as you like."),
             body: [rows, notice(), small(say("끄면 그 메일은 제한 없이 와요.", "Switch a mail off to get all of its papers."))], main: [able() ? SAVE : NEXT, save] };
  },

  "papers-1": () => doing({
    part: 3, title: say("설정 파일의 숫자를 바꿔요", "Change the numbers in the settings file"), note: Object.values(a.most).includes(0) && say("0 은 제한 없음이에요.", "0 means no limit."), scene: "most",
    url: page("/edit/main/config.toml"), open: say("GitHub 창 열기", "Open GitHub"), done: say("저장했어요", "I saved it"),
    then: () => { closeSide(); a.papers = limited() ? "set" : "no"; a.touched = true; keep(); go(rest()); },
    extra: [more(say("max_papers 가 안 보여요", "I do not see max_papers"), say("이 설정이 생기기 전에 만든 저장소예요. 그대로 두면 논문이 모두 와요. ", "Your repository was made before this setting existed. Leave the file as it is and you get all papers. "),
      link(say("그냥 넘어가기", "Skip this"), () => { a.papers = "no"; keep(); go(rest()); })), asked()],
  }),

/* ---------------------------------------------------------------- 화면: 고르는 일. 제시간에 울리는 알람 (tools/morning-alarm.gs) */

  alarm: () => ({
    part: 4, title: known() ? say(`${at()}에 꼭 맞춰 받을까요?`, `Do you want the mail at ${at()} sharp?`) : say("제시간에 꼭 맞춰 받을까요?", "Do you want the mail right on time?"),
    note: say("GitHub 혼자서는 몇 시간씩 늦는 날이 많아요. 무료\u00a0Google\u00a0알람을 달면 날마다 깨워서 제시간에 와요.", "On its own, GitHub is often a few hours late. A free Google alarm wakes it every day, so the mail comes on time."),
    body: [h("div", { className: "choices" },
      choice(say("네, 제시간에 받을래요", "Yes, on time"), say("설정 약 5분", "Setup: about 5 min"), async () => { if (a.only) await popOut(); a.want = "alarm-0"; go(known() ? "alarm-0" : "when"); }, say("추천", "Best")),
      choice(say("조금 늦어도 괜찮아요", "A little late is fine"), say("나중에 달아도 돼요", "You can add it later"), () => { a.alarm = "no"; keep(); go(rest()); }))],
  }),

  "alarm-0": () => pasting({
    part: 4, crumbs: crumbs(ALARM, 0), title: say("알람용 열쇠를 만들어요", "Make a key for the alarm"), note: say("날마다 내 저장소를 깨우는 일만 하는 열쇠예요.", "All it does is wake your repository every day."), scene: "alarm", ...KEY, safe: "alarm", extra: a.only ? [asked()] : [],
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
    text: () => PD.fillAlarm(TEXT.alarm, { REPO: a.repo.full, TOKEN: secret.alarm, TIMEZONE: PD.english ? (a.zone !== "kept" && myZone()) || NEW_YORK : "" }, a.time),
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
      safe: "allow", extra: [skip,
        more(say("빨간 글이 나와요", "I see red text"), say("▷ 실행을 한 번 더 눌러 보세요. 그래도 나오면 ", "Press ▷ Run once more. If it stays, "), link(say("열쇠부터 다시 만들어요", "start again with a new key"), () => go("alarm-0")))],
    }));
  },

/* ---------------------------------------------------------------- 화면: 고르는 일. AI 요약 */

  ai: () => ({
    part: 5, title: say("AI 요약도 받을까요?", "Add AI summaries?"), note: say("논문마다 점수와 내 연구와의 관련성을 적어\u00a0줘요. 설정은 약\u00a010분이고, 나중에 해도 돼요.", "A score and a note on your research for each paper. The setup takes about 10 minutes, and you can do it later."),
    body: [h("div", { className: "choices" },
      choice("ChatGPT", say("유료 요금제", "Paid plans"), () => learn("chatgpt")), choice("Gemini", "Google AI Pro, Ultra", () => learn("gemini")),
      choice("Claude", say("Pro 이상, Team 포함", "Pro and above, including Team"), () => learn("claude")), choice(say("무료 계정만 있어요", "Only free accounts"), "", () => learn("free")),
      choice(say("AI 는 쓰지 않을래요", "No AI"), "", () => { a.ai = "no"; keep(); go(rest()); })), explain(say("AI 는 무엇을 보나요?", "What does the AI see?"), "ai")],
  }),

/* ---------------------------------------------------------------- 화면: 끝 */

  done() {
    const onTime = a.alarm === "set", repo = a.repo?.full;
    const left = [!onTime && choice(say(`${at()}에 꼭 맞춰 받기`, `Get it at ${at()} sharp`), say("설정 약 5분. 달지 않으면 몇 시간 늦는 날이 많아요", "Setup: about 5 min. Without it, the mail is often a few hours late"), () => go("alarm-0")),
      !a.only && !chosen(a.ai) && choice(say("AI 요약 받기", "Get AI summaries"), say("설정 약 10분", "Setup: about 10 min"), () => go("ai")),
      !a.only && !chosen(a.papers) && choice(say("최대 논문 수 정하기", "Set a paper limit"), say("설정 약 1분", "Setup: about 1 min"), () => go("papers-0"))].filter(Boolean);
    return {
      part: 6, title: say("다 됐어요!", "All done!"), note: onTime ? say(`새 논문이 있는 날 ${at()}에 ${a.many ? "주제마다 메일이" : "메일이"} 와요. 열어 둔 창은 모두 닫아도 돼요.`, `On days with new papers, ${a.many ? "a mail for each topic" : "the mail"} comes at ${at()}. You can close all windows.`)
        : say(`새 논문이 있는 날 ${at()}가 지나면 ${a.many ? "주제마다 " : ""}메일이\u00a0와요. 열어 둔 창은 모두 닫아도 돼요.`, `On days with new papers, ${a.many ? "a mail for each topic" : "the mail"} comes after ${at()}. You can close all windows.`),
      body: [left.length > 0 && small(say("더 하고 싶으면", "If you want more")), left.length > 0 && h("div", { className: "choices" }, left),
        a.zone === "kept" && small(say("", "The mail follows New York time. "), away(say("", "Change the time zone"), page(`/edit/main/.github/workflows/${FLOW}`))),
        !a.only && small(say("관심사와 연구 주제, 받는 시각, 논문 수는 메일 맨 아래의 '설정 바꾸기'에서 언제든 바꿀 수 있어요.", "You can change your interests, topics, the time and the number of papers whenever you like, with \"Change settings\" at the bottom of every mail.")),
        h("div", { className: "links" }, !a.only && link(say("지금 설정 바꾸기", "Change settings now"), () => go("settings")), repo && away(say("사용법 보기", "Read the guide"), page(`/blob/main/${GUIDE}`)), stopping(), forget()), made()].filter(Boolean),
      main: CLOSE(),
    };
  },

/* ---------------------------------------------------------------- 화면: 설정 바꾸기 (첫 설정을 마친 사람. 무엇을 바꿀지 먼저 고르고, 열쇠는 그다음에 한 번만) */

  settings() {
    a.hub = true;
    const have = a.have, row = (icon, name, now, act) => { const b = choice(name, now, act); b.classList.add("with"); b.prepend(drawn(PD.app(icon))); return b; };
    const change = (step) => async () => { if (a.only) await popOut(); a.want = step; if (step === "papers-0") a.most = have?.most ? { ...have.most } : a.most; if (step === "time" && have) a.time = have.time; onward(); };
    const adds = [!chosen(a.alarm) && row("alarm", say("제시간에 받기", "Get it on time"), say("Google 알람 달기. 설정 약 5분", "Google alarm. Setup: about 5 min"), change("alarm-0")),
                  !chosen(a.ai) && row("ai", say("AI 요약 받기", "Get AI summaries"), say("점수와 요약. 설정 약 10분", "With scores. Setup: about 10 min"), change("ai"))].filter(Boolean);
    return { part: 6, title: say("무엇을 바꿀까요?", "What do you want to change?"), main: a.touched ? [say("다 바꿨어요", "I am done"), () => go("changed")] : [""],
             body: [h("div", { className: "choices" }, row("interests", say("관심사", "Interests"), have ? amount(have.counts) : say("찾는 낱말과 연구자", "Search words and researchers"), change("interests")),
                      row("time", say("받는 시각", "Mail time"), known() ? daily() : say("메일이 오는 시각", "When the mail comes"), change("time")),
                      row("papers", say("최대 논문 수", "Paper limit"), have?.most ? mostOf(have.most) || say("제한 없음", "No limit") : say("한 통에 몇 편까지 실을지", "How many papers one mail may hold"), change("papers-0")),
                      row("inbox", say("받는 주소", "Mail address"), say("메일을 받을 곳", "Where the mail goes"), change("address"))),
                    adds.length > 0 && small(say("아직 없으면 더할 수 있어요", "Add these if you do not have them yet")), adds.length > 0 && h("div", { className: "choices" }, adds),
                    h("div", { className: "links" }, a.byHand && link(say("열쇠로 대신 하게 할래요", "Use a key and let the guide do it"), () => { a.byHand = false; a.want = "settings"; keep(); go("key"); }), stopping()), made()] };
  },

  when: () => ({
    part: 3, title: say("지금 몇 시에 받고 있나요?", "What time does the mail come now?"), note: say("설정할 때 고른 시각이에요. 고른 적이 없으면 오전\u00a07시예요.", "The time you chose in the setup. If you did not choose one, it is 7 AM."),
    body: [dial()], main: [NEXT, () => { a.timed = true; keep(); if (a.hub) onward(); else go(a.want); }],
  }),

  interests() {
    if (!able()) return doing({ part: 0, title: say("관심사 파일을 고쳐요", "Change the interests file"), url: page(`/edit/main/${FILE}`), scene: "fix", open: say("GitHub 창 열기", "Open GitHub"), done: say("저장했어요", "I saved it"),
      then: () => { closeSide(); a.touched = true; keep(); go("settings"); }, extra: [away(say("연구 주제를 여럿으로 나누는 법", "How to divide it into topics"), page(`/blob/main/${GUIDE}`) + say("#테마로-나누기", "#divide-into-themes")),
        link(say("열쇠를 만들어 여기서 고칠래요", "Make a key and change them here"), () => { a.byHand = false; keep(); go("key"); }), asked()] });
    const lists = PD.listsOf(a.have.file), { ok, themes } = PD.readInterests(a.have.file), pick = (kind) => () => { a.kind = kind; a.theme = lists[0]?.name || ""; keep(); go(lists.length > 1 ? "theme" : "lines"); };
    return { part: 0, title: say("관심사를 어떻게 바꿀까요?", "How do you want to change your interests?"), note: say(`지금은 ${amount(a.have.counts)}이에요.`, `You have ${amount(a.have.counts)} now.`),
             body: [h("div", { className: "choices" }, choice(say("AI 에게 맡길래요", "Let my AI do it"), say("바꾸고 싶은 것만 말하면 돼요", "Just say what you want to change"), () => { a.adding = null; keep(); go("wish"); }),
                      choice(say("낱말 더하고 빼기", "Add and remove words"), "", pick("keywords")), choice(say("연구자 더하고 빼기", "Add and remove researchers"), "", pick("authors")),
                      ok && choice(say("연구 주제 더하기", "Add a research topic"), say("주제마다 메일이 따로 와요", "Each topic gets its own mail"), () => { if (!a.adding || PD.hasTheme(a.have.file, a.adding.name)) a.adding = { now: { name: PD.suggestName(a.have.file) }, ...blankTheme() }; keep(); go("topic"); }),
                      ok && themes.length > 0 && choice(say("주제 이름 바꾸거나 빼기", "Rename or remove topics"), themes.join(", "), () => go("topic-names"))),
                    away(say("GitHub 에서 직접 고치기", "Change the file on GitHub"), page(`/edit/main/${FILE}`))] };
  },

  topic() {
    const { now, ...it } = a.adding, { themes } = PD.readInterests(a.have.file), names = () => [...(themes.length ? themes : [now.name]), a.adding.name];
    const check = () => { const bad = PD.wrongName(names()); $("main").disabled = Boolean(bad); sayName(bad, names()); }, changed = () => { keep(); check(); };
    return { part: 0, title: say("어떤 주제를 더할까요?", "Which topic do you want to add?"), note: say("이름은 메일 제목에 보여요. 짧을수록 좋아요.", "The name appears in the mail subject, so keep it short."), ready: check,
             body: [h("div", { className: "topics" }, topicBox(a.adding, { example: say("리소좀", "Lysosomes"), changed })), !themes.length && small(say("지금 관심사에도 이름을 붙여 주세요.", "Your present interests need a name, too.")), !themes.length && h("div", { className: "topics" }, topicBox(now, { changed })), notice(),
               small(say("가까운 주제라면 더하지 말고, 지금 관심사에 낱말만 더하는 편이 나아요.", "If it is close to what you have, just add words to your present interests instead."))],
             main: [NEXT, () => { for (const x of [now, a.adding]) x.name = PD.cleanName(x.name); keep(); go("topic-who"); }] };
  },
  "topic-who": () => whoPicks(() => go("ask"), () => go("topic-words")),
  "topic-words": () => pickWords(a.adding, crumbs([a.adding.name], 0), () => go("topic-people")),
  "topic-people": () => pickPeople(a.adding, crumbs([a.adding.name], 0), (box) => saveInterests(box, (text) => (PD.hasTheme(text, a.adding.name) ? text : PD.addTheme(text, { ...a.adding, first: a.adding.now.name }))), [say("없어요, 저장하기", "None, save"), SAVE]),

  "topic-names"() {
    const rows = PD.readInterests(a.have.file).themes.map((name) => ({ name, to: name, off: false })), left = () => rows.filter((r) => !r.off).map((r) => PD.cleanName(r.to));
    const check = () => {
      const gone = rows.filter((r) => r.off).map((r) => r.name), bad = PD.wrongName(left());
      $("main").disabled = Boolean(bad) || !left().length || !rows.some((r) => r.off || PD.cleanName(r.to) !== r.name); $("main").textContent = gone.length ? say("빼고 저장하기", "Remove and save") : SAVE;
      if (!left().length) tell("warn", say("주제가 하나는 있어야 해요.", "Keep at least one topic."));
      else if (gone.length && (!bad || bad.why === "empty")) tell("warn", say(`${gone.join(", ")}: 적어 둔 낱말과 연구자도 함께 사라져요.`, `${gone.join(", ")}: the words and researchers in it go, too.`));
      else sayName(bad, left());
    };
    const list = h("ul", { className: "entries names" }, rows.map((r) => {
      const box = h("input", { type: "text", value: r.name, maxLength: 40, autocomplete: "off", spellcheck: false, ariaLabel: say(`${r.name} 의 새 이름`, `New name for ${r.name}`), oninput: () => { r.to = box.value; check(); }, onkeydown: enter });
      const b = h("button", { type: "button", onclick: () => { r.off = li.classList.toggle("off"); box.disabled = r.off; label(); check(); } }), li = h("li", {}, box, b);
      const label = () => { b.textContent = r.off ? say("되돌리기", "Undo") : "×"; b.ariaLabel = r.off ? say(`${r.name} 되돌리기`, `Keep ${r.name}`) : say(`${r.name} 빼기`, `Remove ${r.name}`); };
      label();
      return li;
    }));
    const change = (text) => (String(PD.readInterests(text).themes) === String(left()) ? text : PD.changeThemes(text, Object.fromEntries(rows.map((r) => [r.name, r.off ? null : PD.cleanName(r.to)]))));      // 저장된 줄 모르고 다시 하면 그대로 둔다
    return { part: 0, title: say("주제 이름을 바꾸거나 빼요", "Rename or remove topics"), note: say("이름을 눌러 고치세요. 뺄 주제는 × 를 누르세요.", "Click a name to change it. Press × to remove a topic."), body: [list, notice()], ready: check, main: [SAVE, () => saveInterests(list, change)] };
  },

  theme: () => ({
    part: 0, title: say("어느 주제를 바꿀까요?", "Which topic do you want to change?"),
    body: [h("div", { className: "choices" }, PD.listsOf(a.have.file).map((r) => choice(r.name || say("모든 주제에 함께", "All topics together"), amount({ keywords: r.keywords.length, authors: r.authors.length }), () => { a.theme = r.name; keep(); go("lines"); })))],
  }),

  lines() {
    const { kind, theme } = a, people = kind === "authors", have = PD.listsOf(a.have.file).find((r) => r.name === theme)?.[kind] || [], change = (text) => PD.changeList(text, theme, kind, list.add, list.drop);
    const changed = () => {
      const empty = PD.readInterests(a.have.file).ok && !PD.readInterests(change(a.have.file)).ok;
      if (empty) tell("warn", say("낱말이나 연구자가 하나는 있어야 논문을 찾아요.", "It needs at least one word or researcher to look for."));
      else judge(list.add, list.typing());
      $("main").disabled = empty || !(list.add.length || list.drop.length || list.typing());
    };
    const list = entries(have, { placeholder: people ? "Richard Youle" : "mitophagy", label: people ? say("연구자", "Researchers") : say("찾을 낱말", "Search words"), changed, counted: !people });
    return { part: 0, crumbs: theme && crumbs([theme], 0), title: people ? say("연구자를 더하고 빼요", "Add and remove researchers") : say("낱말을 더하고 빼요", "Add and remove words"), ready: changed, body: [notice(), list.box],
             note: people ? say("영어 이름을 적고 Enter. 뺄 분은 × 를 누르세요.", "Type a name and press Enter. Press × to remove one.") : say("영어 낱말을 적고 Enter. 뺄 것은 × 를 누르세요.", "Type a word and press Enter. Press × to remove one."),
             main: [SAVE, () => { list.take(); if (!$("main").disabled) saveInterests(list.box, change); }] };
  },

  wish() {
    const box = h("textarea", { className: "field", value: a.wish || "", maxLength: 600, "data-first": "", ariaLabel: say("바꾸고 싶은 것", "What to change"), onkeydown: enter,
      placeholder: say("예) 알츠하이머병도 찾아 줘. 암 논문은 빼 줘", "e.g. Also look for Alzheimer's disease. Leave out cancer papers"), oninput: () => { a.wish = box.value; keep(); ready(); } }), ready = () => { $("main").disabled = !box.value.trim(); };
    return { part: 0, title: say("무엇을 바꾸고 싶으세요?", "What do you want to change?"), note: say("말하듯이 적으면 돼요. 지금 관심사는 제가 함께 넣을게요.", "Just say it in your own words. The guide adds your current interests."), body: [box], ready, main: [NEXT, () => go("ask")] };
  },

  address() {
    const list = () => box.value.split(/[,，;\s]+/).filter(Boolean), ready = () => { $("main").disabled = !list().length || !list().every((x) => MAIL.test(x)); }, keepIt = () => { a.to = list().join(", "); keep(); };
    const box = h("input", { className: "field", type: "text", inputMode: "email", autocomplete: "email", spellcheck: false, placeholder: "name@example.com", "data-first": "", ariaLabel: say("받을 메일 주소", "Your mail address"), onkeydown: enter, oninput: ready });
    const save = () => { keepIt(); saving(box, SAVE, () => PD.patiently(() => PD.putSecrets(PD.github(secret.key), a.repo.full, { DIGEST_TO: a.to }), 3, nap, ["offline", "busy", "other"]), () => ["good", say("저장했어요. 다음 메일부터 새 주소로 와요.", "Saved. The next mail goes to the new address.")], () => go("address-test"), () => go("address-1")); };
    return { part: 3, title: say("어디로 받을까요?", "Where should the mail go?"), note: say("지금 주소는 잠겨 있어서 보여 드릴 수 없어요. 새로 적어 주세요.", "Your current address is locked, so the guide cannot show it. Type the new one."), ready,
             body: [box, notice(), small(say("여러 곳이면 쉼표로 나눠 적으세요.", "Separate several addresses with commas."))], main: able() ? [SAVE, save] : [NEXT, () => { keepIt(); go("address-1"); }] };
  },

  "address-1": () => doing({
    part: 3, title: say("받는 주소를 바꿔 넣어요", "Put in the new address"), scene: "update", url: page("/settings/secrets/actions"), open: COPY_OPEN, text: () => a.to, done: say("바꿨어요", "I changed it"),
    then: () => { closeSide(); a.touched = true; keep(); go("settings"); }, extra: [asked()],
  }),

  "address-test"() {
    const send = async () => {
      list.inert = true; tell("wait", say("시험 메일을 부탁하고 있어요", "Asking for a test mail"));
      try { await PD.patiently(() => PD.startRun(PD.github(secret.key), a.repo, TEST, nap), 3, nap); } catch (e) { if (a.step === "address-test") { list.inert = false; tell("bad", (TROUBLE[e.code] || TROUBLE.busy)[0]); } return; }
      if (a.step !== "address-test") return;
      $("screen").querySelector(".body").classList.add("ok");
      tell("good", say("보냈어요. 몇 분 안에 와요. 오지 않으면 주소를 다시 적어 주세요.", "It is on its way and arrives in a few minutes. If it does not, type the address again.")); main(NEXT, () => go("settings"));
    };
    const list = h("div", { className: "choices" }, choice(say("네, 보내 주세요", "Yes, please"), "", send), choice(say("괜찮아요", "No, thanks"), "", () => go("settings")));
    return { part: 3, title: say("시험 메일을 보내 볼까요?", "Shall I send a test mail?"), note: say("새 주소로 잘 오는지 볼 수 있어요.", "It shows whether the new address works."), body: [notice(), list] };
  },

  moved() {
    const [alarm, ai] = ["alarm", "ai"].map((x) => a.move.includes(x));
    return { part: 4, title: alarm && ai ? say("알람이나 AI 요약도 쓰나요?", "Do you use the alarm or AI summaries?") : alarm ? say("알람도 쓰나요?", "Do you use the alarm?") : say("AI 요약도 쓰나요?", "Do you use AI summaries?"),
             note: say("쓰고 있으면 그 시각도 함께 옮겨야 메일이 제때 와요.", "If so, their times have to move, too. Otherwise the mail is late."),
             body: [h("div", { className: "choices" }, alarm && choice(say("알람을 옮길래요", "Move the alarm"), say(`${at(15)} 무렵에 울리게`, `It should ring around ${at(15)}`), () => go("moved-alarm")),
               ai && choice(say("AI 예약 작업을 옮길래요", "Move the scheduled AI task"), say("메일보다 먼저 끝나게", "It should finish before the mail"), () => go("moved-ai")), choice(alarm && ai ? say("둘 다 쓰지 않아요", "Neither") : say("쓰지 않아요", "No"), "", () => go("settings")))] };
  },

  "moved-alarm"() {
    const { MORNING_HOUR: hour, MORNING_MINUTE: minute } = PD.ring(a.time);
    return doing({ part: 4, title: say("알람의 시각을 옮겨요", "Move the alarm"), note: say(`${at(15)} 무렵에 울리면 ${at()}에 맞춰 와요.`, `If it rings around ${at(15)}, the mail comes at ${at()}.`), url: "https://script.google.com/home", open: say("Google 창 열기", "Open Google"), scene: "move", fill: { hour, minute, both: !a.was.endsWith(":00") },
      done: say("실행을 눌렀어요", "I pressed Run"), then: () => { closeSide(); a.alarm = "set"; step("alarm"); }, extra: [more(say("초인종을 달았어요", "I have the doorbell"), say("같은 숫자를 바꾸고, 실행할 함수로 setup 을 고른 다음 ▷ 실행을 누르세요.", "Change the same number, pick setup as the function to run, then press ▷ Run.")), later1(), asked()] });
  },

  "moved-ai"() {
    const early = AHEAD[a.ai];
    if (!early) return { part: 5, title: say("어느 AI 를 쓰나요?", "Which AI do you use?"), body: [h("div", { className: "choices" }, Object.entries(AIS).map(([id, [name]]) => choice(name, "", () => { a.ai = id; keep(); show(); })), choice(say("채팅에 직접 올려요", "I upload the file to a chat"), say("옮길 것이 없어요", "Nothing to move"), () => step("ai")))] };
    const [name] = AIS[a.ai], { half, time } = PD.clock(a.time, early), places = { claude: "https://claude.ai/code/routines", gemini: "https://antigravity.google.com", chatgpt: "https://chatgpt.com" };
    const find = { claude: say(`{${MADE}} 작업 열기`, `Open the task {${MADE}}`), gemini: say("{Automations} 에서 논문 요약 작업 열기", "Open the summary task under {Automations}"), chatgpt: say("왼쪽 {Scheduled} 에서 논문 요약 작업 열기", "Open the summary task under {Scheduled} on the left") };
    return doing({ part: 5, title: say(`${name} 의 예약 시각을 옮겨요`, `Move the task in ${name}`), note: say("메일보다 조금 먼저 끝나야 요약이 실려요.", "It has to finish a little before the mail."), url: places[a.ai], open: say(`${name} 창 열기`, `Open ${name}`),
      items: [find[a.ai], say(`시각을 ${half} {${time}} 로 바꾸기`, `Change the time to {${time}} ${half}`), say("저장하기", "Save it")], done: say("옮겼어요", "I moved it"), then: () => { closeSide(); step("ai"); }, extra: [later1(), asked()] });
  },

  changed: () => ({
    part: 6, title: say("다 바꿨어요!", "All changed!"), note: say("다음 메일부터 바뀐 대로 와요. 열어 둔 창은 모두 닫아도 돼요.", "Your next mail follows the new settings. You can close all windows."),
    body: [h("div", { className: "links" }, link(say("더 바꾸기", "Change something else"), () => go("settings")), forget()), made()], main: CLOSE(),
  }),
};

/** 직접 적는 화면들. 주제가 여럿이면 주제마다 한 번씩: keywords, authors, keywords-1, authors-1, … 위에는 주제들의 이름과 지금 적는 것이 보인다. */
for (let n = 0; n < MOST_TOPICS; n++) {
  const nth = (kind, n) => (n ? `${kind}-${n}` : kind), topic = () => (a.many ? a.themes[n] || a.themes[0] : a), top = () => a.many && crumbs(topicNames(), n);
  screens[nth("keywords", n)] = () => pickWords(topic(), top(), () => go(nth("authors", n)));
  screens[nth("authors", n)] = () => pickPeople(topic(), top(), () => go(a.many && n + 1 < a.themes.length ? nth("keywords", n + 1) : "account"));
}

/* ---------------------------------------------------------------- 설정 바꾸기에서 쓰는 것 */

const CLOSE = () => (float ? [say("안내 닫기", "Close the guide"), () => float.close()] : [""]);
const forget = () => a.keyed && away(say("쓴 열쇠 지금 지우기 (두면 하루 뒤 사라져요)", "Delete the setup key (it expires in a day)"), TOKENS);
const stopping = () => a.repo?.full && away(say("잠시 멈추거나 그만두기", "Pause or stop"), page(`/blob/main/${GUIDE}`) + say("#멈추기와-그만두기", "#pause-or-stop"));
/** 맨 아래에 작게: 내 정보를 누가 볼 수 있는지, 버전(마지막으로 고친 날)과 제작자 연락처. 메일 맨 아래에도 같은 말이 있다 (render.py).
    맞는 말만 하도록, 보일 때마다 저장소가 정말 비공개인지 남처럼 열어 보고 공개되어 있으면 바꿔 적는다. */
function made() {
  const foot = h("div", { className: "foot" }), full = a.repo?.full;
  const tell = () => foot.replaceChildren(a.repo?.open ? small(say("이 저장소는 공개되어 있어, 누구나 내 관심사를 볼 수 있어요. ", "This repository is public, so anyone can see your interests. "), away(say("비공개로 바꾸기", "Make it private"), mine("/settings")))
    : small(say("제작자도, 다른 사람도 내 정보와 연구 내용을 볼 수 없어요. ", "Neither the developer nor anyone else can see your information or your research. "), explain(say("왜 그런지 보기", "See why"), "mine")), drawn(PD.made(TEXT)));
  tell();
  if (full) PD.isOpen(full).then((open) => { if (open !== null && open !== a.repo?.open && a.repo?.full === full) { a.repo.open = open; keep(); tell(); } });
  return foot;
}
/** 첫 메일을 보내는 화면: 열쇠로 대신, 아니면 직접. */
const begins = () => (a.byHand ? "hand-0" : "install");
/** 고른 것(a.want)으로 간다. 그 전에 빠진 것이 있으면 먼저: 저장할 길(열쇠, 아니면 직접), 저장소 이름, 지금 받는 시각. */
function onward() {
  const extra = /^(alarm|ai)/.test(a.want), ready = extra ? a.want !== "ai" || a.repo : able() || (a.byHand && a.repo);
  keep(); go(!ready ? (extra || a.byHand ? "user" : "key") : extra && !known() ? "when" : a.want);
}

/** 저장소의 설정 파일을 change(글) 로 고쳐 적는다. 이미 그대로면 아무것도 하지 않는다. → 적을 자리가 있었는지 */
const saveConfig = (change, note) => PD.patiently(async () => {
  const call = PD.github(secret.key), repo = a.repo.full, old = await PD.readFile(call, repo, "config.toml"), text = old && change(old.text);
  if (text && text !== old.text) await PD.writeFile(call, repo, "config.toml", text, old.sha, note);
  if (text && a.have) { Object.assign(a.have, { time: PD.readTime(text), most: PD.readMost(text) }); keep(); }
  return Boolean(text);
}, 3, nap, ["offline", "busy", "other"]);                          // other: 그사이 다른 커밋이 끼어들었으면 새로 읽어 다시
const saveMost = (most) => saveConfig((text) => PD.setMost(text, most), say("최대 논문 수 정하기 (설치 페이지)", "Set the most papers per mail (setup page)"));
const saveTime = () => saveConfig((text) => PD.setTime(text, a.time), say("받는 시각 정하기 (설치 페이지)", "Set the mail time (setup page)"));
/** 관심사 파일을 change(글) 로 고쳐 저장한다. 그사이 메일로 고쳤을 수 있어 저장하기 바로 전에 다시 읽는다. */
const saveInterests = (box, change) => saving(box, SAVE, () => PD.patiently(async () => {
  const call = PD.github(secret.key), repo = a.repo.full, old = await PD.readFile(call, repo, FILE), text = change(old?.text || "");
  if (text !== old?.text) await PD.writeFile(call, repo, FILE, text, old?.sha, say("관심사 고치기 (설치 페이지)", "Change my interests (setup page)"));
  Object.assign(a.have, { file: text, counts: PD.readInterests(text).counts }); keep();
}, 3, nap, ["offline", "busy", "other"]), () => ["good", say(`저장했어요. 이제 ${amount(a.have.counts)}이에요. `, `Saved. You now have ${amount(a.have.counts)}. `), a.have.counts.themes > 1 ? say("다음 메일부터 주제마다 따로 와요.", "From the next mail on, each topic gets its own.") : say("다음에 논문을 찾을 때부터 그대로 찾아요.", "The next search uses them.")], () => go("settings"), () => { a.byHand = true; keep(); go("interests"); });

/** 설정 파일의 시각을 GitHub 화면에서 직접 바꾸는 장면. */
const timeByHand = () => ({ part: 3, title: say("설정 파일의 시각을 바꿔요", "Change the time in the settings file"), scene: "time", url: page("/edit/main/config.toml"), open: say("GitHub 창 열기", "Open GitHub") });
/** 받는 시각을 바꾼 뒤. 알람은 언제나, AI 예약은 앞당겼거나 다섯 시간 넘게 미뤘을 때 함께 옮겨야 제때 온다 (논문은 받는 시각 10시간 전부터 모은다. run.py 의 COLLECT_LEAD). 쓰지 않는다고 한 것은 묻지 않는다. */
function moveOn(old) {
  const minutes = (time) => { const [hour, minute] = time.split(":").map(Number); return hour * 60 + minute; }, later = old ? minutes(a.time) - minutes(old) : -1, uses = (it, sure) => (a.only ? it !== "no" : sure);
  a.move = later === 0 ? [] : [uses(a.alarm, a.alarm === "set") && "alarm", (later < 0 || later > 300) && uses(a.ai, Boolean(AIS[a.ai])) && "ai"].filter(Boolean);
  a.was = old || BLANK.time;
  if (a.have) a.have.time = a.time;
  a.timed = true; step("");
}
/** what 을 옮겼으면 다음 것으로. 바꾸러만 온 사람에게는 쓰는지부터 묻는다. */
function step(what) { a.move = a.move.filter((x) => x !== what); keep(); go(!a.move.length ? "settings" : a.only ? "moved" : `moved-${a.move[0]}`); }
const later1 = () => link(say("나중에 할래요", "I will do it later"), () => { closeSide(); go("settings"); });

/* ---------------------------------------------------------------- 최대 논문 수 고르기 (a.most: 메일마다 1~100, 0 은 제한 없음) */

/** 메일마다: [config.toml 의 칸, 이름, 이름 아래에 적을 것] */
const MAILS = [["daily", say("일일", "Daily"), say("매일 · ", "")], ["weekly", say("주간", "Weekly"), say("월요일 · ", "")], ["monthly", say("월간", "Monthly"), say("매달 1일 · ", "")], ["quarterly", say("분기", "Quarterly"), say("석 달마다 · ", "")],
  ["halfyearly", say("반기", "Half-yearly"), say("반년마다 · ", "")], ["yearly", say("연간", "Yearly"), say("해마다 · ", "")]];
const limited = () => Boolean(a.most) && Object.values(a.most).some(Boolean);
const able = () => Boolean(secret.key) && !a.byHand;              // 열쇠로 대신 저장할 수 있는지. 새로 고쳐 열쇠가 사라졌으면 직접 바꾼다
const mostOf = (most) => MAILS.filter(([id]) => most[id]).map(([id, name]) => say(`${name} ${most[id]}편`, `${name.toLowerCase()} ${most[id]}`)).join(", ");
const mostText = () => { const list = mostOf(a.most); return !list ? say("다음 메일부터 논문이 모두 와요.", "From the next mail on, all papers come.") : say(`다음 메일부터 ${list}까지 실려요.`, `From the next mail on, at most: ${list}.`); };

/** 한 줄: 스위치, 이름, 숫자(− 와 + 로도, 직접 적어서도). 끄면 숫자 자리에 '제한 없음'이 놓이고 다른 것은 움직이지 않는다. */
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
      tell("good", say(`알람이 GitHub 를 깨웠어요! 이제 ${at()}에 와요.`, `The alarm woke GitHub! From now on the mail comes at ${at()}.`)); main(NEXT, () => go(rest())); $("main").focus();
      return;
    }
  };
  return { ...s, ready: () => { s.ready?.(); listen(); } };
}

/* ---------------------------------------------------------------- 차례대로 하는 화면들: AI 마다, 그리고 열쇠 없이 직접 할 때 */

const PICK = say("{Only select repositories} 에서 {PaperDigest} 고르기", "{Only select repositories}, then {PaperDigest}");
const COPY_OPEN = say("복사하고 열기", "Copy and open"), NOTHING = say("'할 일이 없었다'고 나오면 잘 된 거예요.", "If it says there was nothing to do, it works.");
const MADE = say("논문 요약", "Paper summaries");
/** 저장소의 안내(README)에 적힌 시각(written)을 고른 시각에 맞춘 것으로 바꾼 글. early 는 메일보다 몇 분 먼저인지. */
const timed = (text, written, early) => text.replace(written, at(early).replace(/\u00a0/g, " "));
const LESSONS = {
  claude: () => [
    { title: say("Claude 에 GitHub 를 이어요", "Connect GitHub to Claude"), url: "https://claude.ai/code", open: say("Claude 창 열기", "Open Claude"), items: [say("로그인하기", "Sign in"), say("GitHub 연결이 나오면 {Authorize}", "When it asks about GitHub: {Authorize}")],
      extra: [more(say("Team 요금제예요", "I am on a Team plan"), say("조직 관리자가 GitHub 커넥터와 Scheduled tasks 를 켜 두어야 해요.", "Your organization owner has to turn on the GitHub connector and Scheduled tasks."))] },
    { title: say("Claude 가 저장소를 보게 해요", "Let Claude see the repository"), url: "https://github.com/apps/claude/installations/new", open: say("설치 창 열기", "Open the install page"), items: [say("내 계정 고르기", "Pick your account"), PICK, say("{!Install} 누르기", "Press {!Install}")] },
    { title: say("날마다 할 일을 맡겨요", "Give it the daily task"), url: "https://claude.ai/code/routines", open: COPY_OPEN, text: () => TEXT.claude, items: [say("{New task}, 그리고 {Set up manually}", "{New task}, then {Set up manually}"), say(`이름에 ${MADE}`, `Name it ${MADE}`), say("지시문 칸에 {Ctrl+V}", "{Ctrl+V} in the instructions box"), say("그 칸의 모델은 {Opus 5}", "Set the model in that box to {Opus 5}")],
      extra: [more(say("왜 Opus 5 예요?", "Why Opus 5?"), say("더 새로운 Opus 는 안전장치가 생명과학 논문의 요약을 멈출 때가 있어요.", "The newer Opus models have a safety filter that sometimes stops the summary of a life-science paper."))] },
    { title: say("시간과 저장소를 골라요", "Pick the time and the repository"), note: say("같은 창에서 이어서 해요.", "Stay in the same window."), items: [say(`{Daily}, ${PD.clock(a.time, AHEAD.claude).half} {${PD.clock(a.time, AHEAD.claude).time}}`, `{Daily} at {${PD.clock(a.time, AHEAD.claude).time}} ${PD.clock(a.time, AHEAD.claude).half}`), say("{Repository} 는 {PaperDigest}", "{Repository}: {PaperDigest}"), say("{Advanced settings} 에서 {Connectors} 모두 빼기", "{Advanced settings}: remove all {Connectors}"), say("{Create} 누르기", "Press {Create}")] },
    { title: say("한 번 돌려 봐요", "Try it once"), note: NOTHING, items: [say("만든 작업에서 {Run now}", "{Run now} on the new task"), say("{History} 에서 끝나는지 보기", "See it finish in {History}")] },
  ],
  gemini: () => [
    { title: say("Antigravity 에 로그인해요", "Sign in to Antigravity"), note: say("Gemini 가 저장소에서 일하게 해 주는 Google 서비스예요.", "The Google service that lets Gemini work in your repository."), url: "https://antigravity.google.com", open: say("Antigravity 창 열기", "Open Antigravity"), items: [say("Gemini 를 구독하는 개인 계정으로 로그인", "Sign in with the personal account that has Gemini")] },
    { title: say("내 저장소를 이어요", "Connect your repository"), note: say("같은 창에서 이어서 해요.", "Stay in the same window."), items: [say("{Projects} 옆 새 프로젝트 버튼", "The new project button next to {Projects}"), say("{Add Resource}, {GitHub}, {Connect GitHub}", "{Add Resource}, {GitHub}, {Connect GitHub}"), say("{PaperDigest} 하나만 고르고 {Next}", "Pick only {PaperDigest}, then {Next}"), say(`이름에 ${MADE}, 그리고 {Create}`, `Name it ${MADE}, then {Create}`)] },
    { title: say("올릴 수 있는지 먼저 봐요", "Check that it can upload"), text: () => TEXT.gemini_try, items: [say("새 대화에 {Ctrl+V}, 보내기", "{Ctrl+V} in a new chat, then send"), say("됐다고 하면 다음으로", "When it says it worked, go on")] },
    { title: say("날마다 할 일을 맡겨요", "Give it the daily task"), text: () => timed(TEXT.gemini, say("오전 6시 10분", "6:10 AM"), AHEAD.gemini), items: [say("{Automations} 에서 {Create with Prompt}", "{Create with Prompt} under {Automations}"), say("{Ctrl+V} 로 붙여 넣어 만들기", "Paste with {Ctrl+V} and create it")] },
    { title: say("켜고 한 번 돌려 봐요", "Turn it on and try it once"), note: NOTHING, items: [say("{Paused} 에 있는 작업 켜기", "Turn on the task under {Paused}"), say("{Run Now} 누르기", "Press {Run Now}")] },
  ],
  chatgpt: () => [
    { title: say("ChatGPT 에 GitHub 를 이어요", "Connect GitHub to ChatGPT"), url: "https://chatgpt.com", open: say("ChatGPT 창 열기", "Open ChatGPT"), items: [say("{Settings}, {Plugins} (또는 {Apps}), {GitHub}", "{Settings}, {Plugins} (or {Apps}), {GitHub}"), PICK] },
    { title: say("요청문을 보내요", "Send the request"), url: "https://chatgpt.com", open: COPY_OPEN, text: () => TEXT.chatgpt.replace(/github\.com\/[^/\s]+\/PaperDigest/, `github.com/${a.repo?.full || "PaperDigest"}`), note: say("GitHub 를 이은 지 5분쯤 지나서 하세요.", "Wait about 5 minutes after connecting GitHub."),
      items: [say("새 채팅에 {Ctrl+V}, 보내기", "{Ctrl+V} in a new chat, then send"), say("파일을 저장해도 되는지 물으면 허락하기", "If it asks to save a file, allow it")] },
    { title: say("매일 하게 해요", "Make it daily"), text: () => timed(say("이걸 매일 오전 6시 30분에 해 줘", "Do this every day at 6:30 AM"), say("오전 6시 30분", "6:30 AM"), AHEAD.chatgpt), items: [say("같은 채팅에 {Ctrl+V}, 보내기", "{Ctrl+V} in the same chat, then send"), say("왼쪽 {Scheduled} 에 생겼는지 보기", "See it under {Scheduled} on the left")] },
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
      a.time !== BLANK.time && { ...timeByHand(), part: 1 },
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

/* ---------------------------------------------------------------- 열쇠로 대신 하는 일: 관심사와 받는 시각 저장 → 비밀값 → 첫 메일 */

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
    await saveTime();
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
  search: [say("논문 검색 서버가 잠시 쉬고 있어요. 설정은 다 됐고, 서버가 돌아오면 다음 메일로 와요.", "The paper search server is taking a break. Everything is set, and the next mail comes once it is back."), NEXT, () => go(rest())],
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
  const names = [say("관심사와 받는 시각 저장", "Save the interests and the time"), say("메일 주소와 비밀번호 잠가 넣기", "Lock in the addresses and password"), say("논문 찾아 첫 메일 보내기", "Find papers and send the first mail")];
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

window.addEventListener("beforeunload", (e) => { if (job.state === "busy" || (float && !/^(done|changed)$/.test(a.step))) e.preventDefault(); });      // 이 탭을 닫으면 띄운 안내도 닫힌다
document.addEventListener("paste", onPaste);
$("back").addEventListener("click", () => history.back());
$("float").addEventListener("click", popOut);
$("home").addEventListener("click", () => float?.close());
$("guide").querySelector("header").append(PD.map.mini(() => pop("sheet whole", h("div", { className: "page" }, PD.map.whole()), say("닫기", "Close"))));
$("stage").prepend(PD.map.big());
const asks = location.hash === "#privacy" && a.step === "start";     // 메일 맨 아래의 '왜 그런지 보기'
const [, wanted, , named] = /^#(alarm|settings)(\/([\w.-]+\/[\w.-]+))?$/.exec(location.hash) || [];
if (wanted && a.only !== wanted) visit(wanted, named);            // 이미 설정을 마친 사람이 오는 주소: #alarm, #settings, #settings/아이디/저장소 (# 뒤는 어디에도 보내지지 않는다)
go(framed ? "start" : a.step, { replace: true });
if (asks) $("privacy").scrollIntoView();
})();
