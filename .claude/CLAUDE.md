# PaperDigest

관심 분야의 새 논문을 매일 찾아 메일로 보내고, 메일에 실을 논문의 평가·요약(일일·주간·월간·분기)은 사용자가 쓰는 AI(Claude, ChatGPT, Gemini)의 구독이나 채팅이 맡는 프로그램입니다.
처음 설정하는 안내(GitHub 를 처음 쓰는 사람용)는 클릭하며 설치하는 페이지(`docs/index.html`)와 저장소 첫 화면인 `README.md`, 설정한 뒤 찾아보는 설명은 `docs/사용법.md`,
평가·요약 절차는 `.claude/skills/paper-review/SKILL.md`, 관심사 채우기·검토·고치기는 `.claude/skills/interests/SKILL.md`,
학술지 IF 표를 해마다 고치는 절차는 `.claude/skills/journal-if/SKILL.md`.
이 파일과 절차는 어느 AI 로 일하든 같습니다. Codex 와 Antigravity 가 읽는 `.agents/` 에는 이 파일들로 보내는 짧은 글만 둡니다 (절차를 두 벌 두지 않음).

## 꼭 지킬 것
- Claude API 를 쓰지 않습니다 (사용자 결정). `anthropic` 패키지, API 키, API 호출 코드를 넣지 않습니다. 무료 서비스만 씁니다.
  ChatGPT 와 Gemini 도 같은 원칙으로, API 없이 구독의 예약 작업이나 채팅으로만 이어집니다.
- Claude, ChatGPT, Gemini 어느 것을 써도 점수·내 연구와의 관련성·평가까지 메일로 받을 수 있어야 합니다 (사용자 요청).
  한 AI 에서만 되는 기능을 더할 때는 다른 AI 를 쓰는 사람의 길도 함께 둡니다. 특정 AI 이야기가 아니면 메일·로그·안내에 'AI' 라고 씁니다.
- 메일 주소·비밀번호를 저장소 파일에 쓰지 않습니다. 비밀값은 GitHub Secrets(SMTP_USER, SMTP_PASSWORD, DIGEST_TO, 선택: INBOX_ALLOW)로만 받고 로그·오류 글에 찍지 않습니다.
- 표준 라이브러리만 씁니다 (Python 3.11 이상). Actions 와 AI 예약 작업이 설치 없이 `python3 -m paperdigest` 를 실행합니다.
- 사용자에게 보이는 글(로그, 메일, 문서)은 한국어로 쓰고, 영어판도 함께 씁니다 (아래 '두 말').
- 메일 창구는 받는 사람(DIGEST_TO, 또는 INBOX_ALLOW)에서 온, Gmail 인증 결과(맨 위 Authentication-Results)를 통과한 메일만 처리하고, 답장은 보낸 사람에게만 합니다. 기록·로그·커밋 메시지에 메일 주소·제목·본문을 남기지 않습니다 (Message-ID 해시만).

## 두 말 (한국어와 영어)
- 저장소는 셋이고 모두 같은 프로그램을 씁니다 (사용자 요청: 셋 다 늘 최신으로).
  `uihyn/PaperDigest`(주인이 쓰는 것, 고치는 일은 여기서만), `uihyn/PaperDigest-template-kr`(한국어 공유용), `uihyn/PaperDigest-template-en`(영어 공유용).
- 프로그램의 글(메일, 답장, 로그, AI 에게 주는 부탁)은 모두 `say("한국어", "English")` 로 나란히 적습니다 (`paperdigest/lang.py`). `config.toml` 의 `language` 가 고르고, 없으면 한국어입니다.
  한쪽만 적거나 섞이면 `tests/test_lang.py` 가 알려 줍니다. 읽는 곳(관심사의 제목과 괄호, 메일 창구의 줄)은 설정과 상관없이 두 말을 모두 알아듣습니다.
