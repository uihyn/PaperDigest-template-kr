"""프로그램이 내보내는 글(메일, 답장, 로그, AI 에게 주는 부탁)의 말. config.toml 의 language 가 정한다: ko(기본), en.

  say("새 논문 3편", "3 new papers")     지금 말에 맞는 글을 고른다

저장소 셋(내 것, 한국어 공유용, 영어 공유용)이 같은 프로그램을 쓴다. 그래서 사용자에게 보이는 글은 모두 두 말을 나란히 적는다.
한쪽을 고칠 때 다른 쪽이 바로 옆에 보이고, 빠뜨리면 tests/test_lang.py 가 알려 준다.
"""

from __future__ import annotations

from typing import TypeVar

LANGUAGES = {"ko": "ko", "korean": "ko", "한국어": "ko", "en": "en", "english": "en", "영어": "en"}
T = TypeVar("T")
_now = "ko"


def use(language: str) -> None:
    """이제부터 내보낼 글의 말. 설정을 읽을 때 한 번 정한다 (config.py)."""
    global _now
    _now = LANGUAGES[language]


def current() -> str:
    return _now


def say(korean: T, english: T) -> T:
    return english if _now == "en" else korean


def many(n: int, one: str, more: str = "") -> str:
    """영어로 세기: many(1, "paper") → '1 paper', many(3, "paper") → '3 papers', many(2, "query", "queries")."""
    return f"{n} {one if n == 1 else more or one + 's'}"
