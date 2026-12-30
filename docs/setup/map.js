/* 전체 구조 그림: PaperDigest 의 어느 부분이 무슨 일을 하는지, 지금 어디를 설정하고 있는지.
   한 번만 그린다. 화면이 넘어가거나 글자를 쳐도 다시 그리지 않고 표시만 옮긴다 (다시 그리면 새 그림이 나온 줄 알고 헷갈린다).
   큰 그림(big)은 뒤에 남는 탭에, 작은 그림(mini)은 안내 창의 맨 위에 놓인다. */
(function () {
"use strict";
const PD = window.PD, say = PD.say;

const ICONS = {
  papers: '<rect x="16" y="5" width="25" height="32" rx="3.5" fill="#c9dafb"/><rect x="8" y="10" width="25" height="33" rx="3.5" fill="#fff" stroke="#7fa6ea" stroke-width="2.2"/><path d="M14 19h13M14 25.5h13M14 32h8" stroke="#7fa6ea" stroke-width="2.6" stroke-linecap="round"/>',
  interests: '<rect x="6" y="4" width="28" height="36" rx="4" fill="#dbe8ff"/><path d="M12.5 13h15M12.5 20h13M12.5 27h7" stroke="#5d8fe0" stroke-width="3" stroke-linecap="round"/><circle cx="31" cy="30" r="8.6" fill="#fff" stroke="#0f62e6" stroke-width="3.8"/><path d="m37.4 36.6 6 6.2" stroke="#0f62e6" stroke-width="4.8" stroke-linecap="round"/>',
  github: '<path d="M4 13a4 4 0 0 1 4-4h10.5l5 5H40a4 4 0 0 1 4 4v19.5a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z" fill="#25324b"/><path d="M4 19.5h40v18a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z" fill="#3f547f"/><path d="M25.2 22.8a7.8 7.8 0 1 0 7.2 11 7 7 0 0 1-7.2-11z" fill="#ffd257"/><circle cx="33" cy="25.5" r="1.5" fill="#fff"/><circle cx="14" cy="27" r="1.2" fill="#fff"/>',
  gmail: '<path fill="#b9d2f6" d="M44 6 4 22l12.4 5.2z"/><path fill="#6f9fe6" d="M44 6 16.4 27.2l1.4 14 6-9.2z"/><path fill="#2f74e0" d="M44 6 23.8 32l11.6 6z"/>',
  inbox: '<path fill="#27303f" d="M21 33h6v13h-6z"/><path fill="#d8412a" d="M5 19.5C5 13 10 8 16 8h24v26H5z"/><path fill="#f0604a" d="M5 19a11 11 0 0 1 22 0v15H5z"/><path fill="#a92c1a" d="M8 20a8 8 0 0 1 16 0v11H8z"/><path fill="#fff" d="M9.5 21.5h13V30h-13z"/><path fill="none" stroke="#b9c6da" stroke-width="1.6" d="m9.5 21.5 6.5 5 6.5-5"/><path fill="#ffd257" d="M35 17V4h9v6h-6v7z"/>',
  alarm: '<path d="M13 40.5 9.5 45M35 40.5l3.5 4.5" stroke="#8a4b12" stroke-width="4" stroke-linecap="round"/><circle cx="12" cy="11" r="6.5" fill="#e8590c"/><circle cx="36" cy="11" r="6.5" fill="#e8590c"/><circle cx="24" cy="26" r="17" fill="#fff" stroke="#f08a3c" stroke-width="4.4"/><path d="M24 15.5V26l7 4.5" fill="none" stroke="#25324b" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>',
  ai: '<path d="M5 12a6 6 0 0 1 6-6h26a6 6 0 0 1 6 6v16a6 6 0 0 1-6 6H23l-9.5 8.5V34H11a6 6 0 0 1-6-6z" fill="#cdeedd"/><path d="M24 10.5c1.1 5.6 3.9 8.4 9.5 9.5-5.6 1.1-8.4 3.9-9.5 9.5-1.1-5.6-3.9-8.4-9.5-9.5 5.6-1.1 8.4-3.9 9.5-9.5z" fill="#12805c"/>',
};
const icon = (name) => `<svg viewBox="0 0 48 48" aria-hidden="true">${ICONS[name]}</svg>`;

/** 설정하는 차례대로: [그림, 이름, 하는 일, 안내 창에 쓰는 짧은 이름, 어림한 분] */
const PARTS = [
  ["interests", say("내 관심사", "Your interests"), say("무엇을 찾을지 정해요", "What to look for"), say("관심사", "Interests"), 3],
  ["github", say("내 GitHub", "Your GitHub"), say("매일 밤 새 논문을 찾아요", "Looks for new papers every night"), "GitHub", 3],
  ["gmail", say("보내는 Gmail", "Sending Gmail"), say("찾은 논문을 메일로 보내요", "Mails what was found"), "Gmail", 3],
  ["inbox", say("내 메일함", "Your inbox"), say("아침마다 도착해요", "Mail arrives every morning"), say("메일함", "Inbox"), 5],
  ["alarm", say("아침 알람 (선택)", "Alarm (optional)"), say("7시에 맞춰 깨워요", "Wakes GitHub in time for 7 am"), say("알람", "Alarm"), 5],
  ["ai", say("AI 요약 (선택)", "AI (optional)"), say("점수와 요약을 달아요", "Adds scores and summaries"), "AI", 10],
];
const about = (minutes) => say(`약 ${minutes}분`, `about ${minutes} min`);
const boxes = [];                                                // 표시를 옮길 그림들

const part = ([name, title, does], n) => `<li class="part ${name}" data-part="${n}"><i class="no">${n + 1}</i><u>${say("지금 설정하는 곳", "You are here")}</u>${icon(name)}<div><b>${title}</b><span>${does}</span><em></em></div></li>`;
const wire = (where, label = "") => `<li class="wire ${where}" aria-hidden="true"><span>${label}</span></li>`;

function made(tag, className, html) {
  const el = document.createElement(tag);
  el.className = className; el.innerHTML = html;
  boxes.push(el);
  return el;
}

PD.map = {
  big: () => made("section", "map", `<h2>${say("PaperDigest 는 이렇게 움직여요", "How PaperDigest works")}</h2>
    <p class="legend"><span class="before">${say("설치는 번호 차례대로 하나씩 해요", "You set up the parts one by one, in the order of the numbers")}</span><span class="after">${say("모두 이어졌어요", "Everything is connected")}</span></p>
    <ol><li class="source">${icon("papers")}<div><b>${say("새 논문", "New papers")}</b><span>PubMed · bioRxiv</span></div></li>${wire("w0")}
    ${part(PARTS[0], 0)}${wire("w1")}${part(PARTS[1], 1)}${wire("w2", say("찾은 논문", "Papers found"))}${part(PARTS[2], 2)}${wire("w3", say("논문 메일", "Paper mail"))}${part(PARTS[3], 3)}
    ${wire("w4")}${part(PARTS[4], 4)}${wire("w5")}${part(PARTS[5], 5)}</ol>`),

  mini: () => made("ol", "mini", PARTS.map(([name, , , short], n) => `<li data-part="${n}">${icon(name)}<b>${short}</b></li>`).join("")),

  /** 첫 화면에 적는 걸리는 시간: 꼭 하는 네 곳을 더한 것(5분 단위로)과, 고르는 것 하나씩. 메일함에서 고르는 최대 논문 수(약 1분)는 기본 설치에 넣어 센다. */
  times: [[say("기본 설치", "Basic setup"), about(Math.ceil(PARTS.slice(0, 4).reduce((sum, p) => sum + p[4], 0) / 5) * 5)],
          [say("7시에 꼭 맞춰 받기 (선택)", "At 7 sharp (optional)"), `+ ${about(PARTS[4][4])}`], [say("AI 요약 (선택)", "AI summaries (optional)"), `+ ${about(PARTS[5][4])}`]],

  /** now 번째를 '지금'으로, done(n) 이 참인 곳을 '끝남'으로. 끝난 곳에는 정해진 것(낱말, 주소)을, 아직이면 걸리는 시간을 적어 둔다. */
  show(now, done, values = []) {
    for (const box of boxes) {
      box.dataset.state = [0, 1, 2, 3].every(done) && now >= PARTS.length ? "after" : "before";
      for (const li of box.querySelectorAll("[data-part]")) {
        const n = Number(li.dataset.part), text = done(n) ? values[n] || "" : about(PARTS[n][4]), value = li.querySelector("em");
        li.classList.toggle("now", n === now); li.classList.toggle("done", done(n));
        if (n === now) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
        if (value && value.textContent !== text) value.textContent = text;
      }
    }
  },
};

/** 첫 화면의 그림: 안내와 진짜 창이 나란히 놓인 모습. guide 는 안내가 놓이는 쪽(left, right). */
PD.sideBySide = (guide) => {
  const at = guide === "right" ? { site: 10, tip: 252 } : { site: 118, tip: 10 };
  return `<svg class="pair" viewBox="0 0 360 142" role="img" aria-label="${say("진짜 GitHub 창과 안내 창이 나란히 있는 모습", "The real GitHub window and the guide, side by side")}">
    <rect x="1" y="1" width="358" height="140" rx="13" fill="#e4ecf8"/>
    <g transform="translate(${at.site} 10)"><rect width="232" height="122" rx="8" fill="#fff"/><path d="M8 0h216a8 8 0 0 1 8 8v13H0V8a8 8 0 0 1 8-8z" fill="#cfd9e8"/><rect x="10" y="5.5" width="126" height="10.5" rx="5.2" fill="#fff"/>
      <text x="116" y="51" text-anchor="middle" class="t">${say("진짜 GitHub · Google 창", "The real GitHub or Google")}</text><path d="M38 68h156M38 80h110" stroke="#dbe3ee" stroke-width="6" stroke-linecap="round"/>
      <rect x="138" y="93" width="66" height="19" rx="5" fill="#1f883d"/><rect x="133" y="88" width="76" height="29" rx="8" fill="none" stroke="#e8590c" stroke-width="3"/></g>
    <g transform="translate(${at.tip} 10)"><rect x="1.5" y="1.5" width="95" height="119" rx="9" fill="#fff" stroke="#0f62e6" stroke-width="3"/>
      <text x="49" y="28" text-anchor="middle" class="t blue">${say("이 안내", "This guide")}</text><path d="M16 46h50M16 58h64M16 70h40" stroke="#c9dafb" stroke-width="6" stroke-linecap="round"/><rect x="13" y="91" width="72" height="19" rx="6" fill="#0f62e6"/></g></svg>`;
};
})();