- `영어판/` 은 영어 공유용 저장소에만 들어갈 글(안내, 절차, 규칙, 자동 실행, 설정, 그림)이고, 거기서는 최상위에 놓입니다. 한국어 글을 고치면 `영어판/` 의 같은 글도 고치고
  `python3 tests/test_docs.py --write` 를 실행합니다. 안 고친 것이 있으면 `tests/test_docs.py` 가 알려 줍니다. (`영어판/` 이 없는 저장소에서는 할 일이 없습니다.)

## 구조
- `관심사.md`: 사용자가 고치는 관심사 (`paperdigest/interests.py` 가 읽음). `# 테마: 이름` 으로 나누면 테마마다 메일이 따로.
  `python3 -m paperdigest interests` 로 읽히는지와 Europe PMC 검색 수(8번 이하 권장)를 봄.
  연구자가 아는 것만 적으면 AI 가 interests 스킬(채팅은 `README.md` 3단계의 요청문)로 나머지를 채우고, 다 채운 관심사는 검토함.
  빈 양식은 `tests/fixtures/관심사-빈칸.md` (공유용 저장소의 `관심사.md`). 빈칸 줄(`- `)은 `interests.py`·`edit.py` 가 건너뜀.
- `config.toml`: 메일 시각, 메일마다 한 통의 최대 논문 수(`max_papers`, 처음 값 0 은 제한 없음), 카드로 보여 줄 편수(`max_cards`, 정기 메일은 `papers`), 일일 요약 편수(`[daily] summaries`, 0 이면 끔) (`paperdigest/config.py`). `timezone` 이 없으면 자동 실행 파일의 `timezone:` 줄을 읽음 (영어판).
- `paperdigest/europepmc.py`: 논문 찾기. Europe PMC 하나로 PubMed(MED)와 프리프린트(PPR)를 `FIRST_IDATE`(처음 색인된 날) 범위로 찾고,
  전문은 `FullText` 가 PMC(NCBI efetch 먼저, 안 되면 Europe PMC)·bioRxiv 에서 받음. 모은 뒤에 PMC 번호가 생기는 논문이 많아 `find_pmcids`(NCBI ID 변환기)로 하루 한 번 다시 확인함 (`run.refresh_pmcids`). 429·5xx·연결 끊김은 `SourceError(transient=True)`: 10·30·60초 쉬며 다시 묻고, 그래도 안 되면 검색식을 반씩 나눠 다시 찾음. 그래도 안 되면 `run.py` 는 경고(⚠)만 남기고 다음 실행에서 다시 모으며(하루 넘게 계속될 때만 하루 한 번 실패로 알림, 늦게 보내는 매일 메일엔 까닭 한 줄), `점검` 도 ⚠ 로만 표시. 모으기는 보내는 시각 7시간 전부터 (07:00 이면 0시. GitHub 예약 실행이 날마다 4~7시간 늦게 오기도 해서, 자정을 넘겨 도는 저녁 실행도 모으게 함).
- `paperdigest/match.py`: 관심사 점수 20점 만점 (키워드 제목 3 · 초록 1 을 더해 최대 10 · 주목 저자 5 · 연구 요약 유사도 최대 5), `(함께:)` `(예외:)` 조건.
  메일에는 `관심사 점수 13/20` 처럼 분수로, 카드 글의 관심사 키워드·주목 저자는 굵게(굵은 제목·결론은 형광펜) 보임 (`Matcher.marks`, `render.marked`).
- 메일에 싣는 차례 (사용자 요청, 2026-12-30): 점수가 높은 논문부터. AI 점수 순이고, AI 평가가 없으면 관심사 점수 순.
  처음에는 논문 수에 제한이 없고 (사용자 결정), `max_papers` 를 정한 사람의 메일만 그 수에서 끊음. 제목만 보이는 논문도 이 수에 넣고, 빠진 편수는 목록 끝에 한 줄로 알림 (`render.left_out`).
  추천하는 수(`config.SUGGESTED`, 설치 페이지는 `PD.SUGGESTED`)는 정하려는 사람에게 권하는 값일 뿐, 처음 값으로 쓰지 않음.
  주목 저자는 점수(5점)로만 위로 올라감. AI 가 낮게 매긴 주목 저자의 논문은 관련 논문 바로 다음에 카드로 보이며, 요약할 논문을 고르는 차례(`review.picks_of`)와 같음.
