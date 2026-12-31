"""내 정보를 누가 볼 수 있는지: 모든 메일의 맨 아래에 적는 말과, 그 말이 맞는지 보는 일 (사용자 요청, 2026-12-31).

프로그램은 쓰는 사람의 GitHub 에서 그 사람의 Gmail 로 메일을 바로 보낸다. 그래서 제작자를 포함해 다른 사람은 볼 수도, 끼어들 수도 없다.
이 말이 언제나 맞도록
  - 제작자에게 알리는 일, 쓰는 사람을 세는 일은 넣지 않는다. 연결하는 곳은 사용법의 '프로그램이 연결하는 곳' 표에 모두 적고, 표에 없는
    곳이 생기면 tests/test_privacy.py 가 알려 준다.
  - 저장소가 공개로 되어 있으면 맞지 않는 말이 된다. 그래서 실행할 때마다 로그인하지 않은 남처럼 열어 보고(look), 열리면 그 말 대신
    비공개로 바꾸라고 적는다.
"""

from __future__ import annotations

import http.client as http_client
import urllib.error
import urllib.request

from .europepmc import USER_AGENT
from .lang import say
from .store import repo_url

exposed = False                             # 로그인하지 않은 사람도 저장소를 열 수 있는지 (이번 실행에서 본 것)


def look() -> bool | None:
    """로그인하지 않은 남처럼 저장소를 열어 본다. 열리면 True, GitHub 가 열어 주지 않으면(비공개) False, 알 수 없으면 None."""
    global exposed
    exposed, url = False, repo_url()
    if not url:
        return None
    try:
        ask = urllib.request.Request(f"{url}.git/info/refs?service=git-upload-pack", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(ask, timeout=15):
            exposed = True
    except urllib.error.HTTPError as e:
        return False if e.code in (401, 403, 404) else None
    except (OSError, http_client.HTTPException):
        return None
    return exposed


def warning() -> str:
    """저장소가 공개되어 있을 때 하는 말."""
    return say("이 저장소는 공개되어 있어, 누구나 내 관심사와 논문 기록을 볼 수 있습니다. 저장소 설정의 맨 아래 Change visibility 에서 "
               "비공개(Private)로 바꿔 주세요.",
               "This repository is public, so anyone can see your interests and your records. Please make it private with Change "
               "visibility, at the bottom of the repository settings.")


def note() -> tuple[str, str, str]:
    """모든 메일의 맨 아래에 놓을 (글, 링크 이름, 주소). 링크는 설치 페이지에서 까닭과 직접 확인하는 법을 보여 준다."""
    if exposed:
        return f"⚠ {warning()}", say("설정 열기", "Open the settings"), f"{repo_url()}/settings"
    return (say("중간에 거치는 곳이 없어, 제작자를 포함해 다른 사람은 내 정보와 연구 내용을 볼 수 없고 메일을 보내는 데도 개입할 수 없습니다. "
                "AI 에게 요약을 맡기면 그 AI 는 관심사와 논문을 읽습니다.",
                "Nothing stands in between, so neither the developer nor anyone else can see your information or your research, or "
                "interfere with your mails. If you ask an AI for summaries, that AI reads your interests and the papers."),
            say("왜 그런지 보기", "See why"), f"{setup_page()}#privacy")


def setup_page() -> str:
    """설치 페이지의 주소."""
    return say("https://uihyn.github.io/PaperDigest-template-kr/", "https://uihyn.github.io/PaperDigest-template-en/")
