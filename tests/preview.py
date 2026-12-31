"""메일 미리보기: 시험용 논문으로 매일(요약 있는 날·없는 날·요약본)·주간 메일과 메일 창구 답장 HTML 을 preview/ 에 만든다.
설치 페이지도 파일 하나(setup.html)로 만든다. 올려 둔 페이지와 똑같이 진짜로 설정하므로, 보기만 하려면 '설정하기' 앞에서 멈춘다.

  python3 tests/preview.py          config.toml 의 말로 preview/ 에
  python3 tests/preview.py en       영어로 preview/en/ 에 (ko 면 한국어로 preview/ko/ 에)

example.html 은 가상의 논문 한 편으로 만든 메일로, README 의 그림(.github/메일-예시.png, mail-example.png)은 이것을 찍은 것이다.
"""

import base64
import datetime as dt
import hashlib
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from helpers import ENGLISH_INTERESTS, INTERESTS, ROOT, FakeSearcher, sample_config, sample_interests, sample_papers  # noqa: E402

from paperdigest import ask, config, impact, interests, lang, lookup, mailcmd, periods, render, review  # noqa: E402
from paperdigest.edit import InterestsDoc  # noqa: E402
from paperdigest.inbox import Outcome  # noqa: E402
from paperdigest.lang import say  # noqa: E402
from paperdigest.match import Matcher  # noqa: E402
from paperdigest.models import Author, Impact, Paper  # noqa: E402

from test_docs import EDITIONS, PAGE  # noqa: E402


def example() -> render.Mail:
    """README 그림: 논문·저자·학술지·결과가 모두 가상인 일일 메일."""
    profile = interests.parse(say("## 키워드\n- mitophagy, 미토파지\n- PINK1, Parkin\n## 주목 저자\n- Gildong Hong\n",
                                  "## Keywords\n- mitophagy\n- PINK1, Parkin\n## Authors to follow\n- Gildong Hong\n")).profiles[0]
    p = Paper(key="MED:1", title=say("[예시]", "[Example]") + " PINK1 activity sets the pace of mitophagy in human neurons",
              journal="Example J Cell Biol", pub_date="2026-12-17", impact=Impact("7.4", 2025),
              authors=[Author("Seong", "CH", places=[0]), Author("Lee", "MR", places=[0]), Author("Hong", "GD", "Gildong", places=[1])],
              affiliations=["Namwon University, South Korea", "Hwalbin Institute of Biology, South Korea"])
    p.themes[""] = Matcher(profile).evaluate(p)
    result = {"score": 9, "reason": say("PINK1 활성과 미토파지 속도를 직접 잰 연구",
                                        "Measures PINK1 activity and the speed of mitophagy directly"), "summary": {
        "basis": "full_text",
        "conclusions": [say("PINK1 활성이 손상된 미토콘드리아를 없애는 속도를 정한다.",
                            "PINK1 activity sets how fast damaged mitochondria are cleared.")],
        "results": [say("사람 신경세포에서 PINK1 활성을 절반으로 낮추자 미토파지가 두 배 넘게 느려졌다.",
                        "Halving PINK1 activity in human neurons slowed mitophagy more than twofold."),
                    say("Parkin 을 늘려도 느려진 속도는 돌아오지 않았다.", "Extra Parkin did not bring the speed back."),
                    say("PINK1 을 다시 넣자 하루 안에 회복되었다.", "Putting PINK1 back restored it within a day.")],
        "relevance": [say("내 연구 주장 1(PINK1 활성이 먼저 필요함)을 뒷받침한다.",
                          "Supports your research claim 1 (PINK1 activity is needed first).")]}, "by": "Claude"}
    return render.daily([p], profile, sample_config(), dt.date(2026, 12, 18), next_weekly(), reviews={p.key: result})


def next_weekly() -> str:
    """run.next_periodic_label 이 주는 것과 같은 모양."""
    return say("12월 21일 (월) 주간 주목 논문", "Weekly top papers mail on Mon, Dec 21")


def setup_page(html: str, folders: list[Path]) -> str:
    """설치 페이지를 파일 하나로: 코드와 그림을 안에 넣는다. 하는 일은 올려 둔 페이지와 똑같다 (진짜 GitHub 창이 열리고 설정도 된다).
    넣은 코드만 돌게 하고(sha256), 연결할 수 있는 곳도 GitHub 와 Europe PMC 뿐인 것은 그대로 둔다."""
    def find(name: str) -> Path:
        return next(f / name for f in folders if (f / name).is_file())

    def read(name: str) -> str:
        return find(name).read_text(encoding="utf-8")

    def data(name: str, kind: str) -> str:
        return f"data:image/{kind};base64," + base64.b64encode(find(name).read_bytes()).decode()

    def inside(tag: str, code: str) -> str:
        code = "\n" + code.replace("</script", "<\\/script")
        marks[tag].append("'sha256-" + base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() + "'")
        return f"<{tag}>{code}</{tag}>"

    marks: dict[str, list[str]] = {"script": [], "style": []}
    picture = data("setup/plane.svg", "svg+xml")
    html = re.sub(r'(?m)^<meta property="og:.*\n', "", html)
    html = html.replace('<link rel="stylesheet" href="setup/style.css">', inside("style", read("setup/style.css")))
    html = re.sub(r'<script src="([^"]+)"></script>', lambda m: inside("script", read(m[1]).replace("setup/plane.svg", picture)), html)
    html = html.replace("setup/plane.svg", picture)
    return html.replace("script-src 'self'; style-src 'self'; img-src 'self' data:",
                        f"script-src {' '.join(marks['script'])}; style-src {marks['style'][0]}; img-src data:")