- 저자 소속·학술지 IF: `paperdigest/details.py` 가 논문을 모은 뒤에 찾음. 소속은 Europe PMC(학술지 논문)·Crossref(프리프린트)에서, `affiliation.py` 가 '기관, 나라' 로 줄여 보임.
  IF 는 `학술지-IF.md` 의 공식 값(`impact.py`), 표에 없는 학술지는 OpenAlex 의 인용 수와 PubMed 의 논문 수로 어림한 값(`impact.approximate`, `data` 갈래의 `journals.json`, `추정 IF` 로 표시). 덤이라 시간을 정해 두고 찾고,
  못 찾아도 메일은 그대로 보냄. 관심사 점수·AI 점수에는 넣지 않으며 `review start` 와 `ai/request.md` 에도 보이지 않음 (채팅용 첨부 파일에만 적음).
- `학술지-IF.md`: 공식 IF(Clarivate 의 유료 자료라 자동으로 못 받음)를 손으로 옮긴 표. 출판사 누리집의 값이나 서로 다른 두 곳에서 똑같이 확인한 값만 적고, 이름은 메일에 보이는 PubMed 약어로.
  매년 7월 1일에 AI 의 예약 작업이 journal-if 스킬대로 새 값을 찾아 PR 을 올리고 사용자가 합침 (예약은 저장소가 아니라 쓰는 AI 에 있음).
  7월 15일이 지나도 그대로면 메일 맨 아래에 알림이 나옴 (`impact.outdated`: 예약이 없거나, 안 돌았거나, PR 을 안 합쳤을 때). 저장소를 공개할 때는 표를 비움.
- 메일 제목은 메일 이름이 맨 앞: `일일 새 논문 4편 · 12월 18일`, `주간 주목 논문 3편 · 12월 14~20일`, 요약 전 후보는 `주간 주목 논문 후보 5편 · …`, 시험은 `[시험] …`.
  보낸 사람 이름은 `config.toml` 의 `sender_name` (기본 '논문 알리미').
- `paperdigest/run.py`: 한 번 실행에서 할 일 (모으기 → 전문 받기 → 07:00 매일 메일 → 정기 메일). 몇 번 실행해도 같은 일을 두 번 하지 않아야 합니다.
  매일 메일은 그때까지 온 AI 요약(`review.daily_results`)만 싣고 기다리지 않습니다. 작업 갈래로 늦게 온 일일 요약은 메일을 다시 보내지 않고 주간 메일이 이어 씁니다.
  main 에 늦게 온 답(사람이 붙여 넣었거나 저장을 허락한 것)은 `요약본` 메일을 한 번 더 보냅니다 (`send_daily_again`).
  정기 메일은 요즘 제때 요약을 보내오는 AI 가 있을 때만(`review.helper`) 저녁까지 기다리고, 없으면 아침에 후보 메일을 보냅니다.
- AI 요약이 오는 길은 셋이고, 메일의 `Claude 8/10` 같은 이름은 요약 파일의 `by` 에서 옵니다 (설정 없음).
  1. 저장소에서 명령을 돌리는 AI (Claude 예약 작업, Gemini 의 Antigravity): `review pending|collect|start|check` 로 `review/<이름>.json` 을 채워 작업 갈래(이름은 무엇이든)에 올림.
  2. GitHub 를 읽고 파일만 저장하는 AI (ChatGPT 예약 작업): Actions 가 실행할 때마다 새로 쓰는 `data` 갈래의 `ai/request.md` 를 읽고 `review/<날짜>.json` 을 main 에 저장.
  3. 무료 채팅: 요약 없이 나간 메일의 첨부 파일 `papers-for-ai-….txt` 를 올려 답을 받고, `메일용으로 줘` 로 받은 JSON 을 GitHub 화면에 붙여 넣음.
