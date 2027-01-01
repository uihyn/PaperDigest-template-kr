/* 설치 페이지에서 화면과 상관없는 일: 관심사 파일 만들기와 읽기, 비밀값 잠그기, GitHub 에 부탁하기.
   브라우저와 node(tests/test_setup_page.py) 양쪽에서 돈다.
   GitHub 열쇠와 앱 비밀번호는 인자로 지나가기만 한다. 저장하거나 오류 글에 담지 않는다. */
(function (root) {
"use strict";
const PD = root.PD = root.PD || {};
const WORKFLOW = "paper-digest.yml", REPO = "PaperDigest", DATA = "data";
PD.english = root.document?.documentElement.lang === "en";     // 껍데기(index.html)의 lang 이 정한다
const say = PD.say = (korean, english) => (PD.english ? english : korean);

/* ---------------------------------------------------------------- 관심사 파일 (paperdigest/interests.py 와 같은 규칙) */

const SECTIONS = {
  summary: ["연구요약", "요약", "연구소개", "소개", "내연구", "researchsummary", "summary", "myresearch"],
  topics: ["연구주제", "주제", "관심주제", "researchtopics", "topics"],
  claims: ["연구주장", "주장", "가설", "주장가설", "연구가설", "researchclaims", "claims", "hypotheses", "claimshypotheses"],
  keywords: ["키워드", "검색어", "keywords", "keyword", "주제어묶음", "묶음", "keywordgroups"],
  authors: ["주목저자", "저자", "관심저자", "authorstofollow", "authors", "notedauthors"],
  exclude: ["제외어", "제외", "제외키워드", "exclude", "wordstoexclude", "excludedwords"],
  mails: ["받을메일", "메일", "mails", "mailstoget"],
};
const BULLET = /^(?:[-*+•·]|\d{1,3}[.)])\s+/, EMPTY_BULLET = /^(?:[-*+•·]|\d{1,3}[.)])$/;
const HEADING = /^##(?!#)\s*(.+?)\s*#*$/, THEME = /^#\s*(?:테마|theme)\s*[:：]\s*(.+?)\s*#*$/i;
const CONDITION = /[(（]\s*(함께|with|예외|except|unless)\s*[:：]\s*[^()（）]*[)）]\s*$/i;

