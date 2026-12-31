/**
 * 논문 메일 · 알람 (선택)
 *
 * GitHub 의 예약 실행은 몇 시간씩 늦는 날이 많습니다. 이 글을 Google Apps Script 에 넣고 한 번 실행하면,
 * 날마다 받는 시각 15분 전 무렵(앞뒤 15분 안) 프로그램을 깨워 메일이 제시간에 옵니다.
 * 하는 일은 '깨우기'뿐입니다. 메일이나 파일은 보지 않습니다.
 *
 * 설치 페이지에서 복사했으면 아래 칸이 채워져 있습니다. 직접 넣을 때는 README.md 7단계를 봅니다.
 * 그만두려면 왼쪽 ⏰ 트리거에서 morning 줄을 지웁니다.
 */

const REPO = 'OWNER/PaperDigest';         // 내 저장소 (GitHub 아이디/저장소 이름)
const TOKEN = 'github_pat_...';           // 이 저장소를 깨우는 일만 할 수 있는 GitHub 열쇠
const TIMEZONE = 'Asia/Seoul';            // config.toml 의 timezone 과 같게
const MORNING_HOUR = 6;                   // 보내는 시각(config.toml 의 send_time) 15분 전.
const MORNING_MINUTE = 45;                //   07:00 이면 6시 45분. 바꾼 뒤에는 ▷ 실행을 다시 누름

/** ▷ 실행을 누르면: 날마다 울릴 알람을 맞추고, 되는지 지금 한 번 깨워 봅니다. (새 프로젝트에 처음 있는 함수와 같은 이름이라 고르지 않아도 됩니다) */
function myFunction() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('morning').timeBased().atHour(MORNING_HOUR).nearMinute(MORNING_MINUTE)
    .everyDays(1).inTimezone(TIMEZONE).create();
  morning();
}

/** GitHub Actions 의 '논문 메일' 을 '자동' 으로 한 번 실행합니다 (이미 보냈으면 프로그램이 아무것도 하지 않음). 실패하면 Google 이 오류 메일을 보냅니다. */
function morning() {
  const res = UrlFetchApp.fetch('https://api.github.com/repos/' + REPO + '/actions/workflows/paper-digest.yml/dispatches', {
    method: 'post',
    contentType: 'application/json',
    muteHttpExceptions: true,
    headers: {
      Authorization: 'Bearer ' + TOKEN,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
    },
    payload: JSON.stringify({ ref: 'main', inputs: { action: '자동' } }),
  });
  const code = res.getResponseCode();
  if (code === 200 || code === 204) return;
  throw new Error('GitHub 를 깨우지 못했습니다 (' + code + '). 열쇠를 새로 만들어 알람을 다시 넣어 주세요. ' + res.getContentText().slice(0, 300));
}