- `paperdigest/review.py`: 위의 명령과, 원격 갈래의 `review/*.json` 을 기록으로 옮기고 다 옮긴 갈래와 main 의 파일을 지우는 일 (`import_reviews`, `clean_up`).
  작업 갈래의 것은 엄격히 검사해(`validate`) 고칠 점이 있으면 갈래에 두고, main 의 답은 너그럽게 읽음(`answer.py`).
  일일(`daily-<날짜>`)은 4점 이상과 주목 저자의 논문을 최대 `summaries` 편(`max_papers` 를 넘지 않게) 요약하고, 정기 메일은 꼭 볼 논문만 (`picks_of`).
- `paperdigest/ask.py`: 2·3번 길의 부탁 글. '평가 기준'과 '요약 쓰는 법'은 `.claude/skills/paper-review/SKILL.md` 의 같은 제목에서 그대로 가져오므로 그 제목은 바꾸지 않음.
- `paperdigest/wake.py`: `review collect` — 새벽에 오늘 논문이 아직 안 모였으면 `gh` 로 Actions 를 깨우고 기다림 (모으기는 언제나 Actions 가 함). 2번 길의 AI 는 깨우지 못함.
- `paperdigest/render.py`, `mailer.py`: 메일 HTML·글(메일 창구 답장 포함), SMTP 보내기.
- 메일 창구: `paperdigest/inbox.py`(IMAP 으로 받은편지함 읽기, 보내는 계정으로만 받는 사람이면 열지 않음, 보낸 사람 확인, 관심사.md 를 원격 main 최신 위에 커밋, 답장), `mailcmd.py`(본문의 '키워드: …' 같은 줄 읽기), `edit.py`(관심사.md 모양을 지키며 줄 더하기·빼기), `lookup.py`('찾기': Europe PMC 바로 찾기). `tools/gmail-doorbell.gs`(초인종)는 새 메일이 오면, 그리고 아침마다(아래 아침 알람) Actions 를 깨우는 선택용 Apps Script.
- 아침 알람: `tools/morning-alarm.gs`. GitHub 예약 실행이 날마다 몇 시간씩 늦어서, 매일 06:45 무렵 Actions 를 깨우기만 하는 선택용 Apps Script 입니다. Google 은 정한 시각의 앞뒤 15분 안에 울리므로 보내는 시각 15분 전으로 맞추고, 프로그램이 보내는 시각까지 기다립니다 (`run.MAX_WAIT`).
  메일을 보는 권한이 필요 없어 초인종보다 달기 쉽고, 초인종에는 같은 알람이 들어 있습니다. 설치 페이지와 `README.md` 7단계가 다는 법을 알려 줍니다.
