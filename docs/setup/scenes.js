/* 진짜 창에서 할 일과, 누를 곳을 보여 주는 그림. GitHub 와 Google 의 화면이 바뀌면 여기만 고친다.
   todo: 차례로 할 일. {글} 은 버튼 모양으로 보인다 ({!글} 은 초록, {*글} 은 파랑, {copy} 는 복사 그림, {from} 은 보내는 주소, {paste} 는 값을 복사하는 버튼).
   pictures: [할 일의 번호, 주소, 그림]. 실제 화면을 간단히 그린 예시이고, 주황 테두리(class="hit")가 누를 곳이다. 접어 두었다가 찾지 못할 때만 펴 본다. */
(function () {
"use strict";
const PD = window.PD, say = PD.say;
const KEY_PAGE = "github.com/settings/personal-access-tokens/new", APP_PAGE = "myaccount.google.com/apppasswords", SCRIPT_PAGE = "script.google.com";
const COPY = PD.copyIcon = '<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.6"><rect x="5.5" y="5.5" width="8" height="8" rx="1.6"/><path d="M10.5 5.5v-2a1.4 1.4 0 0 0-1.4-1.4H3.9a1.4 1.4 0 0 0-1.4 1.4v5.2a1.4 1.4 0 0 0 1.4 1.4h1.6"/></svg>';

/** 파일을 고치고 저장하는 GitHub 화면. 저장은 언제나 Commit changes 를 두 번. */
const editor = (file, lines, todo) => ({
  todo: [...todo, say("{!Commit changes...}, 뜬 창에서 한 번 더", "{!Commit changes...}, and once more in the box")],
  pictures: [
    [1, `github.com/…/${file}`, `<div class="end top"><span class="go">Commit changes...</span></div><div class="lines hit">${lines.map((s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;")).join("\n")}</div>`],
    [todo.length + 1, `github.com/…/${file}`, '<div class="end top"><span class="go hit">Commit changes...</span></div><div class="dialog"><h4>Commit changes</h4><div class="end"><span class="go hit">Commit changes</span></div></div>'],
  ],
});

/** 이 저장소 하나만 여는 열쇠를 만드는 GitHub 화면. allowed 는 미리 골라져 있는 권한들. */
const keyPage = (allowed) => ({
  todo: [say("{Only select repositories} 누르고 {PaperDigest} 고르기", "{Only select repositories}, then pick {PaperDigest}"),
         say("맨 아래 {!Generate token}, 뜬 창에서도", "{!Generate token} at the bottom, then again in the box"),
         say("나온 글자 옆의 {copy} 누르기", "Press {copy} next to the new key")],
  pictures: [
    [1, KEY_PAGE, `<p class="label">Repository access</p><div class="row dim">Public repositories</div><div class="row dim">All repositories</div><div class="row on hit">Only select repositories</div>
      <div class="under"><span class="pick">Select repositories ▾</span><div class="drop"><span class="hit">PaperDigest</span></div></div>`],
    [2, KEY_PAGE, `<p class="label">Permissions</p><div class="box dim">${allowed}</div><div class="end"><span class="go hit">Generate token</span></div>`],
    [3, "github.com/settings/personal-access-tokens", `<div class="code"><span>github_pat_11A7Q…</span><b class="hit">${COPY}</b></div>`],
  ],
});

/** 설정 파일의 최대 논문 수를 직접 바꾸는 화면. most 는 메일마다 고른 수. */
const limits = (most) => {
  const numbers = Object.values(most).map((n) => `{${n}}`).join(" ");
  return editor("config.toml", Object.entries(most).flatMap(([kind, n]) => [`[${kind}]`, `max_papers = ${n}`]),
                [say(`{max_papers} 네 곳에 위에서부터 ${numbers} 적기`, `In the four {max_papers} lines, from the top, type ${numbers}`)]);
};

/** 설정 파일의 받는 시각을 직접 바꾸는 화면. 저녁이면 정기 메일이 AI 를 기다리는 시각도 그보다 늦게 (예전 프로그램은 아니면 멈춘다). */
const hour = (time) => {
  const late = parseInt(time, 10) >= 18, change = (name, value) => say(`{${name}} 의 따옴표 안을 {${value}} 로 바꾸기`, `Change {${name}} to {${value}}, inside the quotes`);
  return editor("config.toml", [`send_time = "${time}"`, ...(late ? ["", "[review]", 'wait_until = "23:00"'] : [])], [change("send_time", time), ...(late ? [change("wait_until", "23:00")] : [])]);
};

/** fill 은 할 일과 그림에 채울 답. */
PD.scenes = (fill = {}) => ({
  repo: {
    todo: [say("맨 아래로 내려 {!Create repository}", "Scroll down and press {!Create repository}")],
    pictures: [[1, "github.com/new", `<h4>Create a new repository</h4><p class="label">Repository name</p><div class="box">PaperDigest</div>
      <p class="label">Choose visibility</p><div class="box">Private</div><div class="end"><span class="go hit">Create repository</span></div>`]],
  },
  key: keyPage(`Actions · Contents · Metadata · Secrets${PD.english ? " · Workflows" : ""}`),
  alarm: keyPage("Actions · Metadata"),
  script: {
    todo: [say("가운데 글을 한 번 누르고 {Ctrl+A} {Ctrl+V}", "Click the text in the middle, then {Ctrl+A} {Ctrl+V}"), say("저장하기 {Ctrl+S}", "Save it {Ctrl+S}"), say("위쪽의 {▷ 실행} 누르기", "Press {▷ Run} at the top")],
    pictures: [
      [1, SCRIPT_PAGE, '<div class="lines hit">function myFunction() {\n\n}</div>'],
      [3, SCRIPT_PAGE, `<div class="tools"><span class="pick">↶</span><span class="pick">↷</span><span class="pick hit">▷ ${say("실행", "Run")}</span><span class="pick">myFunction ▾</span></div><div class="lines">${say("/**\n * 논문 메일 · 아침 알람", "/**\n * PaperDigest · morning alarm")}</div>`],
    ],
  },
  allow: {
    todo: [say("{권한 검토} 누르고 내 계정 고르기", "{Review permissions}, then pick your account"),
           say("'확인하지 않은 앱'이 나오면 {고급}, 그 아래 {…(으)로 이동}", "If Google says it has not verified the app: {Advanced}, then {Go to …} below it"),
           say("{모두 선택} 이 있으면 누르고, {*계속} 이나 {*허용}", "{Select all} if you see it, then {*Continue} or {*Allow}")],
    pictures: [
      [1, SCRIPT_PAGE, `<div class="dialog"><h4>${say("승인 필요", "Authorization required")}</h4><p class="dim">${say("이 프로젝트에서 내 데이터에 액세스하려면…", "This project requires your permission…")}</p><div class="end"><span class="go google hit">${say("권한 검토", "Review permissions")}</span></div></div>`],
      [2, "accounts.google.com", `<h4>${say("Google에서 확인하지 않은 앱", "Google hasn’t verified this app")}</h4><p class="web hit">${say("고급", "Advanced")}</p><p class="web hit">${say("제목 없는 프로젝트(으)로 이동(안전하지 않음)", "Go to Untitled project (unsafe)")}</p>`],
      [3, "accounts.google.com", `<div class="tick on hit">${say("모두 선택", "Select all")}</div><div class="tick on">${say("외부 서비스에 연결", "Connect to an external service")}</div><div class="tick on">${say("내가 없을 때도 실행", "Run when you are not present")}</div><div class="end"><span class="go google hit">${say("계속", "Continue")}</span></div>`],
    ],
  },
  app: {
    todo: [say("오른쪽 위 계정이 {from} 인지 보기", "Check that the account at the top right is {from}"),
           say("이름 칸에 {PaperDigest} 적고 {*만들기}", "Name it {PaperDigest}, then {*Create}"),
           say("나온 16자리를 끌어서 고르고 {Ctrl+C}", "Select the 16 letters, then {Ctrl+C}")],
    pictures: [
      [2, APP_PAGE, `<span class="who" data-fill="from"></span><h4>${say("앱 비밀번호", "App passwords")}</h4><p class="label">${say("앱 이름", "App name")}</p><div class="box hit">PaperDigest</div><div class="end"><span class="go google hit">${say("만들기", "Create")}</span></div>`],
      [3, APP_PAGE, `<div class="dialog"><h4>${say("생성된 앱 비밀번호", "Generated app password")}</h4><div class="letters hit">abcd efgh ijkl mnop</div></div>`],
    ],
  },
  save: editor(say("관심사.md", "interests.md"), say(["# 내 관심사", "## 키워드", "- mitophagy", "- PINK1"], ["# My interests", "## Keywords", "- mitophagy", "- PINK1"]),
               [say("안의 글을 누르고 모두 지우기 {Ctrl+A} {Delete}", "Click the text and delete all of it {Ctrl+A} {Delete}"), say("붙여 넣기 {Ctrl+V}", "Paste {Ctrl+V}")]),
  zone: editor("paper-digest.yml", ["on:", "  schedule:", "    - cron: '47 4,6,8,10,13,15,18,21 * * *'", "      timezone: 'America/New_York'"],
               [say("", "Find {America/New_York} near the top"), say("", "Replace it with yours {Ctrl+V}, keep the quotes")]),
  most: limits(fill.most || PD.SUGGESTED),
  time: hour(fill.time || "07:00"),
  fix: editor(say("관심사.md", "interests.md"), say(["## 키워드", "- mitophagy", "- PINK1", "", "## 주목 저자", "- Richard Youle"], ["## Keywords", "- mitophagy", "- PINK1", "", "## Authors to follow", "- Richard Youle"]),
              [say("{## 키워드} 나 {## 주목 저자} 아래에 {- 낱말} 을 한 줄에 하나씩 적기", "Under {## Keywords} or {## Authors to follow}, type {- word}, one per line"), say("뺄 것은 그 줄을 지우기", "To remove one, delete its line")]),
  update: {
    todo: [say("{DIGEST_TO} 옆의 연필 누르기", "Press the pencil next to {DIGEST_TO}"), say("빈 칸에 새 주소 {Ctrl+V}", "{Ctrl+V} the new address into the empty box"), say("{!Update secret} 누르기", "Press {!Update secret}")],
    pictures: [[1, "github.com/…/settings/secrets/actions", '<p class="label">Repository secrets</p><div class="line"><b>DIGEST_TO</b><span class="pick hit">✎</span><span class="pick">🗑</span></div><div class="line dim"><b>SMTP_PASSWORD</b><span class="pick">✎</span><span class="pick">🗑</span></div>'],
      [2, "github.com/…/settings/secrets/actions/DIGEST_TO", '<h4>Actions secrets / Update secret</h4><div class="box hit">name@example.com</div><div class="end"><span class="go hit">Update secret</span></div>']],
  },
  move: {
    todo: [say("전에 만든 알람 열기 (이름을 정하지 않았으면 {제목 없는 프로젝트})", "Open your alarm ({Untitled project}, unless you named it)"), say(`{MORNING_HOUR} 뒤의 숫자를 {${fill.hour}} 로 바꾸기`, `Change the number after {MORNING_HOUR} to {${fill.hour}}`),
           ...(fill.minute === 45 && !fill.both ? [] : [say(`{MORNING_MINUTE} 뒤의 숫자를 {${fill.minute}} 로 바꾸기`, `Change the number after {MORNING_MINUTE} to {${fill.minute}}`)]), say("저장하기 {Ctrl+S}, 그리고 위쪽의 {▷ 실행}", "Save it {Ctrl+S}, then press {▷ Run} at the top")],
    pictures: [[2, SCRIPT_PAGE, `<div class="lines">const TIMEZONE = '…';\nconst MORNING_HOUR = <span class="hit">${fill.hour}</span>;\nconst MORNING_MINUTE = ${fill.minute};</div>`]],
  },
  secret: {
    todo: [say("{Name} 칸에 {Ctrl+V}", "{Ctrl+V} into {Name}"), say("{paste} 누르고, {Secret} 칸에 {Ctrl+V}", "Press {paste}, then {Ctrl+V} into {Secret}"), say("{!Add secret} 누르기", "Press {!Add secret}")],
    pictures: [[1, "github.com/…/settings/secrets/actions/new", `<h4>Actions secrets / New secret</h4><p class="label">Name</p><div class="box hit" data-fill="name"></div>
      <p class="label">Secret</p><div class="box hit">••••••••••••</div><div class="end"><span class="go hit">Add secret</span></div>`]],
  },
  run: {
    todo: [say("오른쪽 {Run workflow}", "{Run workflow} on the right"), say("{할 일} 을 {지금 보내기} 로", "Set {What to do} to {Send now}"), say("초록 {!Run workflow}", "The green {!Run workflow}")],
    pictures: [[1, "github.com/…/actions", `<div class="end top"><span class="pick hit">Run workflow ▾</span></div><div class="panel"><p class="label">${say("할 일", "What to do")}</p><div class="box hit">${say("지금 보내기", "Send now")} ▾</div><p></p><span class="go hit">Run workflow</span></div>`]],
  },
});

/** 접어 둔 그림들. fill 은 그림 안에 채울 답. */
PD.pictures = function (name, fill = {}) {
  const box = document.createElement("details");
  box.className = "pictures";
  box.innerHTML = `<summary>${say("누를 곳을 그림으로 보기", "Show me where to press")}</summary><p>${say("예시 그림이에요. 실제 화면과 조금 다를 수 있어요.", "Example drawings. The real pages may look a little different.")}</p>`
    + PD.scenes(fill)[name].pictures.map(([n, url, html]) => `<figure class="win"><header><i>${n}</i><span>${url}</span></header><div class="page">${html}</div></figure>`).join("");
  for (const el of box.querySelectorAll("[data-fill]")) el.textContent = fill[el.dataset.fill] || "";
  return box;
};
})();