/** 띄어쓰기와 기호, 대소문자를 뺀 이름. 제목과 테마 이름은 이것이 같으면 같은 것으로 본다. */
const norm = (s) => s.normalize("NFKC").toLowerCase().replace(/[\s·・/()[\]{}:：'"`.,-]+/g, "");
const sectionOf = (title) => Object.keys(SECTIONS).find((kind) => SECTIONS[kind].includes(norm(title))) || null;
const nameIn = (theme) => theme[1].trim().replace(/^[`'"]+|[`'"]+$/g, "");      // THEME 에 맞은 줄에 적힌 이름

/** 프로그램이 읽지 못하고 멈출 줄인지. */
function broken(kind, item) {
  const m = CONDITION.exec(item), cond = m && (/^(함께|with)$/i.test(m[1]) ? "with" : "unless");
  const rest = (m ? item.slice(0, m.index) : item).trim();
  if (kind === "keywords") return cond === "unless" || !rest.replace(/^[^:：]+[:：]/, "").replace(/[,，;；\s]/g, "");
  if (kind === "authors") return cond === "unless" || !/[A-Za-zÀ-ÿ]/.test(rest);
  return kind === "exclude" && cond === "with";
}

/** 관심사 글을 읽는다. 키워드나 저자가 테마마다 하나는 있어야 프로그램이 논문을 찾을 수 있다 (ok). */
PD.readInterests = function (text) {
  const all = { name: "", summary: "", topics: [], claims: [], keywords: [], authors: [], exclude: [], mails: [] }, themes = [];
  let now = all, kind = null;
  const lines = text.replace(/<!--[^]*?-->/g, (s) => s.replace(/[^\n]/g, "")).split(/\r?\n/);
  for (const line of lines.map((s) => s.trim())) {
    if (!line || line.startsWith(">") || /^[-*_]{3,}$/.test(line) || EMPTY_BULLET.test(line)) continue;
    const theme = THEME.exec(line), head = HEADING.exec(line);
    if (theme) themes.push(now = { name: nameIn(theme), summary: "", topics: [], claims: [], keywords: [], authors: [], exclude: [], mails: [] });
    if (/^#(?!#)/.test(line)) kind = null;
    else if (head) kind = sectionOf(head[1]);
    else if (kind === "summary") now.summary = `${now.summary}\n${line}`.trim();
    else if (kind) now[kind].push(line.replace(BULLET, "").trim());
  }
  const parts = themes.length ? themes : [all], enough = (t) => [t, all].some((x) => x.keywords.length || x.authors.length);
  const sum = (kind) => parts.reduce((n, t) => n + t[kind].length, themes.length ? all[kind].length : 0);
  const blank = !themes.length && !all.summary && ["topics", "claims", "keywords", "authors", "exclude", "mails"].every((k) => !all[k].length);
  const bad = [all, ...themes].some((t) => ["keywords", "authors", "exclude"].some((k) => t[k].some((x) => broken(k, x))));
  const names = themes.map((t) => t.name);
  return { ...all, themes: names, counts: { themes: names.length, keywords: sum("keywords"), authors: sum("authors") }, blank,
           ok: !bad && parts.every(enough) && names.every(Boolean) && new Set(names.map(norm)).size === names.length };
};

/** AI 의 답에서 관심사 파일만 골라낸다. 앞뒤의 설명은 버리고, 프로그램이 읽지 못할 줄은 뺀다. */
PD.tidyAnswer = function (answer) {
  const known = (s) => /^\s*##\s/m.test(s) && s.split("\n").some((l) => { const m = HEADING.exec(l.trim()); return m && sectionOf(m[1]); });
  const boxes = [...answer.matchAll(/^[ \t]*(`{3,}|~{3,})[^\n]*\n([^]*?)^[ \t]*\1[ \t]*$/gm)].map((m) => m[2]).filter(known);
  let text = boxes.sort((a, b) => b.length - a.length)[0] || answer;
  const start = text.search(/^[ \t]*#{1,2}(?!#)[ \t]*\S/m);
  if (!known(text) || start < 0) return "";
  let kind = null;
  const lines = text.slice(start).split(/\r?\n/).map((l) => l.trim()).filter((line) => {
    const head = HEADING.exec(line);
    if (head) kind = sectionOf(head[1]);
    else if (/^#(?!#)/.test(line)) kind = null;
    else if (line && !line.startsWith(">") && kind && kind !== "summary") {        // 목록 칸에 섞인 말과 읽지 못할 줄
      if (!BULLET.test(line)) return EMPTY_BULLET.test(line);
      return !broken(kind, line.replace(BULLET, ""));
    }
    return true;
  });
  return lines.join("\n").replace(/\n{3,}/g, "\n\n").trim() + "\n";
};

/** 칩으로 받은 낱말 하나를 관심사 파일의 한 줄로. 파일에서 뜻이 있는 기호는 뺀다. */
PD.cleanTerm = (s) => s.replace(/[()（）:：;；,，<>`"“”]/g, " ").replace(/\s+/g, " ").replace(/^[-+•·#\s]+/, "").trim();

/** 내 연구를 적은 말에서 파일의 제목이나 목록으로 읽힐 줄머리를 뗀 것. */
const plain = (research) => research.split(/\n+/).map((s) => s.trim().replace(/^[#>*+-]+\s*/, "")).filter(Boolean).join("\n");
/** 연구를 따로 설명하지 않은 주제는 이름이라도 '연구 주제' 칸에 적는다. AI 가 그것을 기준으로 평가한다. */
const about = ({ name, research = "" }) => (plain(research) ? [] : [name]);

/** 빈 양식(form)에 답을 채운다. 양식의 설명은 나중에 고칠 때 쓰라고 그대로 둔다.
    연구 주제가 여럿이면(themes: [{ name, research, keywords, authors }]) 첫째는 양식에, 나머지는 그 아래에 테마로 하나씩 적는다. */
PD.fillForm = function (form, { research = "", topics = [], keywords = [], authors = [], themes = [] }) {
  if (themes.length > 1) return themes.slice(1).reduce((text, theme) => PD.addTheme(text, { first: themes[0].name, ...theme }), PD.fillForm(form, { ...themes[0], topics: about(themes[0]) }));
  const items = { topics, keywords, authors }, out = [];
  let kind = null, waiting = "";
  for (const line of form.split("\n")) {
    const head = HEADING.exec(line.trim());
    if (head) {
      if (waiting) out.push(waiting, "");
      kind = sectionOf(head[1]);
      waiting = kind === "summary" ? plain(research) : "";
    } else if (items[kind]?.length && EMPTY_BULLET.test(line.trim())) {
      out.push(...items[kind].map((x) => `- ${x}`));
      items[kind] = [];
      kind = "filled";
      continue;
    } else if (kind === "filled" && EMPTY_BULLET.test(line.trim())) continue;
    out.push(line);
  }
  return out.join("\n").replace(/\n{4,}/g, "\n\n\n");
};

/* ---------------------------------------------------------------- 저장해 둔 관심사에서 낱말과 연구자만 더하고 빼기 (paperdigest/edit.py 와 같은 규칙) */

/** 줄들을 영역(name '' 은 공통, 나머지는 테마)과 칸으로 나눈다: [{ name, start, end, parts: [{ kind, heading, end, items: [[줄 번호, 글]] }] }] */
function outline(lines) {
  let inside = false;
  const skip = lines.map((line) => {                              // <!-- 설명 --> 안
    const open = line.indexOf("<!--"), hidden = inside || open >= 0;
    if (open >= 0 && !line.includes("-->", open + 4)) inside = true; else if (inside && line.includes("-->")) inside = false;
    return hidden;
  });
  const heads = lines.flatMap((line, i) => { const m = !skip[i] && THEME.exec(line.trim()); return m ? [{ name: nameIn(m), start: i }] : []; });
  return [{ name: "", start: 0 }, ...heads].map((region, n, all) => {
    const end = all[n + 1]?.start ?? lines.length, tops = [], parts = [];
    for (let i = region.start; i < end; i++) if (!skip[i] && lines[i].trim().startsWith("#")) tops.push(i);
    tops.forEach((heading, k) => {
      const m = HEADING.exec(lines[heading].trim()), kind = m && sectionOf(m[1]), stop = tops[k + 1] ?? end, items = [];
      if (!kind) return;
      for (let i = heading + 1; i < stop; i++) {
        const s = lines[i].trim();
        if (!skip[i] && s && !s.startsWith(">") && !/^[-*_]{3,}$/.test(s) && !EMPTY_BULLET.test(s)) items.push([i, s.replace(BULLET, "").trim()]);
      }
      parts.push({ kind, heading, end: stop, items });
    });
    return { ...region, end, parts };
  });
}
const itemsOf = (region, kind) => region.parts.filter((p) => p.kind === kind).flatMap((p) => p.items);

/** 고칠 수 있는 곳들: [{ name, keywords: [줄], authors: [줄] }]. 테마가 없으면 하나, 있으면 테마마다 하나 (모든 테마에 쓰는 공통 칸은 적어 둔 것이 있을 때만). */
PD.listsOf = function (text) {
  const all = outline(text.split("\n")).map((r) => ({ name: r.name, keywords: itemsOf(r, "keywords").map((x) => x[1]), authors: itemsOf(r, "authors").map((x) => x[1]) }));
  return all.filter((r, n) => n || all.length === 1 || r.keywords.length || r.authors.length);
};

/** name 영역의 kind(keywords, authors) 칸에 add 의 줄들을 넣고 drop 의 줄들을 지운 글. 새 줄은 마지막 항목 다음에 넣고, 나머지는 그대로 둔다. */
PD.changeList = function (text, name, kind, add, drop) {
  const lines = text.replace(/\n$/, "").split("\n"), region = () => outline(lines).find((r) => r.name === name), same = (list, x) => list.some((y) => y.toLowerCase() === x.toLowerCase());
  if (!region()) return text;                                    // 그사이 사라진 테마
  const { start, end, parts } = region(), part = parts.find((p) => p.kind === kind), have = itemsOf(region(), kind).map((x) => x[1]);
  let block = add.filter((x) => !same(have, x)).map((x) => `- ${x}`), at = end;
  if (block.length && part) {
    at = part.heading + 1;
    if (part.items.length) at = part.items.at(-1)[0] + 1;
    else for (let i = at; i < part.end; i++) if (lines[i].trim() && !EMPTY_BULLET.test(lines[i].trim())) at = i + 1;       // 설명 줄 다음에
    if (lines[at]?.trim().startsWith("#")) block = [...block, ""];
  } else if (block.length) {                                     // 그 칸이 없으면 영역의 끝에 새로
    while (at > start && !lines[at - 1].trim()) at--;
    block = ["", `## ${kind === "keywords" ? say("키워드", "Keywords") : say("주목 저자", "Authors to follow")}`, ...block, ...(at < lines.length ? [""] : [])];
  }
  lines.splice(at, 0, ...block);
  for (const [i, item] of itemsOf(region(), kind).reverse()) if (same(drop, item) && !same(add, item)) lines.splice(i, 1);
  return lines.join("\n") + (text.endsWith("\n") ? "\n" : "");
};

/* ---------------------------------------------------------------- 연구 주제 여럿 ('# 테마: 이름' 줄로 나눈다. 테마마다 메일이 따로 온다) */

const EVERY = ["공통", "전체", "모두", "common", "all"];            // 메일로 고칠 때 '모든 테마'를 뜻하는 말이라 이름으로 쓰지 않는다 (edit.py 의 COMMON_WORDS)
const themeLine = (name) => say(`# 테마: ${name}`, `# Theme: ${name}`);
/** 이름 칸에 적은 글을 테마의 제목 줄에 쓸 수 있게 다듬은 것. */
PD.cleanName = (s) => s.replace(/[#<>`"“”]/g, " ").replace(/\s+/g, " ").trim().replace(/^'+|'+$/g, "");
/** 이름들 가운데 쓸 수 없는 첫째: { at: 몇 번째, why: "empty" 비었다, "same" 앞의 것과 겹친다, "all" EVERY 가운데 하나다 }. 없으면 null. */
PD.wrongName = function (names) {
  const why = names.map((name, n) => (!norm(name) ? "empty" : EVERY.includes(norm(name)) ? "all" : names.slice(0, n).some((x) => norm(x) === norm(name)) ? "same" : ""));
  const at = why.findIndex(Boolean);
  return at < 0 ? null : { at, why: why[at] };
};

PD.hasTheme = (text, name) => outline(text.split("\n")).slice(1).some((region) => norm(region.name) === norm(name));
/** 아직 나누지 않은 관심사에 붙일 만한 이름: 첫 키워드 줄의 이름표나 첫 낱말. */
PD.suggestName = function (text) {
  const line = (PD.listsOf(text).find((r) => r.keywords.length)?.keywords[0] || "").replace(CONDITION, ""), label = /^([^:：]+)[:：]\s*\S/.exec(line);
  return PD.cleanName((label ? label[1] : line).split(/[,，;；]/)[0]).slice(0, 40);
};
/** 새 주제를 맨 아래에 더한 글. 아직 나누지 않은 글이면 이제까지의 관심사는 first 라는 주제가 된다. */
PD.addTheme = function (text, { first, name, research = "", keywords = [], authors = [] }) {
  const lines = text.trimEnd().split("\n"), regions = outline(lines), items = (list) => (list.length ? list : [""]).map((x) => `- ${x}`).join("\n");
  if (regions.length === 1) lines.splice(regions[0].parts[0]?.heading ?? lines.length, 0, themeLine(first), "");      // 첫 칸 위에. 그 아래가 모두 first 의 것이 된다
  const parts = [[say("연구 요약", "Research summary"), plain(research)], [say("연구 주제", "Research topics"), items(about({ name, research }))], [say("키워드", "Keywords"), items(keywords)], [say("주목 저자", "Authors to follow"), items(authors)]];
  return [lines.join("\n").trimEnd(), themeLine(name), ...parts.filter(([, inside]) => inside).map(([title, inside]) => `## ${title}\n\n${inside}`)].join("\n\n") + "\n";
};

/** 주제의 이름을 바꾸거나 뺀 글. names 는 { 지금 이름: 새 이름, 뺄 것은 null }. 뺀 주제에 적은 것은 함께 사라진다. */
PD.changeThemes = function (text, names) {
  const lines = text.split("\n");
  for (const { name, start, end } of outline(lines).slice(1).reverse()) {
    if (names[name] === null) lines.splice(start, end - start); else if (names[name] && names[name] !== name) lines[start] = themeLine(names[name]);
  }
  return lines.join("\n").trimEnd() + "\n";
};

/* ---------------------------------------------------------------- 메일 받는 시각 (config.toml 의 send_time) */

const two = (n) => String(n).padStart(2, "0");
/** 시각 "07:00" 의 early 분 전: { at: "05:17", half: "오전", time: "5:17", words: "오전 5시 17분" } */
PD.clock = function (time, early = 0) {
  const [hour, minute] = time.split(":").map(Number), all = (hour * 60 + minute - early + 1440) % 1440, h = Math.floor(all / 60), m = all % 60, noon = h === 12 && !m;
  const half = h < 12 ? say("오전", "AM") : say("오후", "PM"), short = h % 12 || 12;
  return { at: `${two(h)}:${two(m)}`, half, time: `${short}:${two(m)}`,
           words: say(`${noon ? "낮" : half}\u00a0${short}시${m ? ` ${m}분` : ""}`, noon ? "noon" : `${short}${m ? `:${two(m)}` : ""}\u00a0${half}`) };
};

const SETTING = (name) => new RegExp(`^(\\s*${name}\\s*=\\s*)("[^"]*"|'[^']*'|[^\\s#]+)`);
/** 설정 글에서 name 값 하나. kind 는 [칸] 의 이름 ('' 은 맨 위). 없으면 null. */
function setting(text, kind, name) {
  let now = "";
  for (const line of text.split("\n")) {
    now = /^\s*\[\s*(\w+)\s*\]/.exec(line)?.[1] || now;
    const m = now === kind && SETTING(name).exec(line);
    if (m) return m[2].replace(/^["']|["']$/g, "");
  }
  return null;
}
/** 그 값만 바꾼 글. 옆의 설명은 그대로 두고, 줄이 없으면 그 칸의 첫 줄로 넣는다. */
function withSetting(text, kind, name, value) {
  const lines = text.split("\n"), top = (line) => /^\s*\[\s*(\w+)\s*\]/.exec(line)?.[1];
  let now = "", first = kind ? -1 : lines.findIndex((line) => line.trim() && !line.trim().startsWith("#"));
  for (let i = 0; i < lines.length; i++) {
    now = top(lines[i]) || now;
    if (now === kind && kind && first < 0) first = i + 1;
    if (now === kind && SETTING(name).test(lines[i])) { lines[i] = lines[i].replace(SETTING(name), (_, before) => `${before}"${value}"`); return lines.join("\n"); }
  }
  if (first < 0) return `${text.trimEnd()}\n\n${kind ? `[${kind}]\n` : ""}${name} = "${value}"\n`.replace(/^\n+/, "");
  lines.splice(first, 0, `${name} = "${value}"`);
  return lines.join("\n");
}

/** 지금 받는 시각 "HH:MM" (적혀 있지 않으면 프로그램의 기본값). */
PD.readTime = (text) => { const m = /^\s*(\d{1,2})[:시]\s*(\d{2})/.exec(setting(text, "", "send_time") || ""); return m ? `${two(+m[1])}:${m[2]}` : "07:00"; };
/** 받는 시각을 time("08:00") 으로 바꾼 설정 글. 정기 메일이 AI 를 기다리는 시각(wait_until)은 언제나 그보다 늦게 둔다 (예전 프로그램은 아니면 멈춘다). */
PD.setTime = function (text, time) {
  const next = withSetting(text, "", "send_time", time), hour = parseInt(time, 10), until = setting(text, "review", "wait_until"), wait = (value) => withSetting(next, "review", "wait_until", value);
  if (hour >= 18) return parseInt(until || "18", 10) <= hour ? wait(EVENING) : next;
  return until === EVENING ? wait("18:00") : next;                // 저녁으로 미뤄 두었던 것을 되돌린다
};
const EVENING = "23:00";

/* ---------------------------------------------------------------- 메일마다 한 통의 최대 논문 수 (config.toml 의 max_papers, paperdigest/config.py) */

PD.SUGGESTED = { daily: 15, weekly: 5, monthly: 10, quarterly: 10, halfyearly: 15, yearly: 20 };     // 정하려는 사람에게 권하는 수 (config.py 의 SUGGESTED 와 같음). 처음에는 0, 제한이 없다

/** 지금 정해 둔 수: { daily: 15, … } (0 은 제한 없음). 파일에 그 줄이 있는 메일만 담는다 (반기·연간이 생기기 전에 만든 저장소에는 넷뿐이다). 한 줄도 없으면 null. */
PD.readMost = function (text) {
  const all = Object.keys(PD.SUGGESTED).map((kind) => [kind, setting(text, kind, "max_papers")]).filter(([, n]) => n !== null);
  return all.length ? Object.fromEntries(all.map(([kind, n]) => [kind, parseInt(n, 10) || 0])) : null;
};

/** 설정 파일의 max_papers 를 most({ daily: 15, … }) 로 바꾼 글. 숫자만 바꾸고 옆의 설명은 제자리에 둔다. 파일에 없는 메일은 건너뛰고, 한 줄도 없으면 null. */
PD.setMost = function (text, most) {
  const left = new Set(Object.keys(most)), all = left.size;
  let kind = "";
  const lines = text.split("\n").map((line) => {
    kind = /^\s*\[\s*(\w+)\s*\]/.exec(line)?.[1] || kind;
    const m = left.has(kind) && /^(\s*max_papers\s*=\s*)("[^"]*"|[^\s#]+)(\s*)([^]*)$/.exec(line);
    if (!m) return line;
    left.delete(kind);
    const [, before, old, gap, note] = m, now = String(most[kind]);
    return before + now + (note ? " ".repeat(Math.max(1, old.length + gap.length - now.length)) + note : gap);
  });
  return left.size < all ? lines.join("\n") : null;
};

/* ---------------------------------------------------------------- 비밀값 잠그기 (libsodium 의 sealed box) */

const encode = (s) => new TextEncoder().encode(s), decode = (bytes) => new TextDecoder().decode(bytes);
const join = (a, b) => { const c = new Uint8Array(a.length + b.length); c.set(a); c.set(b, a.length); return c; };
PD.toBase64 = (bytes) => btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join(""));
PD.fromBase64 = (s) => Uint8Array.from(atob(s.replace(/\s/g, "")), (c) => c.charCodeAt(0));

const WORD = 0xffffffffffffffffn;
const IV = [0x6a09e667f3bcc908n, 0xbb67ae8584caa73bn, 0x3c6ef372fe94f82bn, 0xa54ff53a5f1d36f1n,
            0x510e527fade682d1n, 0x9b05688c2b3e6c1fn, 0x1f83d9abfb41bd6bn, 0x5be0cd19137e2179n];
const ORDER = ["0123456789abcdef", "ea489fd61c02b753", "b8c052fdae367194", "7931dcbe265a40f8", "905724afe1bc683d",
               "2c6a0b834d75fe19", "c51fed4a0763928b", "db7ec13950f4862a", "6fe9b308c2d714a5", "a2847615fb9e3cd0"];

/** BLAKE2b (RFC 7693, 열쇠 없음). sealed box 의 nonce 를 만드는 데만 쓴다. */
PD.blake2b = function (data, size) {
  const h = IV.slice(), blocks = Math.max(1, Math.ceil(data.length / 128));
  h[0] ^= BigInt(0x01010000 ^ size);
  for (let b = 0; b < blocks; b++) {
    const chunk = new Uint8Array(128), last = b === blocks - 1, v = [...h, ...IV];
    chunk.set(data.subarray(b * 128, (b + 1) * 128));
    const view = new DataView(chunk.buffer), m = Array.from({ length: 16 }, (_, i) => view.getBigUint64(i * 8, true));
    v[12] ^= BigInt(last ? data.length : (b + 1) * 128);
    if (last) v[14] ^= WORD;
    const turn = (x, n) => ((x >> n) | (x << (64n - n))) & WORD;
    const mix = (a, b, c, d, x, y) => {
      v[a] = (v[a] + v[b] + x) & WORD; v[d] = turn(v[d] ^ v[a], 32n);
      v[c] = (v[c] + v[d]) & WORD; v[b] = turn(v[b] ^ v[c], 24n);
      v[a] = (v[a] + v[b] + y) & WORD; v[d] = turn(v[d] ^ v[a], 16n);
      v[c] = (v[c] + v[d]) & WORD; v[b] = turn(v[b] ^ v[c], 63n);
    };
    for (let round = 0; round < 12; round++) {
      const s = Array.from(ORDER[round % 10], (c) => m[parseInt(c, 16)]);
      for (let i = 0; i < 4; i++) mix(i, i + 4, i + 8, i + 12, s[2 * i], s[2 * i + 1]);
      for (let i = 0; i < 4; i++) mix(i, 4 + (i + 1) % 4, 8 + (i + 2) % 4, 12 + (i + 3) % 4, s[8 + 2 * i], s[9 + 2 * i]);
    }
    for (let i = 0; i < 8; i++) h[i] ^= v[i] ^ v[i + 8];
  }
  return Uint8Array.from({ length: size }, (_, i) => Number((h[i >> 3] >> BigInt(8 * (i % 8))) & 255n));
};

/** GitHub 만 열 수 있게 잠근다: 저장소의 공개 열쇠(base64)로 만든 sealed box 를 base64 로. */
PD.seal = function (message, publicKey) {
  const { box } = root.nacl, to = PD.fromBase64(publicKey), mine = box.keyPair();
  return PD.toBase64(join(mine.publicKey, box(encode(message), PD.blake2b(join(mine.publicKey, to), 24), to, mine.secretKey)));
};

/* ---------------------------------------------------------------- GitHub (docs.github.com/rest) */

/** code: offline 연결 안 됨 · key 쓸 수 없는 열쇠 · scope 열쇠가 이 저장소를 열지 못함 · busy 잠시 뒤 다시 · other */
PD.Trouble = class extends Error {
  constructor(code, status = 0) { super(`${code} ${status}`); this.code = code; this.status = status; }
};

function codeOf(status, message) {
  if (status === 401) return "key";
  if (status === 429 || status >= 500 || (status === 403 && /rate limit/i.test(message))) return "busy";
  return status === 403 || status === 404 ? "scope" : "other";
}

/** 열쇠로 GitHub 에 부탁하는 함수. 브라우저에서 api.github.com 으로 곧바로 가고, 다른 곳을 거치지 않는다. */
PD.github = (token, fetcher = (...a) => root.fetch(...a)) => async function (method, path, body) {
  let res, data = null;
  const headers = { Accept: "application/vnd.github+json", Authorization: `Bearer ${token}`, ...(body && { "Content-Type": "application/json" }) };
  try {
    res = await fetcher(`https://api.github.com${path}`,
                        { method, headers, body: body && JSON.stringify(body), cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer" });
  } catch { throw new PD.Trouble("offline"); }
  try { data = await res.json(); } catch { /* 답에 글이 없음 */ }
  if (!res.ok) throw new PD.Trouble(codeOf(res.status, data?.message || ""), res.status);
  return data;
};

const nap = (ms) => new Promise((done) => setTimeout(done, ms));

/** 잠깐 안 되는 것(offline, busy)과, 막 만든 저장소라 아직 안 보이는 것(scope)은 몇 번 더 해 본다. */
PD.patiently = async function (job, tries = 3, wait = nap, codes = ["offline", "busy"]) {
  for (let n = 1; ; n++) {
    try { return await job(); } catch (e) {
      if (n >= tries || !codes.includes(e.code)) throw e;
      await wait(1500 * n);
    }
  }
};

/** 내 저장소 가운데 open(이름) 이 되는 첫째. 이름을 바꿔 만들었어도 찾는다. */
async function seek(call, open) {
  const { login } = await call("GET", "/user"), first = `${login}/${REPO}`;
  try { return { login, ...(await open(first)) }; } catch (e) { if (e.code !== "scope") throw e; }
  const mine = await call("GET", "/user/repos?affiliation=owner&sort=created&per_page=30");
  for (const { full_name: full } of mine.slice(0, 10)) {
    if (full === first) continue;
    try { return { login, ...(await open(full)) }; } catch (e) { if (e.code !== "scope") throw e; }
  }
  throw new PD.Trouble("scope");
}

/** 열쇠가 여는 내 논문 저장소. 비밀값과 실행까지 되는 열쇠인지 함께 본다. */
PD.findRepo = (call) => seek(call, async (full) => {
  const repo = await call("GET", `/repos/${full}`);
  await call("GET", `/repos/${full}/actions/secrets/public-key`);
  await call("GET", `/repos/${full}/actions/workflows/${WORKFLOW}`);
  return { full: repo.full_name, branch: repo.default_branch, open: !repo.private };
});
/** 남이 하듯 열쇠 없이 저장소를 열어 본다. 열리면 true(공개), 없는 저장소로 보이면 false(비공개), 알 수 없으면 null (paperdigest/privacy.py 의 look). */
PD.isOpen = async function (full, fetcher = (...a) => root.fetch(...a)) {
  try {
    const { ok, status } = await fetcher(`https://api.github.com/repos/${full}`, { cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer" });
    return ok || (status === 404 ? false : null);
  } catch { return null; }
};

const place = (path) => path.split("/").map(encodeURIComponent).join("/");
PD.readFile = async function (call, repo, path, ref = "") {
  try {
    const file = await call("GET", `/repos/${repo}/contents/${place(path)}${ref && `?ref=${ref}`}`);
    return { sha: file.sha, text: decode(PD.fromBase64(file.content)) };
  } catch (e) {
    if (e.status === 404) return null;
    throw e;
  }
};
/** 저장소에 지금 정해져 있는 것: 받는 시각, 최대 논문 수, 관심사 파일(이름은 file). */
PD.readSettings = async function (call, repo, file) {
  const [config, mine] = await Promise.all(["config.toml", file].map((path) => PD.readFile(call, repo, path))), text = mine?.text || "";
  return { time: PD.readTime(config?.text || ""), most: PD.readMost(config?.text || ""), file: text, counts: PD.readInterests(text).counts };
};
PD.writeFile = (call, repo, path, text, sha, message) =>
  call("PUT", `/repos/${repo}/contents/${place(path)}`, { message, content: PD.toBase64(encode(text)), ...(sha && { sha }) });

PD.secretNames = async (call, repo) => (await call("GET", `/repos/${repo}/actions/secrets?per_page=100`)).secrets.map((s) => s.name);
PD.putSecrets = async function (call, repo, values) {
  const { key, key_id } = await call("GET", `/repos/${repo}/actions/secrets/public-key`);
  for (const [name, value] of Object.entries(values)) {
    await call("PUT", `/repos/${repo}/actions/secrets/${name}`, { encrypted_value: PD.seal(value, key), key_id });
  }
};

/** Actions 의 '할 일'(action)을 실행하고 실행 번호를 돌려준다. 꺼져 있으면 켠다. */
PD.startRun = async function (call, { full, branch }, action, wait = nap) {
  const flow = `/repos/${full}/actions/workflows/${WORKFLOW}`, latest = `${flow}/runs?event=workflow_dispatch&per_page=1`;
  if ((await call("GET", flow)).state !== "active") await call("PUT", `${flow}/enable`);
  const before = (await call("GET", latest)).workflow_runs[0]?.id;
  const made = await call("POST", `${flow}/dispatches`, { ref: branch, inputs: { action }, return_run_details: true });
  if (made?.workflow_run_id) return made.workflow_run_id;
  for (let n = 0; n < 20; n++) {                                  // 번호를 돌려주지 않는 GitHub 라면 목록에 새로 생긴 실행을 찾는다
    await wait(2000);
    const id = (await call("GET", latest)).workflow_runs[0]?.id;
    if (id && id !== before) return id;
  }
  throw new PD.Trouble("busy");
};

/** 실행이 메일을 보낼 때까지 지켜본다. → {sent, found, problems} (state.json 의 last. 프로그램이 메일을 보내자마자 올린다)
    기록이 없는 예전 프로그램이나 시험 메일이면 실행의 끝난 결과만 본다: {problems: [] 또는 ["run"]}.
    기다리던 실행은 뒤에 온 실행(알람이 깨운 것 등)에 밀려나 취소되기도 한다: ["cancelled"]. */
PD.watchRun = async function (call, repo, run, wait = nap, minutes = 25) {
  const last = async () => {
    const file = await PD.readFile(call, repo, "state.json", DATA), note = file && JSON.parse(file.text).last;
    return note && String(note.run) === String(run) ? note : null;
  };
  let trouble = 0;
  for (let n = 0; n < minutes * 10; n++) {
    await wait(6000);
    try {
      const note = await last();
      if (note) return note;
      const { status, conclusion } = await call("GET", `/repos/${repo}/actions/runs/${run}`);
      if (status === "completed") return (await last()) || { problems: conclusion === "success" ? [] : [conclusion === "cancelled" ? "cancelled" : "run"] };
      trouble = 0;
    } catch (e) {
      if (!["offline", "busy"].includes(e.code) || ++trouble > 10) throw e;
    }
  }
  return { problems: ["slow"] };
};

/* ---------------------------------------------------------------- 아침 알람 (tools/morning-alarm.gs) */

/** 알람이 울릴 시각: 메일 받는 시각의 15분 전 (run.py 의 MAX_WAIT 가 그 사이를 기다린다). */
PD.ring = (time) => { const [hour, minute] = PD.clock(time, 15).at.split(":").map(Number); return { MORNING_HOUR: hour, MORNING_MINUTE: minute }; };
/** 알람 글의 맨 위 칸(REPO, TOKEN, TIMEZONE)과 울릴 시각을 채운다. */
PD.fillAlarm = (script, values, time) => script.replace(/^const (REPO|TOKEN|TIMEZONE) = '[^']*'/gm, (line, name) => (values[name] ? `const ${name} = '${values[name]}'` : line))
  .replace(/^const (MORNING_HOUR|MORNING_MINUTE) = \d+/gm, (_, name) => `const ${name} = ${PD.ring(time)[name]}`);

/** 알람용 열쇠가 깨울 수 있는 저장소의 이름. 어느 저장소인지 모르면(known 이 없으면) 찾는다.
    켜져 있는 자동 실행을 '켜기'는 아무것도 바꾸지 않으면서, 깨울 수 있는 열쇠인지 알려 준다 (other 는 열쇠 탓이 아님). */
PD.findAlarmRepo = async function (call, known) {
  const able = (full) => call("PUT", `/repos/${full}/actions/workflows/${WORKFLOW}/enable`).catch((e) => { if (e.code !== "other") throw e; }).then(() => ({ full }));
  return (await (known ? able(known) : seek(call, able))).full;
};

/** 요즘 사람이나 알람이 시작한 실행의 번호들. */
PD.startedRuns = async (call, repo) => (await call("GET", `/repos/${repo}/actions/workflows/${WORKFLOW}/runs?event=workflow_dispatch&per_page=20`)).workflow_runs.map((run) => run.id);

/* ---------------------------------------------------------------- 지난 7일에 나온 논문 수 (Europe PMC, paperdigest/europepmc.py 와 같은 검색식) */

PD.clause = function (term) {
  let t = term.replace(/["\\]/g, "").trim();
  if (t.endsWith("*")) {
    t = t.replace(/\*+$/, "").trim();
    if (t && !t.includes(" ")) return `TITLE:${t}* OR ABSTRACT:${t}*`;
  }
  return (/\p{L}$/u.test(t) && !/s$/i.test(t) ? [t, `${t}s`] : [t]).map((w) => `TITLE:"${w}" OR ABSTRACT:"${w}"`).join(" OR ");
};
PD.recentUrl = function (term, now = new Date()) {
  const day = (back) => new Date(now - back * 864e5).toISOString().slice(0, 10);
  const query = `(${PD.clause(term)}) AND (SRC:MED OR SRC:PPR) AND FIRST_IDATE:[${day(7)} TO ${day(0)}]`;
  return `https://www.ebi.ac.uk/europepmc/webservices/rest/search?${new URLSearchParams({ query, format: "json", resultType: "lite", pageSize: "1" })}`;
};
PD.recent = async function (term, fetcher = (...a) => root.fetch(...a)) {
  const res = await fetcher(PD.recentUrl(term), { credentials: "omit", referrerPolicy: "no-referrer" });
  if (!res.ok) throw new PD.Trouble("busy", res.status);
  return (await res.json()).hitCount;
};
})(typeof globalThis === "undefined" ? this : globalThis);