- 설치 페이지: `docs/index.html`(말마다 하나인 껍데기)과 `docs/setup/`(두 말이 함께 쓰는 코드와 그림). 공유용 저장소의 GitHub Pages 가 보여 주는 정적 페이지이고 서버가 없습니다.
  안내는 작은 창으로 화면 옆에 늘 떠 있고(Document Picture-in-Picture. Chrome·Edge, 안 되는 브라우저에서는 이 탭의 왼쪽), 진짜 GitHub·Google·AI 창은 그 옆 빈자리에 엽니다. 뒤의 탭에는 전체 구조 그림이 늘 그대로 있고, 지금 설정하는 곳의 표시만 옮깁니다.
  `app.js`(화면과 순서, 안내 창 띄우기, 열쇠로 대신 하는 일 `work`), `lib.js`(관심사 읽기·채우기, 비밀값 잠그기, GitHub 에 부탁하기. 화면과 상관없음), `map.js`(전체 구조 그림), `scenes.js`(GitHub·Google 창에서 할 일과 접어 둔 예시 그림. 그 화면이 바뀌면 여기만), `vendor/`(tweetnacl 1.0.3 그대로, 퍼블릭 도메인).
  복사해 주는 글(`docs/requests.js`)은 README.md, 빈 관심사 양식, `tools/morning-alarm.gs` 에서 옮겨 온 것이라 `python3 tests/test_docs.py --write` 로만 다시 만듭니다.
  자동 설정은 사용자가 그 저장소 하나에만, 하루 동안 쓰게 만든 GitHub 열쇠로 브라우저에서 곧바로 합니다. 열쇠와 앱 비밀번호는 창을 닫으면 사라지는 `secret` 에만 두고 저장·주소·기록·오류에 남기지 않습니다. 남의 코드나 다른 주소를 부르지 않습니다(CSP).
  이미 있는 관심사와 비밀값은 물어보고 바꿉니다. 열쇠 없이 직접 하는 길과, AI 를 쓰지 않거나 무료 계정만 있는 길도 끝까지 이어져야 합니다.
  첫 메일이 온 뒤에는 고르는 일 셋(최대 논문 수, 아침 알람, AI 요약)을 같은 크기의 질문으로 하나씩 묻고, 고른 사람만 따라 하게 합니다 (사용자 요청). 건너뛴 것은 마지막 화면에서 다시 고를 수 있습니다. 주소 끝에 `#alarm` 을 붙이면 이미 설치한 사람이 알람만 답니다.
  최대 논문 수는 정하려는 사람에게만 추천하는 수를 채워 보여 주고, 원하는 수로 바꾸게 합니다 (사용자 요청). 열쇠가 있으면 `config.toml` 의 그 숫자만 바꿔 저장하고(`PD.setMost`), 없으면 GitHub 화면에서 직접 바꾸게 합니다.
  알람에는 그 저장소의 실행만 다룰 수 있는 열쇠를 따로 만들어 씁니다. 이 열쇠도 `secret` 에만 두고, 사용자의 Google 에 붙여 넣을 글에만 넣습니다. 알람이 울렸는지는 GitHub 에 새로 생긴 실행을 보고 압니다.
  걸리는 시간은 `map.js` 의 `PARTS` 에 적은 어림값이고, 첫 화면(기본 설치와 고르는 일을 따로)과 구조 그림에 나옵니다. 최대 논문 수를 고르는 1분은 기본 설치에 넣어 셉니다.
  '지금 보내기'가 끝나면 `run.leave_result` 가 결과(`state.json` 의 `last`: 보낸 메일 수, 찾은 논문 수, 못 보낸 까닭의 이름)를 곧바로 올리고, 페이지가 그것을 읽어 다음에 할 일을 보여 줍니다.
- 실행 기록은 `data` 갈래에 있습니다 (Actions 가 `.data/` 에 붙여 씀). main 에는 기록을 커밋하지 않고, 손으로 고치지 않습니다.
  main 의 `review/` 에 저장된 답은 Actions 가 곧 옮기고 지웁니다.

## 안내 문서
- 읽는 사람은 GitHub 를 처음 쓰는 연구자입니다. 공유용 저장소를 본떠(Use this template) 자기 것으로 쓰므로, 안내에 한 사람만의 사정을 적지 않습니다.
- 사용자는 글을 잘 읽지 않고 버튼을 누릅니다 (동료들의 의견, 2026-12-29). 그래서 첫 안내는 설치 페이지이고, 거기에는 한 화면에 할 일 하나, 짧은 말, 큰 버튼 하나만 둡니다. 설명을 더하고 싶으면 글 대신 그림이나 자동으로 되는 일로 바꿉니다.
- 설치 페이지에서 지킬 것 (써 본 사용자의 의견, 2026-12-29): 첫 화면에 무엇을 위한 페이지인지, 왜 필요한지, 어떻게 쓰는지, 각각 얼마나 걸리는지를 적습니다. 연습 모드를 두지 않고 진짜 창에서 따라 하게 합니다. 글자를 치거나 다음으로 갈 때 다른 곳을 다시 그리거나 움직이지 않습니다. 옆 창에서 할 일이 먼저면 버튼은 테두리만 있는 '했어요'이고, 붙여 넣는 칸은 복사한 뒤에만 보입니다.
- `README.md`: 저장소에 들어오면 바로 보이는 글은 이것 하나입니다. 맨 위에 설치 페이지를 여는 버튼이 있고, 그 아래는 같은 일을 글로 적은 안내입니다. 최상위 폴더에 다른 안내 문서를 두지 않습니다 (무엇부터 읽을지 헷갈림).
  단계마다 질문을 하고 답(👉 접기)을 고르면 그 사람이 할 칸만 보이게 합니다. 이미 있는 계정을 쓰는 사람에게 새로 만들라고 하지 않습니다.
  쓰는 AI 도 묻습니다: 한 AI 를 쓴다고 여기지 않고, 고른 AI 의 칸만 보이게 합니다. 무료 계정만 있는 사람의 길도 둡니다.
  칸 하나에 할 일 하나, 누를 버튼은 굵게, 곧바로 여는 링크를 붙이고, 단계마다 '다음으로 가도 되는 모습'(✅)을 적습니다. 긴 설명은 '막히면' 접기나 `docs/사용법.md` 로 보냅니다.
