/* 전체 구조 그림: PaperDigest 의 어느 부분이 무슨 일을 하는지, 지금 어디를 설정하고 있는지. 여러 곳에서 쓰는 아이콘도 여기 있다.
   일하는 차례와 설정하는 차례가 같아서, 꼭 하는 네 곳을 한 줄로 잇고 고르는 둘은 그 아래에 따로 둔다. 왼쪽(좁으면 위)에서부터 읽으면 된다.
   색은 이어진 곳에만 켜진다: 아직이면 회색, 끝나면 은은하게, 지금 설정하는 곳이 가장 밝게. 모두 끝나면 줄 전체가 밝아진다.
   한 번만 그린다. 화면이 넘어가거나 글자를 쳐도 다시 그리지 않고 표시만 옮긴다 (다시 그리면 새 그림이 나온 줄 알고 헷갈린다).
   큰 그림(big)은 뒤에 남는 탭에, 설명만 있는 그림(plain)은 첫 화면에, 작은 그림(mini)은 안내 창의 맨 위에 놓인다. 큰 그림이 안 보이는
   휴대전화와 떠 있는 창에서는 작은 그림을 누르면 전체 그림(whole)이 나온다. */
(function () {
"use strict";
const PD = window.PD, say = PD.say;

const PARTICLE = /([A-Za-z0-9]) (?=(은|는|이|가|을|를|에|와|과|로|의|도|에서|이나|이면|이에요|예요)(?![가-힣]))/g;
/** 'Google 에' 처럼 띄어 적은 조사나 '페이지(404)로' 처럼 괄호 뒤에 붙은 조사가 다음 줄로 혼자 넘어가지 않게 묶는다. */
PD.tie = (text) => text.replace(PARTICLE, "$1\u00a0").replace(/\)(?=[가-힣])/g, ")\u2060");

/** 앱 아이콘 안의 흰 그림. class="cut" 은 바탕색으로 파낸 선. */
const APPS = {
  papers: '<path d="M6.8 3.4h6.4l5 5v10.2a2 2 0 0 1-2 2H6.8a2 2 0 0 1-2-2V5.4a2 2 0 0 1 2-2z" fill="currentColor"/><path class="cut" d="M8.2 11.4h6.6M8.2 14.2h6.6M8.2 17h4"/>',
  interests: '<circle cx="10.4" cy="10.4" r="6" fill="none" stroke="currentColor" stroke-width="2.3"/><path d="m15 15 4.9 4.9" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/>',
  github: '<path d="M20.2 14.6A8.6 8.6 0 1 1 10.6 3.5a7 7 0 0 0 9.6 11.1z" fill="currentColor"/><path d="M17.2 3.4c.3 1.8 1.2 2.7 3 3-1.8.3-2.7 1.2-3 3-.3-1.8-1.2-2.7-3-3 1.8-.3 2.7-1.2 3-3z" fill="currentColor"/>',
  gmail: '<path d="M21 3 2.9 10.2c-.6.2-.6 1.1 0 1.3l6.6 2.2z" fill="currentColor"/><path d="M21 3 10.4 14.5l2.2 6.6c.2.6 1.1.6 1.3 0z" fill="currentColor" opacity=".84"/>',
  inbox: '<rect x="3" y="5.3" width="18" height="13.4" rx="2.9" fill="currentColor"/><path class="cut" d="m5 7.9 5.7 4.8a2 2 0 0 0 2.6 0L19 7.9"/>',
  alarm: '<circle cx="12" cy="13" r="7" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="M12 9.2V13l2.6 1.7M4.6 6.8l2.7-2.4M19.4 6.8l-2.7-2.4" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
  time: '<circle cx="12" cy="12" r="8.6" fill="currentColor"/><path class="cut" d="M12 7.4V12l3.1 2.1"/>',
  ai: '<path d="M3.3 8a3.2 3.2 0 0 1 3.2-3.2h11A3.2 3.2 0 0 1 20.7 8v5.6a3.2 3.2 0 0 1-3.2 3.2h-5.9l-4 3.1c-.5.4-1.2 0-1.2-.6v-2.5a3.2 3.2 0 0 1-3.1-3.2z" fill="currentColor"/><path class="cut" d="M7.8 9.2h8.4M7.8 12.5h5.2"/>',
};
/** 글 옆에 놓는 선 그림. */
const GLYPHS = {
  folder: '<path d="M3.4 7.6a2.2 2.2 0 0 1 2.2-2.2h3.6l2.1 2.3h7.1a2.2 2.2 0 0 1 2.2 2.2v7a2.2 2.2 0 0 1-2.2 2.2H5.6a2.2 2.2 0 0 1-2.2-2.2z"/>',
  key: '<circle cx="8" cy="12" r="4"/><path d="M12 12h8.6M17 12v3.2M20.6 12v2.4"/>',
  lock: '<rect x="5.2" y="10.4" width="13.6" height="9.8" rx="2.6"/><path d="M8 10.4V7.9a4 4 0 0 1 8 0v2.5M12 14.2v2.2"/>',
  time: '<circle cx="12" cy="12" r="8.4"/><path d="M12 7.2V12l3.2 2"/>',
  unseen: '<path d="M3.2 12S6.4 6.2 12 6.2 20.8 12 20.8 12 17.6 17.8 12 17.8 3.2 12 3.2 12z"/><circle cx="12" cy="12" r="2.6"/><path d="m5 4.6 14 14.8"/>',
  person: '<circle cx="12" cy="8.4" r="3.8"/><path d="M4.8 19.6c.7-3.7 3.5-5.7 7.2-5.7s6.5 2 7.2 5.7"/>',
  bin: '<path d="M4.6 6.8h14.8M9.4 6.8V5.2a1.3 1.3 0 0 1 1.3-1.3h2.6a1.3 1.3 0 0 1 1.3 1.3v1.6M6.4 6.8l.8 11.4a2 2 0 0 0 2 1.9h5.6a2 2 0 0 0 2-1.9l.8-11.4M10.2 10.6v5.6M13.8 10.6v5.6"/>',
  yes: '<circle cx="12" cy="12" r="8.4"/><path d="m8.4 12.3 2.5 2.5 4.8-5.3"/>',
  no: '<circle cx="12" cy="12" r="8.4"/><path d="m6.2 17.8 11.6-11.6"/>',
  mail: '<rect x="3.2" y="5.6" width="17.6" height="12.8" rx="2.6"/><path d="m4.8 7.8 5.9 4.9a2 2 0 0 0 2.6 0l5.9-4.9"/>',
  bell: '<path d="M6.4 16.6V11a5.6 5.6 0 0 1 11.2 0v5.6l1.4 1.2H5z"/><path d="M10.2 20.2a2 2 0 0 0 3.6 0"/>',
  search: '<circle cx="10.6" cy="10.6" r="6.2"/><path d="m15.2 15.2 5 5"/>',
  chat: '<path d="M3.6 8a3 3 0 0 1 3-3h10.8a3 3 0 0 1 3 3v5.6a3 3 0 0 1-3 3h-5.8l-4 3.1v-3.1H6.6a3 3 0 0 1-3-3z"/>',
  shield: '<path d="M12 3.6 5.2 6v5.2c0 4.4 2.8 7.6 6.8 9.2 4-1.6 6.8-4.8 6.8-9.2V6z"/><path d="m9 11.9 2.2 2.2 4-4.4"/>',
  moon: '<path d="M19.8 14.4A8.2 8.2 0 1 1 10.500 4a6.700 6.700 0 0 0 9.300 10.400z"/><path d="M17 3.600c.3 1.600 1 2.300 2.600 2.600-1.600.3-2.300 1-2.600 2.600-.3-1.600-1-2.300-2.600-2.600 1.600-.3 2.300-1 2.600-2.600z"/>',
};
/** 모서리가 둥근 네모 안의 그림. */
PD.app = (name) => `<span class="app" aria-hidden="true"><svg viewBox="0 0 24 24">${APPS[name]}</svg></span>`;
PD.glyph = (name) => `<svg class="glyph" viewBox="0 0 24 24" aria-hidden="true">${GLYPHS[name]}</svg>`;

/** 설정하는 차례대로: [그림, 이름, 하는 일, 안내 창에 쓰는 짧은 이름, 설정하는 데 걸리는 시간(어림한 분)]. 앞의 넷은 꼭 하는 것, 뒤의 둘은 고르는 것. */
const PARTS = [
  ["interests", say("내 관심사", "Your interests"), say("무엇을 찾을지 정해요", "Say what to look for"), say("관심사", "Interests"), 3],
  ["github", say("내 GitHub", "Your GitHub"), say("날마다 새 논문을 찾아요", "Finds new papers every day"), "GitHub", 3],
  ["gmail", say("내 Gmail", "Your Gmail"), say("찾은 논문을 메일로 보내요", "Mails you what it found"), "Gmail", 3],
  ["inbox", say("내 메일함", "Your inbox"), say("고른 시각에 도착해요", "Mail arrives when you like"), say("메일함", "Inbox"), 5],
  ["alarm", say("알람", "Alarm"), say("GitHub 를 제시간에 깨워요", "Wakes GitHub on time"), say("알람", "Alarm"), 5],
  ["ai", say("AI 요약", "AI summaries"), say("찾은 논문에 점수와 요약을 달아요", "Adds scores and summaries"), "AI", 10],
];
const BASIC = 4;                                                  // 꼭 하는 곳의 수
const about = (minutes) => say(`약 ${minutes}분`, `about ${minutes} min`);
/** 그림에 적는 시간. 프로그램이 도는 시간으로 읽히지 않게, 언제나 '설정'을 앞에 붙인다. */
const setting = (minutes) => say(`설정 약 ${minutes}분`, `Setup: about ${minutes} min`);
const boxes = [];                                                // 표시를 옮길 그림들
let last = [undefined, () => false, []];                         // 마지막으로 옮긴 표시

const part = ([name, title, does], n) => `<li class="part at-${name}" data-part="${n}">${PD.app(name)}<div><b>${n < BASIC ? `<i class="no">${n + 1}</i>` : ""}${title}</b><u>${say("지금 여기", "You are here")}</u><span>${does}</span><em></em></div></li>`;
const some = (from, to) => PARTS.slice(from, to).map((p, n) => part(p, from + n)).join("");
const line = (from, to) => `<ol class="line">${some(from, to)}</ol>`;
const more = () => `<div class="more"><h3>${say("더하면 좋은 것 <small>(선택)</small>", "Good to add <small>(optional)</small>")}</h3><ul>${some(BASIC, PARTS.length)}</ul></div>`;
const whole = () => `<h2>${say("PaperDigest 는 이렇게 움직여요", "How PaperDigest works")}</h2>
    <p class="legend"><span class="before">${say("<i>번호 차례대로 하나씩 설정해요.</i> <i>한 번만 하면, 그다음은 날마다 저절로 움직여요.</i>", "<i>Set up the parts one by one, in the order of the numbers.</i> <i>After that, it runs by itself every day.</i>")}</span><span class="after">${say("<i>꼭 하는 것은 모두 이어졌어요.</i> <i>이제 날마다 저절로 움직여요.</i>", "<i>The basic parts are all connected.</i> <i>Now it runs by itself every day.</i>")}</span></p>${line(0, BASIC)}${more()}
    <p class="walls">${PD.glyph("lock")}<span>${say("<i>AI 말고는 모두 내 계정 안에 있어요.</i> <i>제작자에게 이어진 곳은 없어요.</i>", "<i>All of it is inside your own accounts, except the AI.</i> <i>Nothing leads to the developer.</i>")}</span></p>`;

function made(tag, className, html) {
  const el = document.createElement(tag);
  el.className = className; el.innerHTML = PD.tie(html);
  return el;
}
/** 그림 하나의 표시를 옮긴다. 꼭 하는 네 곳이 다 이어지면 줄 전체가 밝아진다. */
function paint(box, now, done, values) {
  box.dataset.state = [...Array(BASIC).keys()].every(done) ? "after" : "before";
  for (const li of box.querySelectorAll("[data-part]")) {
    const n = Number(li.dataset.part), text = done(n) ? values[n] || "" : setting(PARTS[n][4]), value = li.querySelector("em");
    li.classList.toggle("now", n === now); li.classList.toggle("done", done(n));
    if (n === now) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    if (value && value.textContent !== text) value.textContent = text;
  }
  return box;
}
const kept = (box) => { boxes.push(box); return box; };

PD.map = {
  big: () => kept(made("section", "map", whole())),
  /** 작은 그림을 누르면 나오는 전체 그림. 지금 표시 그대로 한 번 그린다. */
  whole: () => paint(made("div", "map", whole()), ...last),

  /** 첫 화면의 그림: 어떻게 움직이는지만. 번호와 시간은 없고, 내가 한 번 하는 일과 날마다 저절로 되는 일을 나누어 보인다. */
  plain: () => `<div class="map plain"><div class="zones"><div><h3>${say("처음 한 번", "Once, at the start")}</h3>${line(0, 1)}</div><div><h3>${say("그다음은 날마다 저절로", "Then every day, by itself")}</h3>${line(1, BASIC)}</div></div>${more()}</div>`,

  /** 안내의 맨 위에 놓는 작은 그림. 누르면 open: 큰 그림이 보이지 않는 휴대전화와 떠 있는 창에서도 전체 그림을 볼 수 있다. */
  mini(open) {
    const box = made("div", "mini", `<ol>${PARTS.map(([name, , , short], n) => `<li class="at-${name}" data-part="${n}">${PD.app(name)}<b>${short}</b></li>`).join("")}</ol><button type="button" aria-label="${say("전체 그림 보기", "See the whole picture")}"></button>`);
    box.querySelector("button").addEventListener("click", open);
    return kept(box);
  },

  /** 첫 화면에 적는 설정 시간: 꼭 하는 네 곳을 더한 것(5분 단위로)과, 고르는 것 하나씩. 메일함에서 고르는 최대 논문 수(약 1분)는 기본 설정에 넣어 센다. */
  basic: about(Math.ceil(PARTS.slice(0, BASIC).reduce((sum, p) => sum + p[4], 0) / 5) * 5),
  times: PARTS.map(([name, title, , , minutes], n) => [name, n < BASIC ? title : say(`${title} (선택)`, `${title} (optional)`), about(minutes), n >= BASIC]),

  /** now 번째를 '지금'으로, done(n) 이 참인 곳을 '끝남'으로 (다시 고치러 온 곳은 둘 다일 수 있다). 끝난 곳에는 정해진 것(낱말, 주소)을, 아직이면 설정하는 데 걸리는 시간을 적어 둔다. */
  show(now, done, values = []) {
    last = [now, done, values];
    for (const box of boxes) paint(box, ...last);
  },
};

/** 첫 화면의 그림: 안내와 진짜 창이 나란히 놓인 모습. guide 는 안내가 놓이는 쪽(left, right). */
PD.sideBySide = (guide) => {
  const at = guide === "right" ? { site: 26, tip: 392 } : { site: 194, tip: 26 };
  return `<svg class="pair" viewBox="0 0 560 330" role="img" aria-label="${say("진짜 GitHub 창과 안내 창이 나란히 있는 모습", "The real GitHub window and the guide, side by side")}">
    <defs><linearGradient id="dawn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#161828"/><stop offset="1" stop-color="#332f74"/></linearGradient></defs>
    <g transform="translate(${at.site} 26)"><rect width="340" height="278" rx="18" fill="#fff"/><path d="M18 0h304a18 18 0 0 1 18 18v20H0V18A18 18 0 0 1 18 0z" fill="#ececf0"/><circle cx="20" cy="19" r="5" fill="#ff6058"/><circle cx="37" cy="19" r="5" fill="#ffbd2e"/><circle cx="54" cy="19" r="5" fill="#28ca41"/><rect x="78" y="9" width="184" height="20" rx="10" fill="#fff"/>
      <text x="28" y="78" class="t">${say("진짜 GitHub 와 Google 창", "The real GitHub or Google")}</text><path d="M32 106h230M32 128h176M32 150h204" stroke="#e8e8ed" stroke-width="9" stroke-linecap="round"/>
      <rect x="210" y="216" width="102" height="34" rx="8" fill="#1f883d"/><path d="M236 233h50" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity=".9"/></g>
    <g transform="translate(${at.tip} 26)"><rect width="142" height="278" rx="18" fill="url(#dawn)" stroke="#fff" stroke-opacity=".16"/><rect x="10" y="11" width="122" height="30" rx="11" fill="#fff" opacity=".12"/>
      <path d="M36 26h8" stroke="#8f89ff" stroke-width="2"/><path d="M61 26h8M86 26h8" stroke="#fff" stroke-opacity=".3" stroke-width="2"/><rect x="19" y="18" width="16" height="16" rx="4.6" fill="#483690"/><rect x="44.500" y="18" width="16" height="16" rx="4.6" fill="#5967e5"/><rect x="70" y="18" width="16" height="16" rx="4.6" fill="#fff" opacity=".26"/><rect x="95.500" y="18" width="16" height="16" rx="4.6" fill="#fff" opacity=".26"/>
      <text x="14" y="70" class="t on">${say("이 안내", "This guide")}</text><rect x="10" y="84" width="122" height="98" rx="14" fill="#fff" opacity=".12"/>
      <circle cx="26" cy="105" r="6" fill="#0071e3"/><circle cx="26" cy="133" r="6" fill="#0071e3"/><circle cx="26" cy="161" r="6" fill="#0071e3"/><path d="M42 105h70M42 133h52M42 161h62" stroke="#fff" stroke-opacity=".5" stroke-width="7" stroke-linecap="round"/>
      <rect x="10" y="234" width="122" height="32" rx="16" fill="#0071e3"/><path d="M48 250h46" stroke="#fff" stroke-width="6" stroke-linecap="round"/></g></svg>`;
};
})();
