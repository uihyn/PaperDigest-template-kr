"""메일 만들기: 카드형 HTML (모든 스타일을 태그 안에 써서 Gmail·휴대폰에서도 같게 보임) + 글자만 있는 판."""

from __future__ import annotations

import datetime as dt
import html
import re
from dataclasses import dataclass, field

from typing import TYPE_CHECKING, Callable, Iterable

from . import affiliation, impact, lang, privacy
from .abstract import abstract_view
from .config import Config
from .interests import Profile, interests_file
from .lang import many, say
from .lookup import LIMIT as LOOKUP_LIMIT
from .lookup import SHOW as LOOKUP_SHOW
from .mailcmd import HELP_INTRO, clean_subject, help_items, help_notes, section_name
from .match import Matcher, points, score_text
from .models import Paper
from .periods import Period, daily_mail, show_date
from .review import related_floor
from .store import repo_url
from .version import CONTACT, VERSION

if TYPE_CHECKING:
    from .ask import Ask
    from .inbox import Outcome
    from .lookup import Found

FONT = ("-apple-system,BlinkMacSystemFont,'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR','Segoe UI',"
        "Roboto,Helvetica,Arial,sans-serif",
        "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif")


@dataclass
class Mail:
    subject: str
    html: str
    text: str
    attachments: list[tuple[str, bytes, str]] = field(default_factory=list)   # (파일 이름, 내용, MIME)
    to: list[str] = field(default_factory=list)          # 비면 받는 사람 모두(DIGEST_TO, 숨은 참조). 답장은 요청한 사람만
    headers: dict[str, str] = field(default_factory=dict)


def esc(s) -> str:
    return html.escape(str(s or ""), quote=True)


BOLD = '<b style="font-weight:700;color:#111827;">'
MARK = ('<span style="background-color:#fef3c7;border-radius:3px;padding:0 2px;'
        '-webkit-box-decoration-break:clone;box-decoration-break:clone;">')


