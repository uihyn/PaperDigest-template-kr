/* 처음 보는 사람을 위한 설명.
   intro: 첫 화면. 무엇이 좋은지, 어떻게 움직이는지, GitHub 가 무엇인지, 내 정보는 누가 볼 수 있는지(privacy), 설정에 얼마나 걸리는지.
   trust, sheet: 연구 내용, 열쇠, 비밀번호를 부탁하는 화면에서 보여 주는 세 마디와, 누르면 나오는 설명 (할 수 있는 일, 없는 일, 두는 곳, 끊는 법).
   여기 적는 말은 프로그램이 정말로 하는 일과 같아야 한다. 권한(app.js 의 address)이나 하는 일(inbox.py, morning-alarm.gs), 연결하는 곳이 바뀌면 여기도 고친다. */
(function () {
"use strict";
const PD = window.PD, say = PD.say;
const TOKENS = "https://github.com/settings/personal-access-tokens", REPO = `https://github.com/${document.documentElement.dataset.template}`;
/** 사용법의 '개인정보와 열쇠': 프로그램이 연결하는 곳이 모두 적혀 있다. */
const PRIVACY = `${REPO}/blob/main/${say("docs/사용법.md#개인정보와-열쇠", "docs/guide.md#privacy-and-keys")}`;

/** 처음 듣는 말: [그림, 말, 뜻] */
const WORDS = [
  ["moon", "GitHub", say("프로그램을 맡아 두었다가 정해진 시각에 대신 돌려 주는 무료 서비스예요. Microsoft 가 운영하고, 2억 명이 넘는 개발자가 써요.", "A free service that keeps programs and runs them for you at set times. It belongs to Microsoft and has more than 200 million developers.")],
  ["folder", say("저장소 (repository)", "Repository"), say("프로그램과 내 설정이 담기는 내 폴더예요. 비공개로 만들어서 나만 봐요.", "Your folder for the program and your settings. It is private, so only you can see it.")],
  ["key", say("열쇠 (token)", "Token"), say("이 안내가 설정을 대신 하도록 잠깐 빌려주는 출입증이에요. 하루 뒤에는 저절로 쓸 수 없게 돼요.", "A pass that you lend to this guide, so that it can do the setup for you. It stops working after a day.")],
  ["lock", say("비밀값 (secret)", "Secret"), say("메일 주소와 앱 비밀번호를 잠가 넣는 금고예요. 넣고 나면 나도 다시 볼 수 없어요.", "A safe for your mail addresses and the app password. Once they are in, not even you can read them again.")],
];

/* ---------------------------------------------------------------- 열쇠와 비밀번호마다 */

const MORE = say("더 알아보기", "Learn more"), CAN = say("할 수 있는 일", "It can"), CANNOT = say("할 수 없는 일", "It cannot"), KEPT = say("두는 곳", "Where it is kept"), END = say("끊는 법", "How to end it"), TRY = say("직접 확인하기", "Check it yourself");
const STOP = ["bin", END, say("GitHub 에서 알람용 열쇠를 지우면 바로 힘을 잃어요. 알람은 Google 의 트리거 목록에서 지워요.", "Delete its key on GitHub and the alarm can do nothing any more. The alarm itself is in your list of triggers at Google."),
              [say("GitHub 의 열쇠 목록", "Your keys on GitHub"), TOKENS], [say("Google 의 트리거 목록", "Your triggers at Google"), "https://script.google.com/home/triggers"]];
/** 이름: 세 마디([그림, 말])와, 펼친 설명(그림, 제목, [그림, 머리말, 설명, 여는 곳([말, 주소])…], 맺는 말과 여는 곳) */
const SHEETS = {
  github: { app: "github", title: say("GitHub 가 처음이세요?", "New to GitHub?"), lead: say("코딩은 하지 않아요. 알아 둘 말은 네 개뿐이에요.", "There is no coding. These four words are all you need."), rows: WORDS },
  mine: {
    points: [["folder", say("내 저장소에만 있어요", "Only in your repository")], ["unseen", say("제작자도 볼 수 없어요", "Not even the developer sees it")], ["yes", say("직접 확인할 수 있어요", "You can check it yourself")]],
    app: "interests", title: say("내 연구 내용은 누가 보나요?", "Who can see your research?"),
    rows: [["folder", say("나", "You"), say("내 GitHub 의 비공개 저장소에 저장돼요. 나만 열 수 있어요.", "It is saved in a private repository of your own GitHub. Only you can open it.")],
           ["no", say("제작자와 다른 사람", "The developer and other people"), say("볼 수 없어요. 내 저장소에 들어올 수 없고, 프로그램이 제작자에게 보내는 것도 없어요.", "They cannot see it. They have no way into your repository, and the program sends nothing to the developer.")],
           ["search", say("논문 검색 사이트", "Paper search sites"), say("찾을 낱말과 연구자 이름만 받아요. 내 이름이나 메일 주소는 보내지 않아요.", "They get only the search words and the researchers to look for, never your name or mail address.")],
           ["chat", say("내가 고른 AI", "The AI you choose"), say("맡긴 것은 읽어요. 그것을 학습에 쓰는지는 그 AI 의 설정에서 고를 수 있어요.", "It reads what you give it. Whether it may learn from that is a setting of that AI.")],
           ["yes", TRY, say("설정이 끝나면 시크릿 창에서 내 저장소 주소를 열어 보세요. 내가 아닌 사람에게는 없는 페이지(404)로 보여요.", "After the setup, open the address of your repository in an incognito window. Anyone who is not you only gets 404, page not found.")]],
    end: say("프로그램이 연결하는 곳은 사용법에 모두 적혀 있어요. ", "The guide lists every address the program connects to. "), see: [say("모두 보기", "See the list"), PRIVACY],
  },
  key: {
    points: [["folder", say("이 저장소만 열려요", "Opens one repository")], ["time", say("하루 뒤 끝나요", "Ends after a day")], ["unseen", say("저장하지 않아요", "Never saved")]],
    app: "github", title: say("이 열쇠로 할 수 있는 일", "What this key can do"),
    rows: [["yes", CAN, say("PaperDigest 저장소에 내 설정을 저장하고, 메일을 보내 봐요.", "Save your settings in the PaperDigest repository and send a mail to try them.")],
           ["no", CANNOT, say("다른 저장소나 내 계정은 바꾸지 못하고, 로그인 비밀번호도 몰라요.", "Change your other repositories or your account, or know your password.")],
           ["unseen", KEPT, say("이 창 안에만 있어요. 창을 닫으면 사라지고, GitHub 에만 보내요.", "Only in this window. It is gone when you close it, and it is sent only to GitHub.")],
           ["bin", END, say("하루 뒤 저절로 끝나요. 설정을 마치고 바로 지워도 돼요.", "It ends by itself after a day. You can also delete it right after the setup."), [say("GitHub 의 열쇠 목록", "Your keys on GitHub"), TOKENS]]],
  },
  app: {
    points: [["key", say("진짜 비밀번호가 아니에요", "Not your real password")], ["lock", say("잠가서 내 저장소에만", "Locked in your repository")], ["bin", say("지우면 바로 끊겨요", "Delete it to end it")]],
    app: "gmail", title: say("앱 비밀번호는 이런 거예요", "What an app password is"),
    rows: [["key", say("무엇인가요?", "What it is"), say("Google 이 만들어 주는 여분의 열쇠예요. 진짜 비밀번호는 알려 주지 않아도 돼요.", "A spare key that Google makes for you, so that you never give away your real password.")],
           ["mail", say("어디에 쓰나요?", "What it is used for"), say("논문 메일을 보내는 데 써요. 다른 주소로 받으면, 그 주소에서 온 부탁 메일만 열어 봐요.", "For sending the paper mails. If you get them at another address, the program also opens requests from that address, and no other mail.")],
           ["lock", KEPT, say("내 저장소의 잠긴 금고예요. 나도, 제작자도 다시 볼 수 없어요. 이 16자리를 알면 그 Gmail 을 쓸 수 있으니, 다른 데 적어 두지는 마세요.", "The locked safe of your repository. Neither you nor the developer can read it again. These 16 letters open that Gmail, so do not write them down anywhere else.")],
           ["bin", END, say("Google 에서 지우면 바로 끊겨요. Google 비밀번호를 바꿔도 지워져요.", "Delete it at Google and it stops at once. Changing your Google password deletes it, too."), [say("내 앱 비밀번호 목록", "Your app passwords"), "https://myaccount.google.com/apppasswords"]]],
    end: say("마음이 쓰이면 논문 메일만 보낼 Gmail 을 새로 만드세요. 내 메일과 완전히 나뉘어요.", "Uneasy? Make a new Gmail just for the paper mails. It is fully separate from your own mail."),
  },
  alarm: {
    points: [["bell", say("깨우는 일만 해요", "Only wakes GitHub")], ["person", say("내 Google 에만 있어요", "Kept in your Google")], ["bin", say("지우면 바로 멈춰요", "Delete it to end it")]],
    app: "alarm", title: say("알람이 하는 일", "What the alarm does"),
    rows: [["bell", say("하는 일", "What it does"), say("날마다 내 저장소를 한 번 깨워요. 그것뿐이에요.", "It wakes your repository once a day. That is all.")],
           ["no", CANNOT, say("내 메일과 파일은 보지 못하고, 저장소에 든 것도 바꾸지 못해요.", "See your mail or files, or change anything in your repository.")],
           ["person", KEPT, say("알람도, 알람용 열쇠도 내 Google 계정 안에만 있어요.", "The alarm and its key are only in your own Google account.")],
           STOP],
  },
  allow: {
    points: [["mail", say("메일은 못 봐요", "Cannot see your mail")], ["folder", say("파일은 못 봐요", "Cannot see your files")], ["bell", say("깨우는 일만 해요", "Only wakes GitHub")]],
    app: "alarm", title: say("Google 에 허락하는 것", "What you allow in Google"),
    rows: [["yes", say("허락하는 두 가지", "Two things you allow"), say("GitHub 에 연결하기, 그리고 내가 없을 때도 날마다 울리기.", "Connecting to GitHub, and ringing every day while you are away.")],
           ["no", CANNOT, say("Gmail, Drive, 연락처는 볼 수 없어요. 허락하는 목록에 없어요.", "See your Gmail, Drive or contacts. They are not on the list you allow.")],
           ["shield", say("왜 '안전하지 않음'이라고 나오나요?", "Why does it say \"unsafe\"?"), say("Google 이 심사한 앱이 아니라는 뜻이에요. 방금 내가 붙여 넣은 내 알람이라 심사를 받지 않은 거예요.", "It means that Google has not reviewed this app. It is your own alarm, which you have just pasted, so nobody reviewed it.")],
           STOP],
  },
  ai: {
    app: "ai", title: say("AI 가 보는 것", "What the AI sees"),
    rows: [["yes", say("보는 것", "What it sees"), say("내가 고른 PaperDigest 저장소 하나예요. 내 관심사와 그날의 논문을 읽고, 요약을 거기에 저장해요.", "One repository, PaperDigest, which you pick. It reads your interests and the papers of the day, and saves the summaries there.")],
           ["no", say("보지 않는 것", "What it does not see"), say("내 메일, 메일 주소와 비밀번호, 그리고 내가 고르지 않은 저장소예요.", "Your mail, your addresses and passwords, and any repository that you did not pick.")],
           ["person", say("더 내는 돈", "Extra cost"), say("없어요. 이미 쓰는 AI 계정 안에서 움직여요.", "None. It works inside the AI account you already have.")],
           ["bin", END, say("AI 에 만든 예약 작업을 지우면 멈춰요. 논문 메일은 요약 없이 계속 와요.", "Delete the scheduled task in your AI and it stops. The paper mails keep coming without summaries.")]],
  },
};

const outside = ([label, url]) => `<a class="link go" href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
const rowOf = ([glyph, head, text, ...links]) => `<li>${PD.glyph(glyph)}<div><b>${head}</b><p>${text}</p>${links.map(outside).join("")}</div></li>`;

/** 할 일 아래에 놓는 세 마디. 누르면 sheet(name) 이 열린다. */
PD.trust = (name) => PD.tie(`<button type="button" class="trust"><span class="points">${SHEETS[name].points.map(([glyph, text]) => `<span>${PD.glyph(glyph)}${text}</span>`).join("")}</span><span class="link go">${MORE}</span></button>`);
PD.sheet = (name) => {
  const { app, title, lead, rows, end, see } = SHEETS[name];
  return PD.tie(`<div class="page">${PD.app(app)}<h2>${title}</h2>${lead ? `<p class="lead">${lead}</p>` : ""}<ul class="rows">${rows.map(rowOf).join("")}</ul>${end ? `<p class="end">${end}${see ? outside(see) : ""}</p>` : ""}</div>`);
};

/* ---------------------------------------------------------------- 내 정보는 누가 볼 수 있나 (메일 맨 아래의 '왜 그런지 보기'가 여는 곳) */

/** 내 계정 바깥의 세 곳: [이름, 그림, 이름표, 내게서 나가는 것, 들어오는 것, 한마디]. 나가는 것이 없으면 "" */
const OUTSIDE = [
  ["", PD.app("papers"), say("논문 검색 사이트", "Paper search sites"), say("찾을 낱말, 연구자 이름, 논문과 학술지 번호", "Search words, researchers, paper and journal IDs"), say("새 논문", "New papers"), say("누가 찾는지는 알 수 없어요", "They cannot tell who is asking")],
  ["opt", PD.app("ai"), say("내가 고른 AI", "The AI you choose"), say("관심사와 논문", "Interests and papers"), say("점수와 요약", "Scores and summaries"), say("요약을 맡겼을 때만 읽어요", "It reads them only if you ask for summaries")],
  ["maker", `<span class="app" aria-hidden="true">${PD.glyph("person")}</span>`, say("제작자", "The developer"), "", say("프로그램 복사본, 처음 한 번", "A copy of the program, once"), say("받는 것이 없어 아무것도 알 수 없어요", "Gets nothing, so knows nothing")],
];
/** 주장마다 까닭과, 직접 확인하는 법. */
const PROOFS = [
  ["unseen", say("연구 내용은 나만 볼 수 있어요", "Only you can see your research"), say("적은 것과 찾은 논문은 내 비공개 저장소에, 메일은 내 Gmail 에만 있어요. 프로그램에는 제작자에게 보내는 기능이 없어요.", "What you write and the papers it finds stay in your private repository, and the mails stay in your Gmail. Nothing in the program sends anything to the developer."),
    say("시크릿 창에서 내 저장소 주소를 열어 보세요. 내가 아닌 사람에게는 없는 페이지(404)로 보여요.", "Open the address of your repository in an incognito window. Anyone who is not you only gets 404, page not found.")],
  ["mail", say("메일에는 아무도 끼어들 수 없어요", "Nobody can interfere with your mails"), say("프로그램은 내 계정에 복사된 내 것이라, 제작자는 고치거나 멈출 수 없어요. 메일은 내 Gmail 에서 내가 적은 주소로만 나가요.", "The program is your own copy, so the developer can neither change nor stop it. The mails go from your Gmail only to the addresses you entered."),
    say("Gmail 의 보낸편지함을 열어 보세요. 프로그램이 보낸 메일이 모두 남아 있어서, 모르는 메일이 나갔다면 바로 보여요.", "Open the Sent folder of that Gmail. Every mail the program sends is kept there, so a mail you do not know about would show up.")],
  ["key", say("이 페이지에 적은 것도 새지 않아요", "What you type here does not leak"), say("이 페이지는 GitHub 와 논문 검색 사이트에만 연결돼요. 다른 곳은 브라우저가 막아요. 제작자는 누가 다녀갔는지도 알 수 없어요.", "This page can connect only to GitHub and the paper search site. The browser blocks everything else. The developer cannot even tell who was here."),
    say("개발자 도구(F12)의 네트워크 탭을 켜고 설정해 보세요. 연결한 주소가 하나도 빠짐없이 나와요.", "Open the Network tab of the developer tools (F12) while you do the setup. It shows every address this page connects to.")],
  ["chat", say("AI 는 맡긴 것만 읽어요", "AI reads only what you give it"), say("점수를 매기려면 관심사와 논문을 읽어야 해요. 메일 주소와 비밀번호는 볼 수 없고, 맡기지 않으면 아무것도 가지 않아요.", "To score papers it has to read your interests. It cannot see your addresses or passwords, and without summaries nothing goes to an AI."),
    say("맡긴 내용을 학습에 쓰는지는 그 AI 의 설정에서 확인하고 바꿀 수 있어요.", "The settings of your AI show whether it may learn from what you give it, and let you change that.")],
];
const spoken = (word) => `<b class="said">${word}</b>`;                // 화살표가 하는 말. 그림에서는 숨고, 화면을 읽어 주는 프로그램과 좁은 화면에서 나온다
const flow = () => `<div class="flow">
    <div class="inside"><p>${PD.glyph("lock")}${say("내 계정 안. 나만 열 수 있어요", "Inside your accounts. Only you can open them")}</p>
      <ol><li class="at-github">${PD.app("github")}<div><b>${say("내 GitHub", "Your GitHub")}</b><span>${say("관심사, 찾은 논문, 점수", "Interests, papers, scores")}</span></div></li><li class="step at-github"><span>${say("논문 메일", "Paper mail")}</span></li>
        <li class="at-gmail">${PD.app("gmail")}<div><b>${say("내 Gmail", "Your Gmail")}</b><span>${say("메일을 보내요", "Sends the mail")}</span></div></li><li class="step at-gmail"></li>
        <li class="at-inbox">${PD.app("inbox")}<div><b>${say("내 메일함", "Your inbox")}</b><span>${say("메일이 도착해요", "The mail arrives")}</span></div></li></ol></div>
    <ul class="outside">${OUTSIDE.map(([name, icon, title, out, into, note]) => `<li class="${name}"><p class="out${out ? "" : " none"}">${out ? spoken(say("내게서 나가는 것: ", "Goes out: ")) + out : PD.glyph("no") + say("나가는 것이 없어요", "Nothing goes out")}</p><p class="into">${spoken(say("들어오는 것: ", "Comes in: "))}${into}</p><div>${icon}<div><b>${title}</b><span>${note}</span></div></div></li>`).join("")}</ul>
  </div>`;
const privacy = () => `<section class="safe" id="privacy"><h2>${say("제작자도<br>볼 수 없게 만들었어요.", "Not even its developer<br>can see your data.")}</h2>
    <p class="lead">${say("내 정보와 연구 내용을 볼 수 있는 사람은 나뿐이에요. 메일을 보내는 데 끼어들 수 있는 사람도 없어요. 밖으로 오가는 것은 이 그림이 전부예요.", "You are the only person who can see your information and your research, and nobody can interfere with your mails. This drawing shows everything that goes in and out.")}</p>
    ${flow()}<p class="fine">${say("GitHub 와 Google 은 내 계정을 맡아 두는 회사예요. 파일이나 메일을 맡길 때와 같아요.", "GitHub and Google are the companies that keep your accounts, just like your other files and mail.")}</p>
    <h3 class="ask">${say("왜 그런지, 어떻게 확인하는지", "Why, and how to check it")}</h3>
    <ul class="proofs">${PROOFS.map(([glyph, claim, why, check]) => `<li>${PD.glyph(glyph)}<h4>${claim}</h4><p>${why}</p><p class="try"><b>${TRY}</b>${check}</p></li>`).join("")}</ul>
    <p class="see">${outside([say("프로그램이 연결하는 곳과 코드 모두 보기", "See every address the program connects to, and the code"), PRIVACY])}</p></section>`;

/* ---------------------------------------------------------------- 첫 화면 */

/** 버전(마지막으로 고친 날)과 제작자 연락처 한 줄. 모든 메일의 맨 끝에 있는 것(render.py 의 made_by)과 같은 말이다. */
PD.made = ({ version, contact }) => `<p class="made">${say(`버전 ${version.replace(/-/g, ".")} · 제작자 연락처`, `Version ${version} · Contact:`)} <a href="mailto:${contact}?subject=PaperDigest">${contact}</a></p>`;

/** made: 맨 아래에 놓을 버전과 연락처. floats: 안내를 옆에 띄울 수 있는지. blocked: 시작할 수 없는 곳(미리보기 안)이면 시작 버튼 자리에 놓을 말. aside: 휴대전화에 하는 말. */
PD.intro = ({ floats, made, blocked = "", aside = "" }) => {
  const begin = (more = "") => blocked ? `<p class="tell warn"><span>${blocked}</span></p>${more}` : `<button type="button" class="pill" data-act="begin">${say("시작하기", "Get started")}</button>${more}`;
  const tile = (name, title, text, top = "") => `<li class="tile ${name}">${top}<h3>${title}</h3><p>${text}</p></li>`;
  const facts = [["shield", say("로그인 비밀번호는 묻지 않아요", "It never asks for your login passwords"), say("GitHub 와 Google 로그인은 진짜 창에서만 해요. 이 안내는 그 창을 볼 수 없어요.", "You sign in only in the real GitHub and Google windows. This guide cannot see them.")],
    ["key", say("열쇠는 필요한 만큼만", "Keys open only what is needed"), say("만드는 열쇠는 저장소 하나만 열어요. 무엇을 할 수 있는지 그 화면에서 보여 드려요.", "Each key you make opens one repository, and the guide shows you what it can do.")],
    ["bin", say("언제든 그만둘 수 있어요", "Stop whenever you like"), say("앱 비밀번호를 지우면 메일이 멈춰요. 저장소를 지우면 기록까지 모두 사라져요.", "Delete the app password and the mails stop. Delete the repository and everything goes, records included.")]];
  const time = ([name, title, minutes]) => `<li class="at-${name}">${PD.app(name)}<b>${title}</b><span>${minutes}</span></li>`;
  return PD.tie(`
  <nav class="bar"><span class="brand"><img src="setup/plane.svg" alt="">PaperDigest</span>${blocked ? "" : `<button type="button" class="link" data-act="settings">${say("설정 바꾸기", "Change settings")}</button><button type="button" class="pill" data-act="begin">${say("시작하기", "Get started")}</button>`}</nav>
  <section class="hero">
    <h1>${say("매일 아침, 내 분야<br>새 논문이 메일로.", "New papers in your field, <br>in your inbox every morning.")}</h1>
    <p class="lead">${say("PaperDigest 가 대신 찾아서, 고른 시각에 보내 드려요. 무료예요.", "PaperDigest searches for you and mails you at the time you choose. It is free.")}</p>
    <div class="acts">${begin(`<button type="button" class="link go" data-act="mail">${say("어떤 메일이 오나요?", "What does the mail look like?")}</button>`)}</div>
    <p class="fine">${aside || say(`이 페이지가 설정을 하나씩 도와줘요. 한 번만 하면 되고, ${PD.map.basic} 걸려요.`, `This page helps you set it up, step by step. You do it once, and it takes ${PD.map.basic}.`)}</p>
    <figure class="morning"><div class="alert"><img src="setup/plane.svg" alt=""><b>${say("논문 알리미", "PaperDigest")}</b><time>${say("오전 7:00", "7:00 AM")}</time><p><b>${say("일일 새 논문 4편", "Daily new papers: 4")}</b></p><p>PINK1 activity sets the pace of mitophagy in human neurons</p></div>
      <figcaption>${say("예시 화면이에요", "An example")}</figcaption></figure>
  </section>
  <section class="why"><h2>${say("찾는 일은 맡기고,<br>읽기만 하세요.", "Leave the searching to it.<br>You just read.")}</h2>
    <ul class="tiles">
      ${tile("free", say("AI 요약만 빼고 모두 무료예요", "All free, except AI summaries"), say("논문 찾기도, 메일도, 프로그램도요. 광고도 없어요. AI 요약은 이미 쓰는 AI 구독이나 무료 채팅으로 받아요.", "The search, the mails and the program, without ads. Summaries use the AI plan you already have, or a free chat."), `<strong>${say("0원", "$0")}</strong>`)}
      ${tile("night", say("컴퓨터는 꺼 두세요", "Turn your computer off"), say("GitHub 의 컴퓨터가 날마다 대신 찾아요. 내 컴퓨터에 까는 것은 없어요.", "GitHub's computers search for you every day. Nothing is installed on yours."), PD.app("github"))}
      ${tile("both", say("PubMed 와 bioRxiv 를 한 번에", "PubMed and bioRxiv together"), say("학술지 논문과 프리프린트를 같이 찾아요.", "It finds journal papers and preprints at once."), PD.app("papers"))}
      ${tile("best", say("맞는 논문이 맨 위에", "The best match on top"), say("내 낱말과 챙겨 보는 연구자로 점수를 매겨요. 주간부터 연간까지, 주목 논문만 따로 모아 주기도 해요.", "Papers are scored with your words and the researchers you follow. Top papers also come in a mail of their own, from weekly to yearly."), PD.app("interests"))}
      ${tile("any", say("쓰던 AI 그대로", "Keep the AI you use"), say("ChatGPT, Gemini, Claude 가운데 쓰는 것이 요약하고, 내 연구와 어떤 관련이 있는지 적어 줘요. 고르는 사람만 해요.", "ChatGPT, Gemini or Claude writes a summary and how each paper relates to your research. Only if you want it."), PD.app("ai"))}
      ${tile("change", say("언제든 다시 바꿔요", "Change it any time"), say("관심사와 연구 주제, 받는 시각, 논문 수를 메일 맨 아래의 '설정 바꾸기'에서 고쳐요.", "Your interests and topics, the time and the number of papers: press \"Change settings\" at the bottom of a mail."), PD.app("time"))}
      ${tile("mine", say("내 것은 나만 봐요", "Only you can see it"), say("제작자도, 다른 사람도 볼 수 없어요. 내 계정의 비공개 저장소에서만 움직여요. ", "Neither the developer nor anyone else can. It runs in a private repository of your own account. ") + `<button type="button" class="link go" data-act="privacy">${say("왜 그런지 보기", "See why")}</button>`, `<span class="app" aria-hidden="true">${PD.glyph("lock")}</span>`)}
    </ul></section>
  <section class="how"><h2>${say("알아서 찾고,<br>고른 시각에 보내요.", "It searches by itself<br>and mails when you like.")}</h2>${PD.map.plain()}</section>
  <section class="words"><div><h2>${say("GitHub 가 처음이어도<br>괜찮아요.", "New to GitHub?<br>That is fine.")}</h2><p class="lead">${SHEETS.github.lead}</p></div><ul class="rows">${WORDS.map(rowOf).join("")}</ul></section>
  ${privacy()}
  <section class="calmly"><ul class="facts3">${facts.map(([glyph, head, text]) => `<li>${PD.glyph(glyph)}<h3>${head}</h3><p>${text}</p></li>`).join("")}</ul></section>
  <section class="last"><h2>${say("설정은 한 번.<br>버튼만 따라 누르세요.", "Set it up once.<br>Just follow the buttons.")}</h2>
    <p class="lead">${floats ? say("작은 안내 창이 화면 옆에 떠서, 진짜 창에서 누를 곳을 하나씩 알려 줘요.", "A small guide floats at the side of your screen and shows you where to press in the real windows.")
      : aside ? say("진짜 창에서 누를 곳을 하나씩 알려 드려요.", "The guide shows you where to press in the real windows.")
      : say("안내가 왼쪽에서, 진짜 창에서 누를 곳을 하나씩 알려 줘요.", "The guide on the left shows you where to press in the real windows.")}</p>
    <div class="plan">${PD.sideBySide(floats ? "right" : "left")}
      <div class="times"><h3>${say("설정하는 데 걸리는 시간", "How long the setup takes")}</h3><ul>${PD.map.times.filter((t) => !t[3]).map(time).join("")}</ul>
        <p class="sum"><b>${say("기본 설정", "Basic setup")}</b><span>${PD.map.basic}</span></p><ul>${PD.map.times.filter((t) => t[3]).map(time).join("")}</ul></div></div>
    <div class="acts">${begin()}</div></section>
  <footer class="end"><p>${say("PaperDigest 는 누구나 코드를 볼 수 있는 무료 프로그램이에요.", "PaperDigest is a free program with public code.")}</p><p>${outside([say("코드 보기", "See the code"), REPO])} ${outside([say("글로 된 안내", "The written guide"), `${REPO}#readme`])}</p>${made}</footer>`);
};
})();
