/* 설치 페이지에서 화면과 상관없는 일: 관심사 파일 만들기와 읽기, 비밀값 잠그기, GitHub 에 부탁하기.
   브라우저와 node(tests/test_setup_page.py) 양쪽에서 돈다.
   GitHub 열쇠와 앱 비밀번호는 인자로 지나가기만 한다. 저장하거나 오류 글에 담지 않는다. */
(function (root) {
"use strict";
const PD = root.PD = root.PD || {};
const WORKFLOW = "paper-digest.yml", REPO = "PaperDigest", DATA = "data";
PD.english = root.document?.documentElement.lang === "en";     // 껍데기(index.html)의 lang 이 정한다
PD.say = (korean, english) => (PD.english ? english : korean);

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

function sectionOf(title) {
  const name = title.normalize("NFKC").toLowerCase().replace(/[\s·・/()[\]{}:：'"`.,-]+/g, "");
  return Object.keys(SECTIONS).find((kind) => SECTIONS[kind].includes(name)) || null;
}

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
    if (theme) themes.push(now = { name: theme[1], summary: "", topics: [], claims: [], keywords: [], authors: [], exclude: [], mails: [] });
    if (/^#(?!#)/.test(line)) kind = null;
    else if (head) kind = sectionOf(head[1]);
    else if (kind === "summary") now.summary = `${now.summary}\n${line}`.trim();
    else if (kind) now[kind].push(line.replace(BULLET, "").trim());
  }
  const parts = themes.length ? themes : [all], enough = (t) => [t, all].some((x) => x.keywords.length || x.authors.length);
  const sum = (kind) => parts.reduce((n, t) => n + t[kind].length, themes.length ? all[kind].length : 0);
  const blank = !themes.length && !all.summary && ["topics", "claims", "keywords", "authors", "exclude", "mails"].every((k) => !all[k].length);
  const bad = [all, ...themes].some((t) => ["keywords", "authors", "exclude"].some((k) => t[k].some((x) => broken(k, x))));
  return { ...all, themes: themes.map((t) => t.name), counts: { keywords: sum("keywords"), authors: sum("authors") }, blank,
           ok: !bad && parts.every(enough) && new Set(themes.map((t) => t.name)).size === themes.length };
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

/** 빈 양식(form)에 답을 채운다. 양식의 설명은 나중에 고칠 때 쓰라고 그대로 둔다. */
PD.fillForm = function (form, { research = "", keywords = [], authors = [] }) {
  const items = { keywords, authors }, out = [];
  let kind = null, waiting = "";
  for (const line of form.split("\n")) {
    const head = HEADING.exec(line.trim());
    if (head) {
      if (waiting) out.push(waiting, "");
      kind = sectionOf(head[1]);
      waiting = kind === "summary" ? research.split(/\n+/).map((s) => s.trim().replace(/^[#>*+-]+\s*/, "")).filter(Boolean).join("\n") : "";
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

/* ---------------------------------------------------------------- 메일마다 한 통의 최대 논문 수 (config.toml 의 max_papers, paperdigest/config.py) */

PD.SUGGESTED = { daily: 15, weekly: 5, monthly: 10, quarterly: 10 };     // 정하려는 사람에게 권하는 수 (config.py 의 SUGGESTED 와 같음). 처음에는 0, 제한이 없다

/** 설정 파일의 max_papers 를 most({ daily: 15, … }) 로 바꾼 글. 숫자만 바꾸고 옆의 설명은 제자리에 둔다. 그 줄이 없는 예전 파일이면 null. */
PD.setMost = function (text, most) {
  const left = new Set(Object.keys(most));
  let kind = "";
  const lines = text.split("\n").map((line) => {
    kind = /^\s*\[\s*(\w+)\s*\]/.exec(line)?.[1] || kind;
    const m = left.has(kind) && /^(\s*max_papers\s*=\s*)("[^"]*"|[^\s#]+)(\s*)([^]*)$/.exec(line);
    if (!m) return line;
    left.delete(kind);
    const [, before, old, gap, note] = m, now = String(most[kind]);
    return before + now + (note ? " ".repeat(Math.max(1, old.length + gap.length - now.length)) + note : gap);
  });
  return left.size ? null : lines.join("\n");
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

/** 알람 글의 맨 위 칸(REPO, TOKEN, TIMEZONE)을 채운다. */
PD.fillAlarm = (script, values) => script.replace(/^const (REPO|TOKEN|TIMEZONE) = '[^']*'/gm, (line, name) => (values[name] ? `const ${name} = '${values[name]}'` : line));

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