def marked(text, marks: list[re.Pattern[str]] | None, on_bold: bool = False) -> str:
    """글을 HTML 로 바꾸며 관심사 키워드·주목 저자가 나온 곳을 강조한다 (Matcher.marks).
    보통 글에서는 굵게, 이미 굵은 글(제목·결론)에서는 형광펜으로."""
    s = str(text or "")
    spans = sorted(m.span() for pat in (marks or []) for m in pat.finditer(s) if m.end() > m.start())
    if not spans:
        return esc(s)
    merged: list[list[int]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    start, end = (MARK, "</span>") if on_bold else (BOLD, "</b>")
    out, pos = [], 0
    for a, b in merged:
        out.append(esc(s[pos:a]) + start + esc(s[a:b]) + end)
        pos = b
    return "".join(out) + esc(s[pos:])


def subject_line(name: str, count: int, when: str, theme: str = "", test: bool = False) -> str:
    """메일 제목: 메일 이름을 맨 앞에 ('일일 새 논문 4편 · 12월 18일', 'Weekly top papers: 3 · Dec 14–20')."""
    return (say("[시험] ", "[Test] ") if test else "") \
        + say(f"{name} {f'{count}편' if count else '없음'}", f"{name}: {count or 'none'}") \
        + f" · {when}" + (f" · {theme}" if theme else "")


# --------------------------------------------------------------------------- 조각


def pill(text: str, bg: str, fg: str) -> str:
    return (f'<span style="display:inline-block;background:{bg};color:{fg};border-radius:999px;padding:5px 11px;'
            f'margin:0 6px 6px 0;font-size:12.5px;font-weight:700;line-height:1.2;">{esc(text)}</span>')


def spacer(h: int = 14) -> str:
    return f'<tr><td style="height:{h}px;line-height:{h}px;font-size:0;">&nbsp;</td></tr>'


def label(text: str, top: int = 14) -> str:
    return f'<div style="font-size:13.5px;font-weight:700;color:#6b7280;margin:{top}px 0 6px;">{esc(text)}</div>'


def section_head(title: str, count: int | None = None, icon: str = "") -> str:
    n = (f' <span style="font-size:15px;font-weight:500;color:#6b7280;">{say(f"{count}편", count)}</span>'
         if count is not None else "")
    return (f'<tr><td style="padding:8px 2px 12px;"><div style="font-size:19px;font-weight:800;color:#111827;'
            f'border-bottom:2px solid #e5e7eb;padding-bottom:9px;letter-spacing:-0.2px;">'
            f'{esc(icon + " " if icon else "")}{esc(title)}{n}</div></td></tr>')


def box(title: str, inner: str, bg: str = "#ffffff", border: str = "#e5e7eb") -> str:
    head = f'<div style="font-size:13.5px;font-weight:700;color:#6b7280;margin-bottom:8px;">{esc(title)}</div>' \
        if title else ""
    return (f'<tr><td style="background:{bg};border:1px solid {border};border-radius:14px;padding:16px 20px;">'
            f'{head}{inner}</td></tr>' + spacer())


def notice(text: str, tone: str = "blue") -> str:
    bg, border, fg = {"blue": ("#eff6ff", "#bfdbfe", "#1e3a8a"), "yellow": ("#fdf6dd", "#f1d27a", "#5c3d00"),
                      "red": ("#fef2f2", "#fecaca", "#7f1d1d")}[tone]
    return (f'<tr><td style="background:{bg};border:1px solid {border};border-radius:12px;padding:12px 16px;'
            f'font-size:14px;line-height:1.65;color:{fg};">{text}</td></tr>' + spacer())


def small_line(text: str) -> str:
    return f'<tr><td style="padding:0 4px 16px;font-size:13.5px;line-height:1.6;color:#6b7280;">{text}</td></tr>'


def left_out(cut: list[Paper], most: int, theme: str, must: int = 0) -> str:
    """최대 논문 수(max_papers)를 넘어 싣지 않은 논문을 알리는 한 줄 (없으면 ""). must 는 그 가운데 꼭 볼 논문 점수를 받은 편수."""
    if not cut:
        return ""
    noted = sum(1 for p in cut if p.match(theme).noted)
    among = [x for n, x in ((must, say(f"꼭 볼 논문 점수 {must}편", f"{must} with a must-read score")),
                            (noted, say(f"주목 저자 {noted}편", f"{noted} by authors you follow"))) if n]
    return say(f"한 통에 최대 {most}편까지만 실어서, 점수가 낮은 {len(cut)}편은 뺐습니다"
               + (f" ({', '.join(among)} 포함)" if among else "") + ".",
               f"One mail holds at most {many(most, 'paper')}, so {many(len(cut), 'paper')} with "
               f"{'a lower score' if len(cut) == 1 else 'lower scores'} {'was' if len(cut) == 1 else 'were'} left out"
               + (f" (including {' and '.join(among)})" if among else "") + ".")


def count_note(most: int) -> str:
    """꼬리말에 적을 최대 논문 수 (0 은 제한 없음)."""
    return say(f"<br><b>논문 수</b> · 점수가 높은 순, {f'최대 {most}편' if most else '제한 없음'}",
               f"<br><b>Number of papers</b> · highest score first, {f'at most {most}' if most else 'no limit'}")


def settings_url() -> str:
    """설정을 다시 고르는 곳: 설치 페이지의 '설정 바꾸기' (docs/setup/app.js). 뒤에 붙인 저장소의 지금 설정이 채워져 나온다.
    GitHub 에서 돌 때가 아니면 ""."""
    repo = repo_url().removeprefix("https://github.com/")
    return f"{privacy.setup_page()}#settings/{repo}" if repo.count("/") == 1 else ""


def settings_note() -> str:
    """모든 메일의 맨 아래에 두는 '설정 바꾸기' 버튼. 열 수 없으면 고칠 파일을 알린다."""
    if url := settings_url():
        return (f'<div style="margin-top:14px;"><a href="{esc(url)}" style="display:inline-block;margin-right:8px;padding:6px 16px;'
                'background:#ffffff;border:1px solid #d1d5db;border-radius:999px;font-size:13.5px;font-weight:700;color:#2563eb;'
                f'text-decoration:none;">{say("설정 바꾸기", "Change settings")}</a>'
                + say("관심사 · 받는 시각 · 논문 수 · 받는 주소", "Interests · time · number of papers · address") + "</div>")
    return say(f"<br><b>설정 바꾸기</b> · 저장소의 {interests_file()} (관심사), config.toml (받는 시각과 논문 수)",
               f"<br><b>Change settings</b> · {interests_file()} (interests) and config.toml (time and number of papers) in your repository")


def sent_by() -> str:
    return say("PaperDigest 가 내 GitHub 에서 내 Gmail 로 자동으로 보낸 메일입니다.",
               "PaperDigest sent this mail automatically, from your GitHub through your Gmail.")


def made_by(contact: str = CONTACT) -> str:
    """버전(마지막으로 고친 날)과 제작자 연락처 한 줄. 모든 메일의 맨 끝에 있다."""
    return say(f"버전 {VERSION.replace('-', '.')} · 제작자 연락처 {contact}", f"Version {VERSION} · Contact: {contact}")


def ending() -> str:
    """글자만 있는 판의 맨 끝: '설정 바꾸기'(열 수 있을 때만), 내 정보를 누가 볼 수 있는지, 버전."""
    url, (text, label, why) = settings_url(), privacy.note()
    change = say(f"설정 바꾸기 (관심사, 받는 시각, 논문 수, 받는 주소): {url}\n",
                 f"Change settings (interests, time, number of papers, address): {url}\n") if url else ""
    return f"\n\n{change}{sent_by()} {text}\n{label}: {why}\nPaperDigest · {made_by()}"


def shown_authors(p: Paper, hits: list[bool]) -> list[int]:
    """메일에 보일 저자 차례: 8명까지는 모두, 더 많으면 앞 세 명, 끝 두 명(교신저자 자리), 주목 저자."""
    n = len(p.authors)
    return sorted(range(n) if n <= 8 else {0, 1, 2, n - 2, n - 1} | {i for i, h in enumerate(hits) if h})


def _join_authors(shown: list[int], name: Callable[[int], str], dots: str) -> str:
    """이웃한 저자는 쉼표로, 건너뛴 자리는 '…' 로 잇는다."""
    out = name(shown[0])
    for prev, i in zip(shown, shown[1:]):
        out += (", " if i == prev + 1 else dots) + name(i)
    return out


def _sup(numbers: list[int]) -> str:
    return f'<sup style="font-size:70%;line-height:0;">{",".join(map(str, numbers))}</sup>' if numbers else ""


def authors_html(p: Paper, hits: list[bool]) -> str:
    """저자 줄과 소속 줄: 'Tillman E¹, Sharma R² … Claycomb J¹ (12명)' 아래에 '¹ University of Toronto, Canada · ² …'."""
    shown = shown_authors(p, hits)
    if not shown:
        return ""
    places, numbers, more = affiliation.numbered(p, shown)
    one = len(places) == 1 and all(numbers.values())       # 모두 같은 곳이면 번호를 달지 않는다

    def name(i: int) -> str:
        text = esc(p.authors[i].short)
        if i < len(hits) and hits[i]:
            text = f'<b style="color:#b4235a;">{text}</b>'
        return text + ("" if one else _sup(numbers[i]))

    line = _join_authors(shown, name, ' <span style="color:#9ca3af;">…</span> ')
    if len(shown) < len(p.authors):
        line += f' <span style="color:#9ca3af;">({_author_count(p)})</span>'
    out = f'<div style="margin-top:9px;font-size:13.5px;line-height:1.6;color:#4b5563;">{line}</div>'
    if places:
        line = " · ".join(esc(x) if one else f"{_sup([i])} {esc(x)}" for i, x in enumerate(places, 1))
        out += (f'<div style="font-size:12.5px;line-height:1.55;color:#6b7280;margin:1px 0 2px;">{line}'
                + (say(f" · 외 {more}곳", f" · and {more} more") if more else "") + "</div>")
    return out


def _author_count(p: Paper) -> str:
    return say(f"{len(p.authors)}명", many(len(p.authors), "author"))


def authors_text(p: Paper) -> list[str]:
    """글자만 있는 판의 저자 줄과 소속 줄 (번호는 [1] 처럼)."""
    shown = shown_authors(p, [])
    if not shown:
        return []
    places, numbers, more = affiliation.numbered(p, shown)
    one = len(places) == 1 and all(numbers.values())
    line = _join_authors(shown, lambda i: p.authors[i].short
                         + (f" [{','.join(map(str, numbers[i]))}]" if numbers[i] and not one else ""), " … ")
    out = [say("저자: ", "Authors: ") + line + (f" ({_author_count(p)})" if len(shown) < len(p.authors) else "")]
    if places:
        out.append(say("소속: ", "Affiliations: ") + "; ".join(x if one else f"[{i}] {x}" for i, x in enumerate(places, 1))
                   + (say(f" 외 {more}곳", f" and {more} more") if more else ""))
    return out


def _journal(p: Paper) -> str:
    return p.journal or say("출처 미상", "Source unknown")


def journal_text(p: Paper) -> str:
    return _journal(p) + (f" · {p.impact.label}" if p.impact else "")


def journal_html(p: Paper, strong: bool = False) -> str:
    """학술지 이름과 IF: 'Genes Dev · IF 7.4'. strong 이면 공식 IF 를 굵게 (추정치는 그대로)."""
    out = f"<i>{esc(_journal(p))}</i>"
    if p.impact:
        label = esc(p.impact.label)
        out += " · " + (f'<b style="color:#374151;">{label}</b>' if strong and p.impact.year else label)
    return out


def venue_line(p: Paper) -> str:
    bits = [journal_html(p, strong=True)]
    if p.pub_date:
        bits.append(esc(p.pub_date))
    if p.is_review:
        bits.append(say("리뷰", "Review"))
    return " · ".join(bits)


def impact_note(papers: list[Paper], day: dt.date) -> str:
    """꼬리말에 적을 IF 설명 (IF 를 보인 논문이 없으면 "")."""
    shown = [p.impact for p in papers if p.impact]
    years = sorted({i.year for i in shown if i.year})
    bits = []
    if years:
        span = say("~", "–").join(map(str, dict.fromkeys((years[0], years[-1]))))
        bits.append(say(f"{span}년 공식 값 (Journal Impact Factor)", f"official {span} values (Journal Impact Factor)"))
    if any(not i.year for i in shown):
        bits.append(say("'추정 IF'는 공식 값을 확인하지 못한 학술지를 인용 수(OpenAlex)로 어림한 것 (대개 25% 안에서 맞음)",
                        "'est. IF' is an estimate from citation counts (OpenAlex) for journals without a confirmed official "
                        "value (usually within 25%)"))
    note = f"<br><b>IF</b> · {'. '.join(bits)}" if bits else ""
    if years and impact.outdated(years[-1], day):
        table = impact.table_file()
        note += say(f". 새 IF 가 나왔으니 AI 에게 '{table} 를 올해 IF 로 고쳐 줘' 라고 해 보세요",
                    f". This year's impact factors are out: try asking your AI to 'update {table} with this year's impact factors'")
    return note


def links_html(p: Paper, basis: str) -> str:
    """링크와 요약 근거 한 줄. 사이의 빈칸에서 줄이 바뀌고(좁은 휴대폰 화면), 긴 근거 글은 자기 칸 안에서 바뀐다."""
    out = "".join(f'<a href="{esc(url)}" style="color:#2563eb;text-decoration:none;margin-right:10px;'
                  f'white-space:nowrap;">{esc(name)} ↗</a> ' for name, url in p.links)
    return (f'<div style="margin-top:14px;font-size:13.5px;line-height:1.8;">{out}'
            f'<span style="color:#9ca3af;display:inline-block;">{say("요약 근거", "Based on")}: {esc(basis)}</span></div>')


def bullets(items: list[str], ordered: bool = False, size: int = 15, marks: list[re.Pattern[str]] | None = None) -> str:
    tag = "ol" if ordered else "ul"
    lis = "".join(f'<li style="margin:4px 0;">{marked(x, marks)}</li>' for x in items)
    return (f'<{tag} style="margin:0;padding-left:{22 if ordered else 20}px;font-size:{size}px;line-height:1.65;'
            f'color:#374151;">{lis}</{tag}>')


def title_list(items: list[tuple[str, str, str]]) -> str:
    """(제목, 링크, 덧붙임) 목록."""
    rows = []
    for i, (title, url, extra) in enumerate(items):
        border = "border-bottom:1px solid #f1f3f5;" if i < len(items) - 1 else ""
        rows.append(f'<div style="padding:9px 0;{border}"><a href="{esc(url)}" style="color:#111827;'
                    f'text-decoration:none;font-weight:600;font-size:14px;line-height:1.5;">{esc(title)}</a>'
                    f'<div style="font-size:12.5px;line-height:1.55;color:#6b7280;margin-top:2px;">{extra}</div></div>')
    return "".join(rows)


def titles(name: str, papers: list[Paper], why: Callable[[Paper], str], most: int | None = None) -> str:
    """카드 없이 제목만 보일 논문들. most 를 넘으면 거기까지만 보이고 그렇다고 적는다."""
    n, shown = len(papers), papers[:most]
    count = say(f"{n}편", f"{n}") if len(shown) == n else say(f"{n}편 가운데 {len(shown)}편", f"first {len(shown)} of {n}")
    return box(say(f"{name} {count}", f"{name}: {count}"), title_list([(p.title, p.url, why(p)) for p in shown]))


def _theme_label(theme: str) -> str:
    return f'{say("테마", "Theme")} · {esc(theme)}'


def page(subject: str, kicker: str, heading: str, sub: str, rows: list[str], footer: str, theme: str = "",
         preheader: str = "") -> str:
    theme_pill = (f' <span style="display:inline-block;margin-left:4px;padding:2px 10px;border-radius:999px;'
                  f'background:#ede9fe;color:#5b21b6;font-size:12px;font-weight:700;">{_theme_label(theme)}</span>'
                  if theme else "")
    text, label, why = privacy.note()
    contact = f'<a href="mailto:{CONTACT}?subject=PaperDigest" style="color:#6b7280;">{CONTACT}</a>'
    return f"""<!DOCTYPE html>
<html lang="{lang.current()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light"><title>{esc(subject)}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{esc(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f3f4f6;">
<tr><td align="center" style="padding:24px 10px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:680px;font-family:{say(*FONT)};color:#111827;">
<tr><td style="padding:2px 4px 18px;">
<div style="font-size:13px;font-weight:600;color:#6b7280;">{esc(kicker)}{theme_pill}</div>
<div style="font-size:25px;font-weight:800;margin-top:6px;letter-spacing:-0.4px;line-height:1.3;">{esc(heading)}</div>
<div style="font-size:14.5px;color:#4b5563;margin-top:8px;line-height:1.6;">{sub}</div>
</td></tr>
{''.join(rows)}
<tr><td style="padding:8px 4px 0;font-size:12px;line-height:1.8;color:#6b7280;">{footer}{settings_note()}
<div style="margin-top:12px;">{sent_by()} {esc(text)} <a href="{esc(why)}" style="color:#2563eb;">{label}</a></div>
<div style="margin-top:4px;">{made_by(contact)}</div>
</td></tr>
</table></td></tr></table></body></html>"""


# --------------------------------------------------------------------------- 카드


def _common_pills(p: Paper, theme: str) -> str:
    m = p.match(theme)
    out = "".join(pill(f"{say('주목 저자', 'Author you follow')} · {n}", "#fde8ef", "#b4235a") for n in m.noted)
    if p.preprint:
        out += pill(say("프리프린트", "Preprint"), "#fdf0c4", "#8a5300")
    if p.published_from:
        out += pill(say("학술지 출판 · 전에 프리프린트로 소개", "Now published · shown earlier as a preprint"), "#ede9fe", "#5b21b6")
    return out


def _card_shell(inner: str) -> str:
    return (f'<tr><td style="background:#ffffff;border:1px solid #e5e7eb;border-radius:14px;padding:20px 22px 16px;">'
            f'{inner}</td></tr>' + spacer())


def _title_block(p: Paper, hits: list[bool], marks: list[re.Pattern[str]] | None = None, size: int = 19) -> str:
    out = (f'<a href="{esc(p.url)}" style="display:block;margin-top:6px;font-size:{size}px;font-weight:700;'
           f'line-height:1.4;color:#1d4ed8;text-decoration:none;">{marked(p.title, marks, on_bold=True)}</a>')
    return (out + authors_html(p, hits)
            + f'<div style="font-size:13.5px;line-height:1.6;color:#6b7280;">{venue_line(p)}</div>')


def _number(n: int) -> str:
    return f'<div style="font-size:12.5px;font-weight:700;color:#9ca3af;margin-bottom:6px;">#{n}</div>' if n else ""


def extract_card(p: Paper, theme: str, matcher: Matcher, marks: list[re.Pattern[str]] | None = None,
                 n: int = 0, review: dict | None = None) -> str:
    """매일 메일 카드: 초록에서 고른 결론·배경·주요 결과 (AI 요약 아님). 관심사 키워드·주목 저자는 굵게.
    review 는 AI 가 점수만 매기고 요약하지 않은 논문일 때 {"score", "reason", "by"}."""
    m = p.match(theme)
    marks = matcher.marks(p) if marks is None else marks
    score = score_pill(review["score"], review["by"]) if review else pill(_interest_score(p, theme), "#f1f3f5", "#374151")
    inner = _number(n) + score + _common_pills(p, theme)
    inner += _title_block(p, matcher.author_hits(p), marks)
    v = abstract_view(p.abstract, relevance=matcher.mentions)
    if v.empty:
        no_abstract = say("초록이 없습니다. 링크에서 원문을 확인하세요.", "No abstract. Please see the paper itself through the links.")
        inner += f'<div style="margin-top:14px;font-size:14.5px;color:#6b7280;">{no_abstract}</div>'
    else:
        if v.conclusion:
            inner += (f'<div style="margin-top:14px;font-size:15.5px;font-weight:700;line-height:1.6;color:#111827;">'
                      f'{marked(v.conclusion, marks, on_bold=True)}</div>')
        if v.background:
            inner += (f'<div style="margin-top:10px;font-size:14.5px;line-height:1.65;color:#374151;">'
                      f'<b style="color:#6b7280;">{say("배경", "Background")}</b>&nbsp; {marked(v.background, marks)}</div>')
        if v.results:
            inner += label(say("주요 결과", "Main results"), 10) + bullets(v.results, size=14.5, marks=marks)
    if review and review.get("reason"):
        inner += _reason_line(review["reason"], marks)
    elif m.labels:
        inner += (f'<div style="margin-top:12px;font-size:13px;line-height:1.6;color:#6b7280;">'
                  f'<b>{say("내 관심사와 겹침", "Matches your interests")}</b> · {esc(" · ".join(m.labels))}</div>')
    return _card_shell(inner + links_html(p, say("초록 발췌 (AI 요약 아님)", "sentences from the abstract (not an AI summary)")))


def _interest_score(p: Paper, theme: str) -> str:
    """'관심사 점수 13/20'."""
    return say("관심사 점수 ", "Interest score ") + score_text(p.match(theme).score)


def _reason_line(reason: str, marks: list[re.Pattern[str]]) -> str:
    return (f'<div style="margin-top:11px;font-size:13px;line-height:1.6;color:#6b7280;"><b>{say("평가", "Assessment")}</b> · '
            f'{marked(reason, marks)}</div>')


def score_pill(score: int, by: str) -> str:
    """'ChatGPT 8/10': 평가한 AI 의 이름과 점수."""
    if score >= 9:
        return pill(f"{by} {score}/10", "#dcfce7", "#166534")
    if score >= 7:
        return pill(f"{by} {score}/10", "#dbeafe", "#1e40af")
    return pill(f"{by} {score}/10", "#f1f3f5", "#4b5563")


def summary_card(p: Paper, theme: str, matcher: Matcher, n: int, score: int, reason: str, summary: dict, by: str) -> str:
    """AI 요약 카드: 핵심 결론·주요 결과·내 연구와의 관련성."""
    marks = matcher.marks(p)
    inner = (_number(n) + score_pill(score, by) + _common_pills(p, theme)
             + _title_block(p, matcher.author_hits(p), marks))
    conclusions = summary.get("conclusions") or []
    if len(conclusions) == 1:
        inner += (f'<div style="margin-top:14px;font-size:15.5px;font-weight:700;line-height:1.6;color:#111827;">'
                  f'{marked(conclusions[0], marks, on_bold=True)}</div>')
    elif conclusions:
        inner += ('<ul style="margin:14px 0 0;padding-left:20px;font-size:15.5px;font-weight:700;line-height:1.6;'
                  'color:#111827;">' + "".join(f'<li style="margin:3px 0;">{marked(c, marks, on_bold=True)}</li>'
                                               for c in conclusions) + "</ul>")
    if summary.get("results"):
        inner += label(say("주요 결과", "Main results")) + bullets(summary["results"], ordered=True, size=14.5, marks=marks)
    if summary.get("relevance"):
        rel = "".join(f'<div style="font-size:14.5px;line-height:1.65;color:#1f2937;margin:3px 0;">'
                      f'{marked(r, marks)}</div>' for r in summary["relevance"])
        inner += (f'<div style="background:#eff6ff;border-left:4px solid #3b82f6;border-radius:8px;padding:11px 15px;'
                  f'margin-top:14px;"><div style="font-size:13.5px;font-weight:700;color:#1e40af;margin-bottom:3px;">'
                  f'{say("내 연구와의 관련성", "Relevance to your research")}</div>{rel}</div>')
    if reason:
        inner += _reason_line(reason, marks)
    if summary.get("basis") == "full_text":
        basis = say(f"전문 ({by} 요약)", f"full text (summary by {by})")
    elif p.abstract:
        basis = say(f"초록 ({by} 요약)", f"abstract (summary by {by})")
    else:
        basis = say("제목만 (공개된 초록·전문 없음)", "title only (no public abstract or full text)")
    return _card_shell(inner + links_html(p, basis))


# --------------------------------------------------------------------------- 매일 메일


Group = tuple[str, str, list[Paper]]      # (아이콘, 이름, 카드로 보일 논문)


def _in_order(papers: list[Paper], reviews: dict[str, dict], theme: str, cfg: Config) -> tuple[list[Group], list[Paper], list[Paper]]:
    """점수가 높은 순으로 세우고, 최대 논문 수를 정했으면 거기서 끊는다 (papers 는 관심사 점수 순으로 받음).
    → (카드 묶음, 제목만 보일 논문, 싣지 않을 논문).
    AI 가 평가한 날: 꼭 볼 논문 → 관련 논문 → 주목 저자의 다른 논문 → 아직 평가 전인 논문 → 나머지(제목만), 그 안에서 AI 점수 순.
    요약이 없는 날: 묶지 않고 관심사 점수 순. daily_min_card_score 아래와 daily_max_cards 를 넘는 논문은 제목만."""
    names = [("⭐", say("꼭 볼 논문", "Must-read papers")), ("📌", say("관련 논문", "Related papers")),
             ("👤", say("주목 저자의 다른 논문", "Other papers by authors you follow")),
             ("", say("아직 평가 전인 논문", "Not rated yet"))] if reviews else [("", say("새 논문", "New papers"))]

    def place(p: Paper) -> int:                  # names 의 몇 번째 묶음인지. 끝을 넘으면 제목만
        r, m = reviews.get(p.key), p.match(theme)
        if not reviews:
            return 0 if points(m.score) >= cfg.daily_min_card_score else 1
        if r is None:
            return 3
        return 0 if r["score"] >= cfg.must_read_score else 1 if r["score"] >= related_floor(cfg) else 2 if m.noted else 4

    def order(p: Paper) -> tuple[int, int]:      # 같은 점수면 받은 차례(관심사 점수 순) 그대로
        return place(p), -reviews.get(p.key, {"score": 0})["score"]

    ranked = sorted(papers, key=order)
    shown = ranked[:cfg.daily_max_papers or None]
    cards = [p for p in shown if place(p) < len(names)][:cfg.daily_max_cards]
    groups = [(icon, name, [p for p in cards if place(p) == i]) for i, (icon, name) in enumerate(names)]
    return [g for g in groups if g[2]], [p for p in shown if p not in cards], ranked[len(shown):]


def daily(papers: list[Paper], profile: Profile, cfg: Config, day: dt.date, next_review: str = "",
          test: bool = False, late: str = "", reviews: dict[str, dict] | None = None, missing: str = "",
          again: bool = False, ask: Ask | None = None) -> Mail:
    """reviews: AI 평가 {논문 key: {"score", "reason", "summary", "by"}} (review.daily_results). 비면 초록에서 고른 문장으로.
    missing: 늘 오던 요약이 오늘은 제시간에 오지 않은 AI 의 이름 (까닭을 한 줄 적는다).
    again: 요약 없이 먼저 보낸 메일의 요약본. ask: 요약 없이 나갈 때 붙이는, 채팅에 올리면 요약을 받는 파일."""
    theme = profile.name
    matcher = Matcher(profile)
    papers = sorted(papers, key=lambda p: (-p.match(theme).score, p.key))
    reviews = {p.key: reviews[p.key] for p in papers if p.key in reviews} if reviews else {}
    groups, rest, cut = _in_order(papers, reviews, theme, cfg)
    cards = [p for _, _, ps in groups for p in ps]
    shown = cards + rest
    n = len(shown)

    def must(ps: list[Paper]) -> int:
        return sum(1 for p in ps if reviews.get(p.key, {"score": -1})["score"] >= cfg.must_read_score)

    who = _names(r["by"] for r in reviews.values())
    name = daily_mail() + (say(" 요약본", " with summaries") if again else "")
    subject = subject_line(name, n, show_date(day, False), theme, test)
    rows: list[str] = []
    if test:
        rows.append(notice(say(f"<b>시험 메일입니다.</b> 지난 {cfg.first_run_days}일 동안 들어온 논문으로 만들었고, 실행 기록에는 "
                               f"남지 않습니다. 새 논문이 있는 날에는 {cfg.send_time.strftime('%H:%M')} 에 이렇게 옵니다.",
                               f"<b>This is a test mail.</b> It was made from the papers of the last {cfg.first_run_days} days "
                               "and leaves no trace in the records. On days with new papers, a mail like this arrives at "
                               f"{cfg.send_time.strftime('%H:%M')}."), "yellow"))
    if late:
        rows.append(notice(esc(late), "yellow"))
    if again:
        rows.append(notice(say(f"요약 없이 먼저 보낸 메일의 <b>요약본</b>입니다. 그 뒤에 온 {esc(who)} 의 답을 옮겨 담았습니다.",
                               "This mail went out earlier without summaries. Here it is again <b>with the summaries</b> that "
                               f"{esc(who)} wrote since then.")))

    if len(cards) >= 4:
        toc, k = [], 0
        for icon, title, ps in groups:
            if len(groups) > 1:
                toc.append(f'<div style="margin-top:{4 if not toc else 10}px;font-size:12.5px;font-weight:700;'
                           f'color:#374151;">{esc(icon)} {esc(title)} · {say(f"{len(ps)}편", len(ps))}</div>')
            for p in ps:
                k += 1
                toc.append(f'<div style="font-size:13.5px;line-height:1.5;margin-top:4px;">'
                           f'<span style="color:#9ca3af;">{k}.</span> <a href="{esc(p.url)}" style="color:#111827;'
                           f'text-decoration:none;">{marked(p.title, matcher.marks(p))}</a></div>')
        rows.append(box(say("한눈에 보기", "At a glance"), "".join(toc)))
    number = 0
    for icon, title, ps in groups:
        rows.append(section_head(title, len(ps), icon))
        for p in ps:
            number += 1
            r = reviews.get(p.key)
            rows.append(summary_card(p, theme, matcher, number, r["score"], r["reason"], r["summary"], r["by"])
                        if r and r.get("summary") else
                        extract_card(p, theme, matcher, n=number, review=r))
    if rest:
        def why(p: Paper) -> str:
            r = reviews.get(p.key)
            return (f'<b>{r["score"]}/10</b> · {journal_html(p)} · {esc(r["reason"])}' if r else
                    f"{journal_html(p)} · {_interest_score(p, theme)} · {esc(' · '.join(p.match(theme).labels[:3]))}")

        weak = say("키워드만 겹친 논문", "Keyword matches only") if reviews else say("그 밖에 관심사가 조금 겹친 논문", "Weaker matches")
        rows.append(titles(weak if len(cards) < cfg.daily_max_cards else say("그 밖의 논문", "Other papers"), rest, why,
                           most=60))                   # 더 길어지면 Gmail 이 메일 뒤를 잘라 보인다
    left = left_out(cut, cfg.daily_max_papers, theme, must(cut))
    if left:
        rows.append(small_line(left))
    if not papers:
        rows.append(box("", _plain_text(_no_new_papers())))
    rows.append(notice(_about_reviews(who, next_review) if reviews else _about_extracts(missing, next_review)))
    if ask:
        rows.append(ask_box(ask))
    sub = say(f"새로 들어온 관심 논문 {f'{len(papers)}편 가운데 ' if cut else ''}<b style=\"color:#111827;\">{n}편</b>",
              f"<b style=\"color:#111827;\">{f'{n} of {len(papers)} new papers' if cut else many(n, 'new paper')}</b> matching your interests")
    if reviews:
        top = must(shown)
        sub += say(f" · 꼭 볼 논문 {f'{top}편' if top else '없음'}", f" · {many(top, 'must-read paper') if top else 'no must-reads'}")
        sub += say(f" · {esc(who)} 평가가 높은 순", f" · highest {esc(who)} score first") if n > 1 else ""
    elif n > 1:
        sub += say(" · 관심사 점수(20점 만점)가 높은 순", " · highest interest score first (out of 20)")
    footer = say("<b>출처</b> · Europe PMC (PubMed 학술지 논문, bioRxiv 등 프리프린트), 프리프린트 저자 소속은 Crossref",
                 "<b>Sources</b> · Europe PMC (journal articles in PubMed, preprints from bioRxiv and others); "
                 "affiliations of preprint authors from Crossref")
    if reviews:
        footer += say(f"<br><b>평가·요약</b> · {esc(who)} · 10점 만점, {cfg.must_read_score}점 이상이 꼭 볼 논문",
                      f"<br><b>Scores and summaries</b> · {esc(who)} · out of 10, must-read from {cfg.must_read_score}")
    footer += count_note(cfg.daily_max_papers) + impact_note(shown, day)
    pre = " / ".join(_headline(p, reviews.get(p.key)) for p in cards[:3])
    heading = say(f"새 논문 {n}편", many(n, "new paper") if n else "No new papers")
    html_out = page(subject, f"{show_date(day)} · {daily_mail()}", heading, sub, rows, footer, theme, pre)
    return Mail(subject, html_out, _daily_text(subject, shown, theme, test, late, reviews, left) + _ask_text(ask) + ending(),
                _attached(ask))


def _plain_text(html_text: str) -> str:
    return f'<div style="font-size:14.5px;line-height:1.7;color:#4b5563;">{html_text}</div>'


def _no_new_papers() -> str:
    return say("새로 들어온 관심 논문이 없었습니다.", "No new papers matched your interests.")


def _about_reviews(who: str, next_review: str) -> str:
    """AI 가 평가한 날의 알림: 누가 무엇을 기준으로 썼는지."""
    out = say(f"점수·결론·관련성은 {esc(who)} 가 내 연구 요약과 주장을 기준으로 쓴 것입니다. 중요한 내용은 원문으로 확인하세요.",
              f"{esc(who)} wrote the scores, conclusions and relevance, measured against your research summary and claims. "
              "Please check anything important in the paper itself.")
    if next_review:
        out += say(f" 한 주의 꼭 볼 논문은 {esc(next_review)} 메일에서 모두 견줘 다시 고릅니다.",
                   f" The {esc(next_review)} compares the whole week and picks the must-read papers again.")
    return out


def _about_extracts(missing: str, next_review: str) -> str:
    """요약이 없는 날의 알림: 카드의 글이 어디서 왔는지. missing 은 오늘 요약이 제시간에 오지 않은 AI."""
    out = say((f"오늘은 {esc(missing)} 요약이 제시간에 오지 않아, " if missing else "")
              + "카드의 결론·배경·주요 결과는 초록에서 문장을 그대로 고른 것입니다 (AI 요약 아님).",
              (f"The {esc(missing)} summaries did not arrive in time today, so the" if missing else "The")
              + " conclusions, background and main results on the cards are sentences taken straight from the abstracts "
              "(not an AI summary).")
    if next_review and missing:
        out += say(f" 이 가운데 꼭 볼 논문은 {esc(next_review)} 메일에서 {esc(missing)} 가 골라 요약합니다.",
                   f" {esc(missing)} picks and summarizes the must-read ones for the {esc(next_review)}.")
    elif next_review:
        out += say(f" 한 주의 논문은 {esc(next_review)} 메일에서 다시 추려 보냅니다.",
                   f" The {esc(next_review)} brings the best of the week together.")
    return out


def _names(names: Iterable[str]) -> str:
    """평가한 AI 의 이름 (며칠 치를 모아 보내는 날에는 여럿일 수 있다): 'Claude·ChatGPT'."""
    return "·".join(dict.fromkeys(names))


def ask_box(ask: Ask) -> str:
    """요약 없이 나가는 메일의 맨 아래: 첨부 파일을 아무 AI 채팅에나 올려 요약을 받고, 메일로도 옮기는 법."""
    def said(text: str) -> str:
        return (f'<div style="background:#f9fafb;border:1px solid #e5e7eb;border-radius:8px;padding:8px 12px;margin:6px 0;'
                f'font-weight:700;color:#111827;">{esc(text)}</div>')

    first = say(f"① 첨부 파일 <b>{esc(ask.name)}</b> 을 ChatGPT, Gemini, Claude 가운데 쓰는 AI 의 새 채팅에 올리고 "
                "이렇게 보내세요. 무료 요금제로도 됩니다.",
                f"① Upload the attached file <b>{esc(ask.name)}</b> to a new chat with the AI you use (ChatGPT, Gemini or "
                "Claude) and send this. A free plan is enough.")
    shows = say("논문마다 점수, 핵심 결론, 주요 결과, 내 연구와의 관련성, 평가를 그 자리에서 볼 수 있습니다.",
                "The chat then shows each paper's score, key conclusions, main results, relevance to your research and "
                "assessment.")
    inner = f'<div style="margin:0;">{first}</div>{said(ask.first_words)}<div>{shows}</div>'
    if ask.paste_url:
        link = f'<a href="{esc(ask.paste_url)}" style="color:#2563eb;">'
        then = say("② (선택) 메일로도 받으려면 같은 채팅에 이어서 이렇게 보내세요.",
                   "② (Optional) To get it by mail as well, send this next in the same chat.")
        paste = say(f"나온 상자를 통째로 복사해 {link}GitHub 의 이 화면</a>에 붙여 넣고, 오른쪽 위 <b>Commit changes…</b> 를 눌러 "
                    "저장하면 몇 분 뒤 요약본 메일이 옵니다 (저장소 주인만 됩니다).",
                    f"Copy the whole box that appears, paste it into {link}this GitHub page</a> and press <b>Commit "
                    "changes…</b> at the top right to save it. A mail with the summaries follows in a few minutes (this works "
                    "only for the owner of the repository).")
        inner += f'<div style="margin-top:12px;">{then}</div>{said(ask.mail_words)}<div>{paste}</div>'
    return box(say("AI 요약 받기", "Get AI summaries"),
               f'<div style="font-size:14px;line-height:1.65;color:#374151;">{inner}</div>')


def _ask_text(ask: Ask | None) -> str:
    if not ask:
        return ""
    first, again = ask.first_words, ask.mail_words
    out = say(f"AI 요약 받기: 첨부 파일 {ask.name} 을 ChatGPT, Gemini, Claude 채팅에 올리고 '{first}' 라고 보내세요.",
              f"Get AI summaries: upload the attached file {ask.name} to a ChatGPT, Gemini or Claude chat and send '{first}'.")
    if ask.paste_url:
        out += say(f" 메일로도 받으려면 이어서 '{again}' 라고 보내고, 나온 상자를 {ask.paste_url} 에 붙여 넣어 저장하세요.",
                   f" To get them by mail as well, send '{again}' next, then paste the box that appears at {ask.paste_url} and "
                   "save it.")
    return "\n\n" + out


def _attached(ask: Ask | None) -> list[tuple[str, bytes, str]]:
    return [(ask.name, ask.text.encode("utf-8"), "text/plain")] if ask else []


def _headline(p: Paper, review: dict | None) -> str:
    """받은편지함 미리보기에 보일 한 마디: AI 가 쓴 첫 결론, 없으면 제목."""
    conclusions = ((review or {}).get("summary") or {}).get("conclusions")
    return conclusions[0] if conclusions else p.title


def _daily_text(subject: str, papers: list[Paper], theme: str, test: bool, late: str, reviews: dict[str, dict], left: str) -> str:
    lines = [subject, ""]
    if test:
        lines += [say("시험 메일입니다 (실행 기록에 남지 않음).", "This is a test mail (it leaves no trace in the records)."), ""]
    if late:
        lines += [late, ""]
    for i, p in enumerate(papers, 1):
        r, noted = reviews.get(p.key), p.match(theme).noted
        score = f"{r['by']} {r['score']}/10" if r else _interest_score(p, theme)
        lines += [f"{i}. {p.title}", *(f"   {x}" for x in authors_text(p)), f"   {journal_text(p)} · {p.pub_date} · {score}"
                  + (f" · {say('주목 저자', 'author you follow')} {', '.join(noted)}" if noted else ""), f"   {p.url}"]
        lines += _summary_text((r or {}).get("summary") or {})
        if r and not r.get("summary"):
            lines.append(f"   {say('평가', 'Assessment')}: {r['reason']}")
        lines.append("")
    if not papers:
        lines.append(_no_new_papers())
    if left:
        lines.append(left)
    return "\n".join(lines)


def _summary_text(summary: dict) -> list[str]:
    """글자만 있는 판의 요약: ◆ 결론, 번호 매긴 결과, → 관련성."""
    return ([f"   ◆ {c}" for c in summary.get("conclusions") or []]
            + [f"   {j}) {r}" for j, r in enumerate(summary.get("results") or [], 1)]
            + [f"   → {r}" for r in summary.get("relevance") or []])


# --------------------------------------------------------------------------- 정기 메일


def periodic(period: Period, profile: Profile, cfg: Config, candidates: list[Paper], review_sec: dict | None,
             picks: list[str], late: bool = False, test: bool = False, by: str = "", ask: Ask | None = None, total: int = 0) -> Mail:
    """review_sec 이 있으면 AI 요약 메일(by 가 쓴 것), 없으면 관심사 점수로 고른 후보 메일.
    후보 메일에서 by 는 저녁까지 기다린 AI 의 이름 (기다린 AI 가 없으면 ""), ask 는 채팅에 올리면 요약을 받는 첨부 파일.
    total 은 이 기간에 모은 논문 모두의 수 (없으면 후보의 수)."""
    theme = profile.name
    matcher = Matcher(profile)
    by_key = {p.key: p for p in candidates}
    rule, must = cfg.period(period.kind), cfg.must_read_score
    only = rule.only_must_read                       # 꼭 볼 논문만 싣는 메일 (월간부터)
    when, total = esc(period.range_label), total or len(candidates)
    kicker = f"{show_date(period.send_date)} · {period.mail_name}"
    rows: list[str] = []

    if review_sec is not None:
        scores = {k: v for k, v in (review_sec.get("scores") or {}).items() if isinstance(v, dict)}
        summaries = review_sec.get("summaries") or {}

        def score(p: Paper) -> int:                  # 평가 전이면 -1
            got = scores.get(p.key, {}).get("score")
            return got if isinstance(got, int) else -1

        chosen = [by_key[k] for k in picks if k in by_key]
        others = sorted((p for p in candidates if p.key not in picks), key=lambda p: (-score(p), -p.match(theme).score))
        unrated = sum(1 for p in others if score(p) < 0)
        if only:
            others = [p for p in others if score(p) >= must]
        room = max(0, rule.max_papers - len(chosen)) if rule.max_papers else len(others)     # 카드로 싣고 남은 자리
        rest, cut = others[:room], others[room:]
        count = len(chosen) + (len(rest) if only else 0)       # 꼭 볼 논문의 수: 꼭 볼 논문만 싣는 메일은 제목만 보이는 것도 친다
        subject = subject_line(period.mail_name, count, period.short_label, theme, test)
        heading = say(f"{period.title} 꼭 볼 논문 {f'{count}편' if count else '없음'}",
                      f"{period.title} {many(count, 'must-read paper')}" if count else "No must-read papers this time")
        if only and count:
            sub = say(f"{when}에 모은 관심 논문 {total}편 가운데 {esc(by)} 가 {must}점 이상으로 평가한 논문만 실었습니다.",
                      f"Of the {many(total, 'paper')} from {when} that match your interests, only those {esc(by)} rated {must}/10 or "
                      "higher are here.")
        else:
            n = total if only else len(candidates)
            sub = say(f"{when} 관심 논문 {n}편을 {esc(by)} 가 평가해 골랐습니다.",
                      f"{esc(by)} rated the {many(n, 'paper')} from {when} that match your interests.")
        if late:
            rows.append(notice(say(f"후보 메일로 먼저 보낸 정기 메일의 <b>요약본</b>입니다. 그 뒤에 온 {esc(by)} 요약을 담았습니다.",
                                   "This mail went out earlier with candidates only. Here it is again <b>with the summaries</b> "
                                   f"that {esc(by)} wrote since then.")))
        number = {p.key: i for i, p in enumerate(chosen, 1)}
        shown = {p.key for p in chosen + rest} if only else set(by_key)       # 핵심 주제에 적을 수 있는 논문
        topics = [(t, [by_key[r] for r in t.get("papers") or [] if r in shown]) for t in review_sec.get("topics") or []]
        if only:
            topics = [(t, about) for t, about in topics if about]             # 싣지 않은 논문만의 주제는 뺀다
        if topics:
            parts = []
            for i, (t, about) in enumerate(topics):
                refs = "".join(
                    '<div style="font-size:12.5px;line-height:1.55;color:#6b7280;margin-top:3px;">'
                    + (f'<b style="color:#1d4ed8;">#{number[p.key]}</b> · ' if p.key in number else
                       f'{scores.get(p.key, {}).get("score", "?")}/10 · ')
                    + f'{esc(p.title)}</div>' for p in about)
                sep = "border-top:1px solid #f1f3f5;" if i else ""
                parts.append(f'<div style="{sep}padding:{12 if i else 2}px 0 {10 if i < len(topics) - 1 else 0}px;">'
                             f'<div style="font-size:15.5px;font-weight:700;color:#4338ca;">{esc(t.get("name"))}</div>'
                             f'<div style="font-size:14.5px;line-height:1.65;color:#374151;margin-top:3px;">'
                             f'{marked(t.get("summary"), matcher.marks(*about))}</div>{refs}</div>')
            rows.append(box(say("핵심 주제", "Key topics"), "".join(parts)))
        if chosen:
            rows.append(section_head(say("꼭 볼 논문", "Must-read papers"), len(chosen), "⭐"))
            for i, p in enumerate(chosen, 1):
                r = {"score": int(scores.get(p.key, {}).get("score", 0)), "reason": str(scores.get(p.key, {}).get("reason", "")),
                     "by": by}
                rows.append(summary_card(p, theme, matcher, i, r["score"], r["reason"], summaries[p.key], by)
                            if summaries.get(p.key) else         # 요약이 온 뒤에 설정을 바꾸면 요약이 없을 수 있다
                            extract_card(p, theme, matcher, n=i, review=r))
        else:
            rows.append(box("", _plain_text(
                say(f"이번에는 {must}점 이상인 논문이 없어 실을 논문이 없습니다.",
                    f"No paper reached {must}/10 this time, so there is nothing to list.") if only else
                say("이번에는 기준을 넘는 꼭 볼 논문이 없었습니다. 아래 평가 목록을 참고하세요.",
                    "No paper reached the must-read score this time. See the ratings below."))))
        if rest:
            def rating(p: Paper) -> str:
                sc, why = score(p), scores.get(p.key, {}).get("reason")
                color = "#166534" if sc >= 9 else "#1e40af" if sc >= 7 else "#6b7280"
                rated = f'<b style="color:{color};">{sc}/10</b>' if sc >= 0 else say("평가 전", "not rated yet")
                return f"{rated} · {journal_html(p)}" + (f" · {esc(why)}" if why else "")

            rows.append(titles(say("그 밖의 꼭 볼 논문", "More must-read papers") if only else say("함께 평가한 논문", "Also rated"),
                               rest, rating))
        left = left_out(cut, rule.max_papers, theme, sum(1 for p in cut if score(p) >= must))
        if only and unrated:
            left += (" " if left else "") + say(f"{by} 가 평가하지 않은 논문 {unrated}편은 싣지 않았습니다.",
                                                f"{many(unrated, 'paper')} that {by} did not rate {'is' if unrated == 1 else 'are'} "
                                                "not listed.")
        if left:
            rows.append(small_line(esc(left)))
        picked = (say(f"{must}점 이상인 논문만, 요약은 {rule.count_label}", f"only papers with {must}/10 or more, {rule.count_label} with a summary")
                  if only else say(f"{must}점 이상 {rule.count_label}", f"{rule.papers_label} with {must}/10 or more"))
        footer = say(f"<b>평가·요약</b> · {esc(by)} · {picked}. AI 가 쓴 요약이니 중요한 내용은 원문으로 확인하세요.",
                     f"<b>Scores and summaries</b> · {esc(by)} · {picked}. "
                     "An AI wrote the summaries, so please check anything important in the paper itself.")
        most = rule.max_papers
    else:
        most = rule.max_picks if only else rule.max_papers       # 꼭 볼 논문만 싣는 메일은 후보도 카드로 보일 만큼만
        ranked = sorted(candidates, key=lambda p: (-p.match(theme).score, p.key))
        listed = ranked[:most or None]
        chosen, rest = listed[:rule.max_picks], listed[rule.max_picks:]
        candidate = say(" 후보", " (candidates)")
        kicker += candidate
        subject = subject_line(period.mail_name + candidate, len(chosen), period.short_label, theme, test)
        heading = say(f"{period.title} 관심 논문 상위 {len(chosen)}편",
                      f"{period.title} top {many(len(chosen), 'match', 'matches')}")
        sub = say(f"{when} 관심 논문 {total}편 가운데 관심사 점수가 높은 순입니다.",
                  f"The highest interest scores among the {many(total, 'paper')} from {when} that match your interests.")
        if by:
            why = say(f"{esc(by)} 요약이 {cfg.wait_until.strftime('%H:%M')}까지 오지 않아 관심사 점수로 고른 후보를 먼저 보냅니다. "
                      "요약이 나중에 오면 요약 메일을 한 번 더 보냅니다.",
                      f"The {esc(by)} summaries had not arrived by {cfg.wait_until.strftime('%H:%M')}, so here are the candidates "
                      "by interest score. If the summaries come later, a mail with them follows.")
        else:
            why = say("AI 요약 없이 관심사 점수로 고른 후보입니다.", "These candidates were picked by interest score, without AI summaries.")
        if ask:
            why += say(" 맨 아래 'AI 요약 받기'대로 하면 채팅으로 바로 요약을 받을 수 있습니다.",
                       " To get summaries from a chat right away, follow 'Get AI summaries' at the bottom.")
        rows.append(notice(why, "yellow"))
        rows.append(section_head(say("후보 논문", "Candidates"), len(chosen)))
        rows.extend(extract_card(p, theme, matcher, n=i) for i, p in enumerate(chosen, 1))
        if rest:
            rows.append(titles(say("다음 순위 후보", "Next in line"), rest, lambda p: f"{journal_html(p)} · {_interest_score(p, theme)}"))
        left = "" if only else left_out(ranked[len(listed):], most, theme)
        if left:
            rows.append(small_line(left))
        if ask:
            rows.append(ask_box(ask))
        footer = say("<b>고른 기준</b> · 관심사 점수 (20점 만점: 키워드 10 · 주목 저자 5 · 연구 요약과 겹치는 정도 5). "
                     "AI 평가 전입니다.",
                     "<b>How they were picked</b> · interest score (out of 20: keywords 10, authors you follow 5, similarity to "
                     "your research summary 5). No AI has rated them yet.")
    footer += count_note(most) + impact_note(chosen + rest, period.send_date)
    pre = " / ".join(p.title for p in chosen[:3])
    html_out = page(subject, kicker, heading, sub, rows, footer, theme, pre)
    text = _periodic_text(subject, chosen, rest if only else [], total, review_sec, left) + _ask_text(ask) + ending()
    return Mail(subject, html_out, text, _attached(ask))


def _periodic_text(subject: str, chosen: list[Paper], more: list[Paper], total: int, review_sec: dict | None, left: str) -> str:
    """more 는 제목만 보일 꼭 볼 논문."""
    lines = [subject, ""]
    scores, summaries = (review_sec or {}).get("scores") or {}, (review_sec or {}).get("summaries") or {}
    for i, p in enumerate(chosen, 1):
        lines += [f"#{i} {p.title}", *(f"   {x}" for x in authors_text(p)), f"   {journal_text(p)} · {p.pub_date} · {p.url}",
                  *_summary_text(summaries.get(p.key) or {}), ""]
    if more:
        lines += [*(f"{scores[p.key]['score']}/10 {p.title} · {journal_text(p)} · {p.url}" for p in more), ""]
    lines.append(say(f"(관심 논문 {total}편 중)", f"(out of {many(total, 'paper')} matching your interests)")
                 + (f" {left}" if left else ""))
    return "\n".join(lines)


# --------------------------------------------------------------------------- 메일 창구 답장

REPLY_CARDS = 5      # 찾은 논문 가운데 카드로 보여 줄 편수 (나머지는 제목만)
# 답장의 소제목 (한국어, 영어)
ADDED, REMOVED = ("더한 것", "Added"), ("뺀 것", "Removed")
DUPLICATES = ("이미 있어 그대로 둔 것", "Already there, left as is")
NOT_FOUND = ("관심사에 없어 빼지 못한 것", "Not in your interests, so not removed")
OVERVIEW = ("지금 관심사", "Your interests now")
HOW_TO = ("메일 창구 쓰는 법", "How to write a mail request")


def _section_lists(lists: dict[str, list[str]], size: int = 14.5) -> str:
    out = ""
    for key, items in lists.items():
        out += (f'<div style="font-size:13px;font-weight:700;color:#374151;margin:8px 0 3px;">{esc(section_name(key))}</div>'
                + bullets(items, size=size))
    return out


def _tag(text: str, color: str, top: int) -> str:
    return f'<div style="font-size:14px;font-weight:800;color:{color};margin:{top}px 0 2px;">{esc(text)}</div>'


def _reply_subject(original: str) -> str:
    s = " ".join(clean_subject(original).split())[:150]
    return f"Re: {s}" if s else say("메일 창구 답장", "Reply to your mail request")


def _found_rows(f: "Found") -> list[str]:
    theme = f.scoring.name if f.scoring else ""
    matcher = Matcher(f.scoring) if f.scoring else None
    terms = ", ".join(f.terms)
    terms = terms if len(terms) <= 90 else terms[:88] + "…"
    shown = f.papers[:LOOKUP_SHOW]
    rows = [section_head(f"{say('찾기', 'Search')} · {terms}", len(shown) if not f.problem else None, "🔎")]
    order = (say("그 문장과 가까운 순", "closest to your sentence first") if f.sentences else
             say("찾은 말·주목 저자·연구 요약과 가까운 순",
                 "closest to the search terms, the authors you follow and your research summary first"))
    limited = say(f" (관련도 상위 {LOOKUP_LIMIT}편을 살펴봄)", f" (looked at the {LOOKUP_LIMIT} most relevant)")
    scope = (say(f"최근 {f.days}일 · Europe PMC 에서 {f.total:,}편",
                 f"last {many(f.days, 'day')} · {f.total:,} found in Europe PMC")
             + (limited if f.total > LOOKUP_LIMIT else "") + f" · {order}")
    if f.problem:
        rows.append(notice(f"{esc(f.problem)}<br>{_send_again()}", "red"))
        return rows
    if not shown:
        nothing = say("찾은 논문이 없습니다. 말을 줄이거나 기간을 늘려 보세요 (예: <b>기간: 90일</b>).",
                      "No papers found. Try fewer words or a longer period (for example <b>period: 90 days</b>).")
        rows.append(box("", _plain_text(f"{esc(scope)}<br>{nothing}")))
        return rows
    rows.append(f'<tr><td style="padding:0 4px 10px;font-size:13px;line-height:1.6;color:#6b7280;">{esc(scope)}</td></tr>')
    mine = Matcher(f.interests) if f.interests else None     # 찾은 말과 함께 내 관심사 키워드도 굵게
    rows.extend(extract_card(p, theme, matcher, matcher.marks(p) + (mine.marks(p) if mine else []))
                for p in shown[:REPLY_CARDS])
    rest = shown[REPLY_CARDS:]
    if rest:
        items = [(p.title, p.url, f"{journal_html(p)} · {esc(p.pub_date)} · {say('점수', 'score')} "
                 + score_text(p.match(theme).score) + (say(" · 프리프린트", " · preprint") if p.preprint else "")) for p in rest]
        rows.append(box(say(f"다음 {len(rest)}편", f"{len(rest)} more"), title_list(items)))
    rows.append(f'<tr><td style="padding:0 4px 16px;font-size:13.5px;"><a href="{esc(f.url)}" style="color:#2563eb;'
                f'text-decoration:none;">{say("Europe PMC 에서 모두 보기", "See all in Europe PMC")} ↗</a></td></tr>')
    return rows


def _help_html() -> str:
    rows = "".join(
        f'<tr><td style="padding:7px 0;border-bottom:1px solid #f1f3f5;vertical-align:top;">'
        f'<div style="font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;color:#111827;'
        f'word-break:break-word;">{esc(ex)}</div>'
        f'<div style="font-size:13px;line-height:1.55;color:#6b7280;margin-top:2px;">{esc(what)}</div></td></tr>'
        for ex, what in help_items())
    notes = "".join(f'<li style="margin:3px 0;">{esc(n)}</li>' for n in help_notes())
    return (f'<div style="font-size:14px;line-height:1.65;color:#374151;margin-bottom:8px;">{esc(say(*HELP_INTRO))}</div>'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>'
            f'<ul style="margin:10px 0 0;padding-left:18px;font-size:13px;line-height:1.6;color:#4b5563;">{notes}</ul>')


def _help_text() -> str:
    return "\n".join([say(*HELP_INTRO), ""] + [f"{ex}\n    {what}" for ex, what in help_items()] + ["", *help_notes()]) + "\n"


def _send_again() -> str:
    return say("잠시 뒤 다시 보내 주세요.", "Please send it again in a little while.")


def _went_wrong() -> str:
    return say("요청을 처리하다 문제가 생겼습니다.", "Something went wrong while handling your request.")


def reply(original_subject: str, out: "Outcome", cfg: Config, now: dt.datetime, repo_url: str = "") -> Mail:
    """메일 창구 답장: 고친 것, 찾은 논문, 지금 관심사, 쓰는 법."""
    req = out.request
    subject = _reply_subject(original_subject)
    rows: list[str] = []
    file_link = (f' <a href="{esc(repo_url)}/blob/main/{interests_file()}" style="color:#2563eb;text-decoration:none;">'
                 + say(f"{interests_file()} 보기", f"Open {interests_file()}") + " ↗</a>") if repo_url else ""
    if out.error:
        rows.append(notice(f"<b>{_went_wrong()}</b> {_send_again()} ({esc(out.error)})", "red"))
    if out.too_big:
        rows.append(notice(say("메일이 너무 커서(첨부 파일 등) 읽지 않았습니다. 첨부 없이 글로만 다시 보내 주세요.",
                               "The mail was too big to read (attachments, for example). Please send it again as plain text "
                               "without attachments."), "yellow"))
    if req.problems:
        rows.append(notice(f"<b>{say('읽지 못한 줄', 'Lines that could not be read')}</b><br>"
                           + "<br>".join(esc(p) for p in req.problems), "yellow"))
    if out.edit_error:
        rows.append(notice(f"<b>{say('관심사를 고치지 못했습니다.', 'Your interests could not be changed.')}</b> "
                           + esc(out.edit_error), "red"))
    e = out.edit
    if e is not None:
        inner = ""
        if e.added:
            inner += _tag(f"＋ {say(*ADDED)}", "#166534", 0) + _section_lists(e.added)
        if e.removed:
            inner += _tag(f"－ {say(*REMOVED)}", "#991b1b", 12 if inner else 0) + _section_lists(e.removed)
        if e.duplicates:
            inner += _tag(say(*DUPLICATES), "#6b7280", 12 if inner else 0) + _section_lists(e.duplicates, 13.5)
        if e.not_found:
            inner += _tag(say(*NOT_FOUND), "#92400e", 12 if inner else 0) + bullets(e.not_found, size=13.5)
        if e.themes:
            inner += f'<div style="font-size:13px;color:#6b7280;margin-top:8px;">{_theme_label(", ".join(e.themes))}</div>'
        if out.saved:
            when = say("다음 자동 실행부터 매일·정기 메일에 반영됩니다. 잘못 들어갔으면 <b>빼기: …</b> 로 보내 주세요.",
                       "This takes effect in the daily and periodic mails from the next automatic run. To undo something, send "
                       "<b>remove: …</b>.")
            inner += f'<div style="margin-top:12px;font-size:13.5px;line-height:1.65;color:#4b5563;">{when}{file_link}</div>'
        rows.append(box(say("관심사 고침", "Interests changed") if out.saved else say("관심사 그대로", "Interests unchanged"), inner))
    for f in out.found:
        rows.extend(_found_rows(f))
    if out.overview is not None:
        parts = []
        for name, lists in out.overview:
            head = (f'<div style="font-size:14.5px;font-weight:800;color:#5b21b6;margin:10px 0 2px;">{_theme_label(name)}'
                    '</div>') if name else ""
            empty = f'<div style="font-size:13.5px;color:#6b7280;">{say("(목록 없음)", "(nothing listed)")}</div>'
            parts.append(head + (_section_lists(lists, 13.5) if lists else empty))
        rows.append(box(say(*OVERVIEW), "".join(parts) + (
            f'<div style="margin-top:10px;font-size:13px;">{file_link}</div>' if file_link else "")))
    if out.help:
        if req.empty and not req.help and not out.too_big:
            rows.append(notice(say("메일에서 명령을 찾지 못했습니다. 아래처럼 한 줄에 하나씩 '이름: 값' 으로 적어 주세요.",
                                   "No command was found in your mail. Please write one per line as 'name: value', as below.")))
        rows.append(box(say(*HOW_TO), _help_html()))

    n_found = sum(min(len(f.papers), LOOKUP_SHOW) for f in out.found)
    found = say(f"찾은 논문 {n_found}편", f"{many(n_found, 'paper')} found")
    if out.error:
        heading = say("요청을 처리하지 못했어요", "Your request could not be handled")
    elif out.saved:
        heading = say("관심사를 고쳤어요", "Your interests are updated")
    elif out.edit_error:
        heading = say("관심사를 고치지 못했어요", "Your interests could not be changed")
    elif e is not None:
        heading = say("관심사는 그대로예요", "Your interests stay as they were")
    elif out.found:
        heading = found
    elif out.overview is not None:
        heading = say(*OVERVIEW)
    else:
        heading = say(*HOW_TO)
    bits = []
    if e is not None:
        add_n = sum(len(v) for v in e.added.values())
        rm_n = sum(len(v) for v in e.removed.values())
        if add_n:
            bits.append(say(f"{add_n}개 더함", f"{add_n} added"))
        if rm_n:
            bits.append(say(f"{rm_n}개 뺌", f"{rm_n} removed"))
    if out.found and heading != found:
        bits.append(found)
    if bits:
        sub = esc(" · ".join(bits))
    elif out.error:
        sub = _send_again()
    elif heading == say(*HOW_TO):
        sub = say("이 주소로 메일을 보내면 관심사를 고치거나 바로 논문을 찾아 답장해 드려요.",
                  "Send a mail to this address to change your interests or to get search results by reply.")
    else:
        sub = say("보내 주신 메일을 이렇게 처리했습니다.", "This is what was done with your mail.")
    desk = say("메일 창구", "Mail requests")
    kicker = f"{show_date(now.date())} {now.strftime('%H:%M')} · {desk}"
    footer = f"<b>{desk}</b> · " + say("받은 메일을 규칙대로 읽어 처리합니다 (AI 아님). 찾기 출처는 Europe PMC 입니다.",
                                      "Your mail is read by fixed rules (no AI). Searches use Europe PMC.")
    footer += impact_note([p for f in out.found for p in f.papers[:LOOKUP_SHOW]], now.date())
    pre = " / ".join(p.title for f in out.found for p in f.papers[:2]) or heading
    html_out = page(subject, kicker, heading, sub, rows, footer, "", pre)
    return Mail(subject, html_out, _reply_text(subject, out) + ending())


def _reply_text(subject: str, out: "Outcome") -> str:
    lines = [subject, ""]
    req = out.request
    if out.error:
        lines += [f"{_went_wrong()} {_send_again()} ({out.error})", ""]
    if out.too_big:
        lines += [say("메일이 너무 커서 읽지 않았습니다. 첨부 없이 글로만 다시 보내 주세요.",
                      "The mail was too big to read. Please send it again as plain text without attachments."), ""]
    for p in req.problems:
        lines.append(f"! {p}")
    if out.edit_error:
        lines += [say("관심사를 고치지 못했습니다: ", "Your interests could not be changed: ") + out.edit_error, ""]
    e = out.edit
    if e is not None:
        for title, lists in ((ADDED, e.added), (REMOVED, e.removed), (DUPLICATES, e.duplicates)):
            for key, items in lists.items():
                lines += [f"[{say(*title)} · {section_name(key)}]"] + [f"- {x}" for x in items]
        if e.not_found:
            lines += [f"[{say(*NOT_FOUND)}]"] + [f"- {x}" for x in e.not_found]
        lines.append("")
    for f in out.found:
        lines.append(say(f"[찾기 · {', '.join(f.terms)} · 최근 {f.days}일 · Europe PMC {f.total}편]",
                         f"[Search · {', '.join(f.terms)} · last {many(f.days, 'day')} · {f.total} in Europe PMC]"))
        if f.problem:
            lines.append(f"! {f.problem}")
        for i, p in enumerate(f.papers[:LOOKUP_SHOW], 1):
            lines += [f"{i}. {p.title}", f"   {journal_text(p)} · {p.pub_date} · {p.url}"]
        if not f.papers and not f.problem:
            lines.append(say("찾은 논문이 없습니다.", "No papers found."))
        lines += [say("모두 보기: ", "See all: ") + f.url, ""]
    if out.overview is not None:
        lines.append(f"[{say(*OVERVIEW)}]")
        for name, lists in out.overview:
            if name:
                lines.append(f"# {say('테마', 'Theme')}: {name}")
            for key, items in lists.items():
                lines += [f"## {section_name(key)}"] + [f"- {x}" for x in items]
        lines.append("")
    if out.help:
        lines.append(_help_text())
    return "\n".join(lines)