def main(language: str = "") -> None:
    config.set_language(ROOT / "config.toml")
    if language:
        lang.use(language)
    os.environ.update(GITHUB_SERVER_URL="https://github.com", GITHUB_REPOSITORY="OWNER/PaperDigest")     # 메일에 실제처럼 저장소로 가는 링크가 나오게
    out = ROOT / "preview" / language
    out.mkdir(parents=True, exist_ok=True)
    cfg, ints = sample_config(), sample_interests()
    profile = ints.profiles[0]
    m = Matcher(profile)
    papers = []
    for p in sample_papers():
        tm = m.evaluate(p)
        if tm:
            p.themes[""] = tm
            p.day = "2026-12-15"
            papers.append(p)
    journals = impact.Journals(ROOT, {}, dt.date(2026, 12, 16))
    journals.label(papers)

    def attached(name: str) -> ask.Ask:         # 요약 없이 나가는 메일에 붙는 부탁 파일
        return ask.Ask(f"papers-for-ai-{name}.txt", "", f"https://github.com/OWNER/PaperDigest/new/main?filename=review/{name}.json")
    daily = render.daily(papers, profile, cfg, dt.date(2026, 12, 16), next_weekly(), ask=attached("daily-2026-12-16"))
    (out / "daily.html").write_text(daily.html, encoding="utf-8")

    period = periods.parse_id("weekly-2026-12-21")
    sec = {"theme": "", "scores": {
        "MED:41500001": {"score": 9, "reason": say("PRG-1 표적 인식 규칙을 직접 다룬 연구로 내 주장 1과 바로 맞닿음",
                                                   "Tests how PRG-1 recognizes targets, right on research claim 1")},
        "PPR:PPR1100001": {"score": 6, "reason": say("선충 Argonaute 의 바이러스 방어 역할, 생식세포 소형 RNA 와는 거리가 있음",
                                                     "Worm Argonautes in antiviral defense, some way from germline small RNAs")}},
        "summaries": {
            "MED:41500001": {
                "basis": "full_text",
                "conclusions": say(["PRG-1 은 씨앗 부위의 불일치를 상당히 허용해, piRNA 가 생식세포 전사체 대부분을 감시할 수 있다.",
                                    "piRNA 표적화 뒤 22G-RNA 증폭에는 MUT-16 이 꼭 필요하다."],
                                   ["PRG-1 tolerates many seed mismatches, so piRNAs can survey most germline transcripts.",
                                    "Amplifying 22G-RNAs after piRNA targeting requires MUT-16."]),
                "results": say(["씨앗 2~7번 위치에 불일치가 하나 있어도 표적 침묵이 유지되었다.",
                                "보조 부위(14~19번) 쌍이 씨앗 불일치를 보완했다.",
                                "mut-16 돌연변이에서는 piRNA 표적에 22G-RNA 가 생기지 않았다.",
                                "CSR-1 표적 유전자는 piRNA 표적 부위가 있어도 침묵되지 않았다.",
                                "21U-RNA 양을 낮추면 표적 침묵이 세대가 지나며 서서히 풀렸다."],
                               ["Targets stayed silent with one mismatch at seed positions 2–7.",
                                "Supplementary pairing (positions 14–19) made up for a seed mismatch.",
                                "In mut-16 mutants, piRNA targets gained no 22G-RNAs.",
                                "CSR-1 target genes were not silenced even with a piRNA target site.",
                                "With fewer 21U-RNAs, silencing faded over the generations."]),
                "relevance": say(["내 주장 1(불완전 염기쌍으로 대부분의 전사체 감시)을 직접 뒷받침한다.",
                                  "CSR-1 보호 결과는 주장 2(자기 전사체 허가)와도 이어진다."],
                                 ["Directly supports research claim 1 (piRNAs tolerate some mismatches).",
                                  "The CSR-1 result shows where that silencing stops, which bears on claim 2."])},
            "PPR:PPR1100001": {
                "basis": "abstract",
                "conclusions": say(["Orsay 바이러스 감염 때 여러 Argonaute 의 위치와 양이 바뀐다."],
                                   ["Orsay virus infection changes where several Argonautes are and how much of them there is."]),
                "results": say(["감염 뒤 몇몇 Argonaute 가 세포 안 위치를 옮겼다.",
                                "RDE-1 과 함께 다른 WAGO 들도 감염 경과에 영향을 주었다.",
                                "Argonaute 결손 조합에 따라 바이러스 양이 달랐다."],
                               ["Some Argonautes moved within the cell after infection.",
                                "Other WAGOs shaped the course of infection together with RDE-1.",
                                "Viral load depended on which Argonautes were missing."]),
                "relevance": say(["바이러스 방어 경로의 Argonaute 동역학으로, 생식세포 WAGO 경로와 비교해 볼 만하다."],
                                 ["Argonaute dynamics in antiviral defense, worth comparing with the germline WAGO pathway."])}},
        "topics": [{"name": say("piRNA 표적 인식 규칙", "Rules of piRNA target recognition"),
                    "summary": say("씨앗 불일치 허용과 22G-RNA 증폭 조건이 밝혀졌다.",
                                   "How many seed mismatches are tolerated, and what 22G-RNA amplification needs."),
                    "papers": ["MED:41500001"]},
                   {"name": say("선충 Argonaute 의 항바이러스 역할", "Worm Argonautes against viruses"),
                    "summary": say("감염 중 Argonaute 동역학을 추적했다.", "Argonautes were followed through an infection."),
                    "papers": ["PPR:PPR1100001"]}]}
    sec_obj = review.Section(period, profile, papers)
    picks = review.choose(sec_obj, review.scores_of(sec), cfg.weekly, cfg.must_read_score)
    weekly = render.periodic(period, profile, cfg, papers, sec, picks, by="Gemini")
    (out / "weekly.html").write_text(weekly.html, encoding="utf-8")
    fallback = render.periodic(period, profile, cfg, papers, None, [], ask=attached(period.id))
    (out / "weekly-fallback.html").write_text(fallback.html, encoding="utf-8")

    # 매일 메일, AI 요약이 온 날 (주간과 같은 점수·요약을 그대로 씀)과 요약 없이 보낸 뒤 온 날
    reviews = {k: {"score": v["score"], "reason": v["reason"], "summary": sec["summaries"].get(k), "by": "ChatGPT"}
               for k, v in sec["scores"].items()}
    daily_review, daily_again = (render.daily(papers, profile, cfg, dt.date(2026, 12, 16), next_weekly(),
                                              reviews=reviews, again=again) for again in (False, True))
    (out / "daily-review.html").write_text(daily_review.html, encoding="utf-8")
    (out / "daily-again.html").write_text(daily_again.html, encoding="utf-8")

    # 메일 창구 답장: 키워드·저자 더하기 + 찾기
    now = dt.datetime(2026, 12, 16, 10, 47, tzinfo=dt.timezone(dt.timedelta(hours=9)))
    asked = say("관심사 추가하고 찾아 줘", "Please add these and search")
    req = mailcmd.parse_request(asked, say(
        "키워드: CSR-2, PRG-1 (함께: elegans)\n저자: Alla Grishok\n찾기: piRNAs survey germline transcripts through imperfect "
        "pairing\n기간: 2주",
        "keyword: CSR-2, PRG-1 (with: elegans)\nauthor: Alla Grishok\nfind: piRNAs survey germline transcripts through "
        "imperfect pairing\nperiod: 2 weeks"))
    doc = InterestsDoc(say(INTERESTS, ENGLISH_INTERESTS).read_text(encoding="utf-8"))
    edit = None
    for c in req.adds:
        edit = doc.add(c.section, c.values, None, edit)
    def search(query, limit=300):     # 시험용 논문 가운데 문장의 낱말이 하나라도 있는 것 (Europe PMC 의 OR 검색처럼)
        words = lookup.content_words(req.searches[0].values[0])
        recs = [r for r in FakeSearcher().records
                if any(w in (r.get("title", "") + " " + r.get("abstractText", "")).lower() for w in words)]
        return recs, len(recs)
    found = [lookup.find(c.values, req.period_days, profile, now.date(), searcher=search) for c in req.searches]
    for f in found:
        journals.label(f.papers)
    answer = render.reply(asked, Outcome(req, edit=edit, saved=True, found=found), cfg, now, "https://github.com/OWNER/PaperDigest")
    (out / "reply.html").write_text(answer.html, encoding="utf-8")
    hello = say("안녕하세요", "Hello")
    helped = render.reply(hello, Outcome(mailcmd.parse_request(hello, say("잘 받고 있어요", "The mails arrive well")), help=True), cfg, now)
    (out / "reply-help.html").write_text(helped.html, encoding="utf-8")
    shown = example()
    (out / "example.html").write_text(shown.html, encoding="utf-8")
    for e in EDITIONS:
        if ("ko", "en")[e.side] == lang.current():
            (out / "setup.html").write_text(setup_page(e.read(PAGE), [e.path(PAGE).parent, ROOT / "docs"]), encoding="utf-8")
    for mail in (daily, daily_review, daily_again, weekly, fallback, answer, helped, shown):
        print(mail.subject)
    print(f"→ {out}/daily.html, daily-review.html, daily-again.html, weekly.html, weekly-fallback.html, reply.html, reply-help.html, "
          "example.html, setup.html")


if __name__ == "__main__":
    main(*sys.argv[1:2])
