"""프로그램의 버전(마지막으로 고친 날)과 만든 사람의 연락처. 모든 메일의 맨 아래와 설치 페이지에 작게 보인다 (사용자 요청, 2026-12-31).

VERSION 과 CODE 는 손으로 고치지 않는다. 프로그램(paperdigest/)이나 설치 페이지(docs/setup/)를 고친 뒤 python3 tests/test_docs.py --write 를
실행하면 오늘 날짜가 되고, 잊으면 tests/test_docs.py 가 알려 준다. 세 저장소가 같은 파일을 쓰므로 버전도 언제나 같다.
"""

VERSION = "2027-01-01"
CODE = "af483383d205"                       # 그날의 프로그램인지 알아보는 지문
CONTACT = "willowyu99@gmail.com"            # 만든 사람이 공개하기로 한 주소. 저장소에 적는 메일 주소는 이것 하나뿐이다