- 내 저장소의 화면은 `../../settings/…` (docs 안에서는 `../../../settings/…`) 처럼 상대 주소로 적습니다. 본뜬 저장소에서 열면 그 저장소로 이어집니다.
- 파일 안의 네모 칸은 눌리지 않아서, 3단계부터를 눌리는 칸으로 옮긴 이슈 양식(`.github/ISSUE_TEMPLATE/setup.md`)이 있습니다. 손으로 고치지 말고 `python3 tests/test_docs.py --write` 로 다시 만듭니다.
- 메일 그림(`.github/메일-예시.png`)은 `preview/example.html` 의 위쪽(가상의 논문 카드 하나)을 찍은 것입니다. 메일 모양이 크게 바뀌면 다시 찍습니다.
- GitHub 화면 그림(`docs/그림/*.svg`)은 누를 곳만 간단히 그린 것이고 SVG 글이 원본입니다. GitHub 화면이 바뀌면 그 파일을 고치고, 그림의 번호는 README 의 ①②③ 과 맞춥니다. 체크리스트에서는 그림 대신 여는 링크가 나옵니다.
- 공유용 저장소 둘은 `uihyn/PaperDigest` 의 main 을 옮긴 것입니다. main 에 합칠 때마다 두 곳 모두 똑같이 옮깁니다. 다른 저장소에서 일할 때는 옮길 것이 없습니다.
  한국어(`-kr`)는 `영어판/` 을 빼고 `관심사.md` 와 `학술지-IF.md` 를 빈 양식(`tests/fixtures/관심사-빈칸.md`, `학술지-IF-빈칸.md`)으로 바꾼 것입니다.
  영어(`-en`)는 `paperdigest/` 와 `tests/` 에 `영어판/` 의 글을 최상위로 옮겨 놓고 빈 양식(`interests-blank.md`, `journal-IF-blank.md`)을 `interests.md`, `journal-IF.md` 로 넣은 것입니다.
  `docs/setup/` 은 두 곳 모두 그대로 가져갑니다. 두 곳 모두 `data` 갈래가 없고 자동 실행은 꺼 두었으며, Pages(`main` 의 `/docs`)가 설치 페이지를 보여 줍니다.

## 확인
- 테스트: `python3 -m unittest discover -s tests` (임시 git 저장소로 하루·한 주를 흉내 냄, 네트워크 안 씀).
  시험은 `tests/fixtures/관심사.md` 와 기본 설정을 쓰고, 사람마다 다른 `관심사.md`·`config.toml`·`학술지-IF.md` 는 읽히는지만 봄 (본뜬 저장소에서도 통과해야 함).
- 메일 미리보기: `python3 tests/preview.py` → `preview/*.html`. 설치 페이지도 파일 하나로 `preview/setup.html` 에 나옵니다 (올려 둔 페이지와 똑같이 진짜로 설정함).
- 실제 검색 확인: Actions → 논문 메일 → Run workflow → `점검` (메일 안 보냄).
