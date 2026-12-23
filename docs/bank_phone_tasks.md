# 은행별 전화상담 업무 정리

2026-12-22에 각 은행의 공식 페이지를 직접 읽고 정리했다. 출처가 '사용자 확인'인 칸은 공식 페이지에 없어 사용자가 알려 준 내용이다. 일반·카드·대출·사기로 나눴고, 여러 카테고리에 걸치는 업무는 해당하는 곳마다 적었다. 카테고리를 나눈 것은 Claude의 판단이다.

- **전화로 됨**: 고객센터 전화(ARS나 상담원)로 처리할 수 있다. ARS 메뉴는 누르는 번호다.
- **영업점·앱**: 영업점이나 앱에서 하라고 안내한다.
- 기업은행은 전화 업무 안내를 찾지 못해 넣지 않았다. 번호와 시간은 은행이 바꿀 수 있다.
- 이 문서는 `rebuild/kb/banks.yaml`로 만든다(`rebuild/bank/make_doc.py`). 챗봇도 같은 파일을 읽는다.

## 한눈에 비교

| 업무 | 하나은행 | 국민은행 | 우리은행 | 신한은행 | 농협은행 | 아이엠뱅크 |
| --- | --- | --- | --- | --- | --- | --- |
| 입금자 확인 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 잔액 조회 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 거래내역 조회 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 이체 한도 확인 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 이체 한도 낮추기 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 영업점·앱 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 이체 한도 올리기 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 |
| 이체 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 자동이체 신청·해지 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 예금·적금 가입과 해지 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 영업점·앱 | 전화로 됨 |
| 분실신고 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 고객정보 변경 | 전화로 됨 | 전화로 됨 | 영업점·앱 | 전화로 됨 | 전화로 됨 | 영업점·앱 |
| 비밀번호 오류 해제 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 | 영업점·앱 |
| 카드 분실신고 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 카드 이용한도 확인 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 카드 결제금액 확인 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 대출 조회 (챗봇이 직접 처리) | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 대출이자 납부와 상환 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |
| 대출 만기 연장 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 | 전화로 됨 |

챗봇이 직접 처리하는 업무도 그 은행에서 '전화로 됨'일 때만 처리한다. 지금은 가상 데이터에서만 동작한다.

## 하나은행

대표번호 1588-1111, 1599-1111 · 상담원 24시간(예·적금, 기업, 퇴직연금, 펀드 상담은 평일 9~18시)

### 하나은행 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | 3 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 4 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 송금 | 전화로 됨 | 하나은행 1, 다른 은행 2 | 24시간 | 하나은행 무료, 다른 은행 500원 | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 예약이체 | 전화로 됨 | 5 → 2 → 4 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 자동이체 신청·해지 | 전화로 됨 | 5 → 4 → 3 | 평일 9~18시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 예금·적금 가입과 해지 | 전화로 됨 | 5 → 2 → 1 | 평일 9~17시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 지로·국세·지방세·등록금 납부 | 전화로 됨 | 5 → 3 | 항목마다 다름 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 주소·전화번호 변경 | 전화로 됨 | 5 → 4 → 1 | 평일 9~18시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 이체 한도 낮추기 | 전화로 됨 | 5 → 4 → 2 → 2 | – | – | [수수료·이체한도](https://www.kebhana.com/cont/info/info02/info0204/index.jsp) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 영업점이나 하나은행 앱(스마트폰뱅킹)에서 신청하시면 됩니다. 한도 안내에는 영업점, 자주 묻는 질문에는 스마트폰뱅킹도 나옴 | [자주 묻는 질문](https://www.kebhana.com/cont/customer/customer01/index,1,list,8.jsp) |
| 이체 한도 확인 | 전화로 됨 | – | – | 메뉴 번호는 공식 코드표에 없음 | 사용자 확인(2026-12-22) |
| 폰뱅킹 가입 | 영업점·앱 | – | – | 영업점이나 비대면 계좌개설로 신청하시면 됩니다. | [폰뱅킹 신청·해지](https://www.kebhana.com/cont/info/info02/info0202/index.jsp) |
| 폰뱅킹 해지 | 전화로 됨 | 5427 | – | 이용자 비밀번호와 보안매체가 필요함 | [폰뱅킹 신청·해지](https://www.kebhana.com/cont/info/info02/info0202/index.jsp) |
| 지정전화번호 새로 등록 | 영업점·앱 | – | – | 영업점에서만 새로 등록할 수 있습니다. | [지정전화번호 서비스](https://www.kebhana.com/cont/info/info02/info0207/index.jsp) |
| 지정전화번호 추가·변경·해지 | 전화로 됨 | 5426 | – | 이미 지정한 전화번호에서만 됨 | [지정전화번호 서비스](https://www.kebhana.com/cont/info/info02/info0207/index.jsp) |
| 오래 쓰지 않아 멈춘 폰뱅킹 이체 풀기 | 영업점·앱 | – | – | 영업점에서만 해제할 수 있습니다. 12개월 넘게 이체가 없을 때 | [폰뱅킹서비스](https://www.kebhana.com/cont/info/info02/info0201/index.jsp) |
| 통장·인감 분실신고 | 전화로 됨 | # → 5 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 보안카드·OTP 분실신고 | 전화로 됨 | # → 6 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | 계좌 비밀번호를 모르거나 3회 틀리셨으면 하나원큐 앱에서 신분증 촬영과 추가 인증으로 다시 등록하시면 됩니다. | [자주 묻는 질문(계좌 비밀번호)](https://www.kebhana.com/cont/customer/customer01/index,1,list,24.jsp) |
| 예금담보대출 | 전화로 됨 | 5 → 2 → 1 | 평일 9~17시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 상담원을 통한 사고신고 | 전화로 됨 | # → 0 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |

### 하나은행 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 신용·체크카드 분실신고 | 전화로 됨 | # → 3 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 현금카드·직불카드 분실신고 | 전화로 됨 | # → 2 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 신용·체크카드 상담 | 전화로 됨 | 0 → 8 | 24시간 | 하나카드 고객센터는 1800-1111 | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 카드 이용한도 확인 | 전화로 됨 | 하나카드 1800-1111 → 1 → 1 → 1 | 24시간 | – | [하나카드 고객센터 전화번호](https://m.hanacard.co.kr/MKCNSL6010M.web) |
| 카드 결제금액 확인 | 전화로 됨 | 하나카드 1800-1111 → 1 → 2 → 1 | 24시간 | – | [하나카드 고객센터 전화번호](https://m.hanacard.co.kr/MKCNSL6010M.web) |

### 하나은행 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 대출 조회 | 전화로 됨 | 5 → 1 → 3 | 24시간 | 거래내역서는 1599-1111 → 77번. 코드표에는 '대출 관련 조회'라고만 있고, 증명서 안내에서 확인한 항목은 거래내역서와 대출계산서 | [증명서 발급 안내(대출거래내역서)](https://biz.kebhana.com/cont/customer/customer07/customer071/1524825_159359.jsp) |
| 대출이자 납부와 상환 | 전화로 됨 | 5 → 2 → 2 | 평일 8시 30분~24시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 예금담보대출 | 전화로 됨 | 5 → 2 → 1 | 평일 9~17시 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 대출이자·상품 상담 | 전화로 됨 | 0 → 2 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 대출 만기 연장 | 전화로 됨 | – | – | 신용대출 안내 기준. 상품과 신용도에 따라 영업점이나 앱에서만 될 수 있음 | [신용대출 상품 안내](https://www.kebhana.com/cont/mall/mall08/mall0802/mall080204/1462446_115200.jsp) |

### 하나은행 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 4 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 이체 한도 낮추기 | 전화로 됨 | 5 → 4 → 2 → 2 | – | – | [수수료·이체한도](https://www.kebhana.com/cont/info/info02/info0204/index.jsp) |
| 지정전화번호 새로 등록 | 영업점·앱 | – | – | 영업점에서만 새로 등록할 수 있습니다. | [지정전화번호 서비스](https://www.kebhana.com/cont/info/info02/info0207/index.jsp) |
| 지정전화번호 추가·변경·해지 | 전화로 됨 | 5426 | – | 이미 지정한 전화번호에서만 됨 | [지정전화번호 서비스](https://www.kebhana.com/cont/info/info02/info0207/index.jsp) |
| 통장·인감 분실신고 | 전화로 됨 | # → 5 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 보안카드·OTP 분실신고 | 전화로 됨 | # → 6 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 신용·체크카드 분실신고 | 전화로 됨 | # → 3 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 현금카드·직불카드 분실신고 | 전화로 됨 | # → 2 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 금융사기 피해신고 | 전화로 됨 | # → 1 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |
| 상담원을 통한 사고신고 | 전화로 됨 | # → 0 | 24시간 | – | [폰뱅킹 서비스코드](https://www.kebhana.com/cont/info/info02/info0205/index.jsp) |

## 국민은행

대표번호 1588-9999, 1599-9999, 1644-9999 · 상담원 영업일 9~18시(예금·대출·인터넷뱅킹 상담과 사고신고는 24시간)

### 국민은행 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | 3 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입금 411, 출금 421, 입출금 431 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 송금 | 전화로 됨 | 국민은행 1, 다른 은행 2 | 국민은행 24시간, 다른 은행 0시 5분~23시 50분 | 발신번호가 표시되지 않는 전화에서는 제한됨 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 예약이체 등록·취소 | 전화로 됨 | 등록 5551, 취소 5552 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 지연이체 취소 | 전화로 됨 | 5561 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 자동이체 신청·변경·해지 | 전화로 됨 | 551 | 영업일 9~18시 | 보이스 OTP·점자형 보안카드 보유 또는 보안매체 예외등록 고객만 됨 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 정기예금·적금 가입 | 전화로 됨 | – | – | 입출금 통장이 있으면 폰뱅킹 가입과 상관없이 됨. 일부 상품 제외, 입출금 통장과 펀드는 안 됨. 해지는 안내에 없음 | [자주 묻는 질문(예금 가입)](https://obank.kbstar.com/quics?page=C019785&boardId=692&articleId=1047&bbsMode=view) |
| 이체 한도 확인 | 전화로 됨 | 5611 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 이체 한도 낮추기 | 전화로 됨 | 5621 | 24시간 | 자주 묻는 질문에는 962로 나옴. ARS 코드표를 따름 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 신분증을 가지고 영업점에 방문해 신청하시면 됩니다. 폰뱅킹 한도 기준 | [자주 묻는 질문(폰뱅킹 한도)](https://obank.kbstar.com/quics?page=C019785&boardId=692&articleId=1051&bbsMode=view) |
| 입출금 통지 신청·번호 변경 | 전화로 됨 | 522 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 휴대폰번호 등록·변경 | 전화로 됨 | 0 → 1 | – | 주소 변경은 안내에 없음 | [휴대폰번호 등록·변경 안내](https://obank.kbstar.com/quics?articleId=127142&bbsMode=view&boardId=669&cc=b032269%3Ab032269&page=C019391) |
| 폰뱅킹 가입 | 영업점·앱 | – | – | 신분증, 출금계좌 통장, 도장을 가지고 영업점에서 본인이 신청하시면 됩니다. | [자주 묻는 질문(폰뱅킹 신청)](https://obank.kbstar.com/quics?page=C019785&boardId=692&articleId=1052&bbsMode=view) |
| 폰뱅킹 비밀번호 변경 | 전화로 됨 | 592 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 계좌 비밀번호 등록·변경 | 전화로 됨 | 등록 5951, 변경 5952 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | KB스타뱅킹 앱의 '계좌비밀번호 관리'에서 하시거나 신분증을 가지고 영업점에 방문하시면 됩니다. 계좌 비밀번호를 연속 4회 틀렸을 때 | [계좌 비밀번호 오류 도움말](https://obank.kbstar.com/quics?page=C019698&helppage=C018928) |
| 통장·인감 분실신고 | 전화로 됨 | *4 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 보안카드 분실신고 | 전화로 됨 | *6 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 자기앞수표 분실신고 | 전화로 됨 | *5 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |

### 국민은행 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 국민카드 상담 | 전화로 됨 | 국민카드 1588-1688 | 평일 9~18시 | – | [국민카드 ARS 안내](https://card.kbcard.com/CMN/DVIEW/HSGMCXCRSCSC0028) |
| 신용·체크카드 분실신고 | 전화로 됨 | *1 또는 국민카드 1588-1688 → 8 | 24시간 | 국민카드 분실신고 전용 번호는 1588-1788 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 현금카드·직불카드 분실신고 | 전화로 됨 | *3 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 카드 이용한도 확인 | 전화로 됨 | 국민카드 1588-1688 → 1 → 2 → 1 | 24시간 | – | [국민카드 ARS 안내](https://card.kbcard.com/CMN/DVIEW/HSGMCXCRSCSC0028) |
| 카드 결제금액 확인 | 전화로 됨 | 국민카드 1588-1688 → 1 → 1 → 1 | 24시간 | – | [국민카드 ARS 안내](https://card.kbcard.com/CMN/DVIEW/HSGMCXCRSCSC0028) |

### 국민은행 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 대출 연체·만기 안내 | 전화로 됨 | 1588-9008, 1566-9008 | – | – | [자주 묻는 질문(대표번호 목록)](https://obank.kbstar.com/quics?page=C019785&boardId=692&articleId=1417&bbsMode=view) |
| 대출 잔액·거래내역 조회 | 전화로 됨 | 잔액 3, 거래내역 4 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 대출 원리금 납부와 상환 | 전화로 됨 | 원리금 131, 일부 상환 132, 전액 상환 133 | 24시간 | 상담직원은 영업일 9~18시 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 대출 상담 | 전화로 됨 | 0 → 2 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 대출 만기 연장 | 전화로 됨 | 1588-9008 | – | 자동기한연장 대상 신용대출만 전화로 됨. 심사기한연장 대상은 앱(상품에 따라)이나 영업점 | [신용대출 만기연장 안내](https://kbthink.com/loan-guide/loan-extension-guide.html) |

### 국민은행 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입금 411, 출금 421, 입출금 431 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 지연이체 취소 | 전화로 됨 | 5561 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 이체 한도 낮추기 | 전화로 됨 | 5621 | 24시간 | 자주 묻는 질문에는 962로 나옴. ARS 코드표를 따름 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 입출금 통지 신청·번호 변경 | 전화로 됨 | 522 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 통장·인감 분실신고 | 전화로 됨 | *4 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 보안카드 분실신고 | 전화로 됨 | *6 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 자기앞수표 분실신고 | 전화로 됨 | *5 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 신용·체크카드 분실신고 | 전화로 됨 | *1 또는 국민카드 1588-1688 → 8 | 24시간 | 국민카드 분실신고 전용 번호는 1588-1788 | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 현금카드·직불카드 분실신고 | 전화로 됨 | *3 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 보이스피싱 피해신고 | 전화로 됨 | *7 | 24시간 | – | [고객상담센터 ARS 이용안내](https://obank.kbstar.com/quics?page=C021693) |
| 피해신고와 계좌 지급정지 신청 | 전화로 됨 | 1588-9999 | – | 금융회사 콜센터에 바로 전화해 신청하라고 안내함 | [국민카드 금융사기 대처방법](https://m.kbcard.com/SVC/DVIEW/MSFM0002) |

## 우리은행

대표번호 1588-5000, 1599-5000, 1533-5000 · 상담원 평일 9~18시(사고신고는 24시간)

### 우리은행 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | 111 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 113, 무통장 입금 112 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 이체 한도 확인 | 전화로 됨 | 118 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 이체 한도 낮추기 | 영업점·앱 | – | – | 우리은행은 텔레뱅킹 한도를 낮추실 때도 영업점에 방문해 신청하셔야 합니다. | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 영업점에 방문해 신청하시면 됩니다. | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 송금 | 전화로 됨 | 우리은행 211, 다른 은행 212 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 예약이체 | 전화로 됨 | 213, 214 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 예약이체 조회·취소 | 전화로 됨 | 217 | 8~22시 | 지연이체는 처리 예정 시간 30분 전까지 취소 | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 해외송금 | 전화로 됨 | 218 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 국세 납부 | 전화로 됨 | 235 | 평일 9~18시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 자동이체 신청·변경·해지 | 전화로 됨 | 신청 533, 해지 534, 변경 535 | 평일 9~18시, 토요일 9~14시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 펀드 매수·환매·해지 | 전화로 됨 | 매수 362, 환매 361, 해지 363 | 평일 9~17시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 예금 해지 예상 금액 조회 | 전화로 됨 | 115 | 평일 9~18시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 예금·적금 가입 | 전화로 됨 | – | 영업일 9시~17시 30분 | 전화 가입 상품만. 우리은행 입출금 통장이 있는 개인. 미성년자·외국인 등은 제한. 신규 상담 1599-8100 | [전화로 가입하는 상품](https://spib.wooribank.com/pib/Dream?withyou=PSDEP0147) |
| 예금·적금 해지 | 영업점·앱 | – | – | 영업점이나 인터넷·스마트뱅킹에서 해지하시면 됩니다. 일부 상품은 인터넷·스마트뱅킹에서 안 될 수 있음 | [예금·적금 해지 안내](https://spot.wooribank.com/pot/Dream?__STEP=1&withyou=CQCCS0095) |
| 텔레뱅킹 비밀번호 변경 | 전화로 됨 | 991 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 주소·전화번호 변경 | 영업점·앱 | – | – | 영업점이나 우리은행 홈페이지의 '고객정보변경'에서 바꾸시면 됩니다. | [개인정보 처리방침](https://spot.wooribank.com/pot/Dream?withyou=CQSCT0051) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | 계좌 비밀번호를 알고 계시면 비대면 실명확인으로 해제하실 수 있고, 모르시면 신분증을 가지고 영업점에 방문하셔야 합니다. 계좌 비밀번호를 5회 틀렸을 때 | [자주 묻는 질문(비밀번호 오류)](https://spot.wooribank.com/pot/Dream?withyou=CQCCS0002&cc=c006332%3Ac009215&questionid=KNOW0000000351&DetailCategoryid=NODE0000000690) |
| 통장·인감 분실신고 | 전화로 됨 | 612 또는 # → 2 → 3 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 614 또는 # → 2 → 5 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 자기앞수표 분실신고 | 전화로 됨 | 613 또는 # → 2 → 4 | 24시간 | 다음 영업일에 영업점에서 서면 신고도 해야 함 | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |

### 우리은행 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 신용·체크카드 분실신고 | 전화로 됨 | 우리카드 1588-9955 → 1 → 8 | 24시간 | 은행 코드는 611 | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 현금카드 분실신고 | 전화로 됨 | # → 2 → 2 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 카드 이용한도 확인 | 전화로 됨 | 우리카드 1588-9955 → 3 → 1 → 2 → 1 | – | 맞춤 메뉴라 순서가 바뀔 수 있음 | [우리카드 ARS 안내](https://pc.wooricard.com/dcpc/yh1/cct/cct04/H1CCT204S00.do) |
| 카드 결제금액 확인 | 전화로 됨 | 우리카드 1588-9955 → 3 → 1 → 1 → 1 | – | 맞춤 메뉴라 순서가 바뀔 수 있음 | [우리카드 ARS 안내](https://pc.wooricard.com/dcpc/yh1/cct/cct04/H1CCT204S00.do) |

### 우리은행 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 대출 잔액·이자 조회 | 전화로 됨 | 잔액 311, 이자 312 | 잔액 24시간, 이자 평일 9~18시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 대출이자 납부와 상환 | 전화로 됨 | 이자 321, 상환 331 | 평일 9~17시 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 대출 신규 상담 | 전화로 됨 | 1599-8300 | – | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 대출 만기 연장 | 전화로 됨 | – | – | 자동연장 대상만 전화(녹취)로 됨. 만기 1개월 전부터. 기업·외화·전세자금대출 등은 영업점 | [자주 묻는 질문(대출 연장)](https://spot.wooribank.com/pot/Dream?withyou=CQCCS0002&cc=c006332%3Ac009215&questionid=KNOW0000000621&DetailCategoryid=NODE0000000694) |

### 우리은행 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 113, 무통장 입금 112 | 24시간 | – | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 이체 한도 낮추기 | 영업점·앱 | – | – | 우리은행은 텔레뱅킹 한도를 낮추실 때도 영업점에 방문해 신청하셔야 합니다. | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 예약이체 조회·취소 | 전화로 됨 | 217 | 8~22시 | 지연이체는 처리 예정 시간 30분 전까지 취소 | [텔레뱅킹 서비스코드](https://spot.wooribank.com/pot/Dream?withyou=CQFNS0009) |
| 통장·인감 분실신고 | 전화로 됨 | 612 또는 # → 2 → 3 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 614 또는 # → 2 → 5 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 자기앞수표 분실신고 | 전화로 됨 | 613 또는 # → 2 → 4 | 24시간 | 다음 영업일에 영업점에서 서면 신고도 해야 함 | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 신용·체크카드 분실신고 | 전화로 됨 | 우리카드 1588-9955 → 1 → 8 | 24시간 | 은행 코드는 611 | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 현금카드 분실신고 | 전화로 됨 | # → 2 → 2 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |
| 보이스피싱 신고 | 전화로 됨 | # → 1 | 24시간 | – | [사고신고 안내](https://spot.wooribank.com/pot/Dream?withyou=CQACR0001) |

## 신한은행

대표번호 1577-8000, 1599-8000, 1544-8000 · 상담원 평일 9~18시(사고신고·금융사기는 24시간)

> 이체 한도 올리기, 비밀번호 오류 해제, 연락처 등록, 보안카드 분실신고는 2017년 약관에서만 확인했다. 나머지 은행 업무는 지금 홈페이지의 코드 안내에서 확인했다.

### 신한은행 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | 4 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입금 31, 출금 32, 입출금 33 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 송금 | 전화로 됨 | 신한은행 1, 다른 은행 2 | 신한은행 24시간, 다른 은행 0시 30분~23시 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 예약이체 등록·조회·취소 | 전화로 됨 | 등록 62611·62612, 조회·취소 62621·62622 | – | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 자동이체 등록·해지 | 전화로 됨 | 신한은행 등록 62511·해지 62512, 다른 은행 등록 62521·해지 62522 | 평일 8~22시 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 예금 가입 | 전화로 됨 | 6270 | 평일 9~18시 | 해지는 코드표에 없음. 2017년 약관에는 통장을 만든 경우 전화로 중도해지가 안 된다고 나옴 | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 연락처 등록 | 전화로 됨 | – | – | – | [온라인서비스 이용약관(2017)](http://img.shinhan.com/nexhpe/ko/news/170209_online_yak.pdf) |
| 이체 한도 낮추기 | 전화로 됨 | 6631 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 송금 일시중지 | 전화로 됨 | 6632 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 영업점에 방문해 신청하시면 됩니다. 지금 코드표에는 '이체한도 감액변경'만 있음. 앱에서 되는지는 확인 못 함 | [온라인서비스 이용약관(2017)](http://img.shinhan.com/nexhpe/ko/news/170209_online_yak.pdf) |
| 이체 한도 확인 | 전화로 됨 | – | – | 메뉴 번호는 공식 코드표에 없음 | 사용자 확인(2026-12-22) |
| 이체·계좌 비밀번호 등록·변경 | 전화로 됨 | 이체비밀번호 6611, 계좌비밀번호 6612 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | 영업점에 방문해 본인 확인을 하신 뒤 신청하시면 됩니다. 이용자 비밀번호와 계좌 비밀번호는 인터넷뱅킹에서도 풀 수 있습니다. 5회 이상 연속으로 틀렸을 때 | [온라인서비스 이용약관(2017)](http://img.shinhan.com/nexhpe/ko/news/170209_online_yak.pdf) |
| 폰뱅킹 해지 | 전화로 됨 | 6622 | – | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 통장·인감·현금카드 분실신고 | 전화로 됨 | *1 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 자기앞수표 분실신고 | 전화로 됨 | *2 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 보안카드·OTP 분실신고 | 전화로 됨 | – | – | 다음 영업일에 서면 신고도 해야 함 | [온라인서비스 이용약관(2017)](http://img.shinhan.com/nexhpe/ko/news/170209_online_yak.pdf) |
| 예금담보대출 | 전화로 됨 | 6270 | 평일 9~18시 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 상담원을 통한 사고신고 | 전화로 됨 | *0 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |

### 신한은행 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 신용·체크카드 분실신고 | 전화로 됨 | *5 또는 신한카드 1544-7200 → 1 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 카드 이용한도 확인 | 전화로 됨 | 신한카드 1544-7200 → 3 | – | – | [신한카드 승인·분실신고 ARS](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55200.html) |
| 카드 결제금액 확인 | 전화로 됨 | 신한카드 1544-7000 → 2 → 1 → '결제대금 및 입금관련 문의' | – | 맞춤 메뉴라 순서가 다를 수 있음 | [신한카드 개인회원 ARS](https://www.shinhancard.com/mob/MOBFM154N/MOBFM154R01.shc) |
| 카드 사용등록 | 전화로 됨 | 신한카드 1544-7000 → 6 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |
| 해외거래 정지·해제 | 전화로 됨 | 신한카드 1544-7000 → 5 → 1 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |
| 단기·장기카드대출 | 전화로 됨 | 신한카드 1588-0303 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |
| 카드 금융사고 신고 | 전화로 됨 | 신한카드 1544-7000 → 8 → 4 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |

### 신한은행 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 단기·장기카드대출 | 전화로 됨 | 신한카드 1588-0303 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |
| 대출 조회 | 전화로 됨 | 잔액 6141, 이자 납입 6142, 원금 상환 6143, 거래내역 6144 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 대출이자 납부와 상환 | 전화로 됨 | 원금 상환 6231, 이자 납입 6232 | 평일 9~22시 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 예금담보대출 | 전화로 됨 | 6270 | 평일 9~18시 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 대출 상담 | 전화로 됨 | 신용대출 6421, 담보·전세 6422 | – | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 대출 만기 연장 | 전화로 됨 | 1577-5366, 1577-5766 | – | 대출 종류와 조건에 따라 다름. 번호는 고객센터 안내의 가계대출 연기상담(디지털여신센터) | 사용자 확인(2026-12-22) |

### 신한은행 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입금 31, 출금 32, 입출금 33 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 이체 한도 낮추기 | 전화로 됨 | 6631 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 송금 일시중지 | 전화로 됨 | 6632 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 통장·인감·현금카드 분실신고 | 전화로 됨 | *1 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 자기앞수표 분실신고 | 전화로 됨 | *2 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 보안카드·OTP 분실신고 | 전화로 됨 | – | – | 다음 영업일에 서면 신고도 해야 함 | [온라인서비스 이용약관(2017)](http://img.shinhan.com/nexhpe/ko/news/170209_online_yak.pdf) |
| 신용·체크카드 분실신고 | 전화로 됨 | *5 또는 신한카드 1544-7200 → 1 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 카드 금융사고 신고 | 전화로 됨 | 신한카드 1544-7000 → 8 → 4 | – | – | [신한카드 ARS 안내](https://www.shinhancard.com/cconts/html/customer/CRP55000/CRP55100.html) |
| 보이스피싱 신고 | 전화로 됨 | *4 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |
| 상담원을 통한 사고신고 | 전화로 됨 | *0 | 24시간 | – | [폰뱅킹 서비스 코드안내](https://www.shinhan.com/hpe/index.jsp#040201060200) |

## 농협은행

대표번호 1661-3000, 1522-3000 · 상담원 평일 9~18시(금융사기 신고는 24시간)

### 농협은행 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | #3 또는 211 | 24시간 | – | [조회 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7005c.html) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 #4 또는 218, 무통장 입금 213 | 24시간 | – | [조회 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7005c.html) |
| 이체 한도 확인 | 전화로 됨 | 924 | 0시 30분~24시 | – | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |
| 이체 한도 낮추기 | 전화로 됨 | 1일 913, 1회 914 | 0시 30분~24시 | 안내에는 '한도 변경'이라고만 나옴 | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 신분증을 가지고 영업점에 방문해 신청하시면 됩니다. | [사고·분실과 변경 안내](https://banking.nonghyup.com/content/html/ip/ec/IPEC0002C.html) |
| 송금 | 전화로 됨 | 농협 #1, 다른 은행 #2 | 0시 30분부터(농협 24시, 다른 은행 23시 55분까지) | 상담원을 통하면 농협 500원, 다른 은행 1,000원 | [텔레뱅킹 안내](https://branch.nonghyup.com/content/html/ip/ne/ipne1251c.html) |
| 예약이체 등록·취소 | 전화로 됨 | 등록 191, 취소 192 | 0시 30분~24시 | – | [이체 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7004c.html) |
| 지연이체 등록·취소 | 전화로 됨 | 등록 194, 취소 195 | 등록 4~19시, 취소 0시 30분~24시 | – | [이체 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7004c.html) |
| 자동이체 등록·변경·해지 | 전화로 됨 | 등록 251·254, 변경·해지 257 | 등록 0시 30분~24시(토요일 제외), 변경·해지 평일 8~18시 | – | [조회 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7005c.html) |
| 적금·청약 납입 | 전화로 됨 | 132 | 평일 0시 30분~24시 | – | [이체 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7004c.html) |
| 예금·적금 가입과 해지 | 영업점·앱 | – | – | 상품 안내와 상담은 전화로 받으실 수 있지만, 가입과 해지는 영업점이나 앱에서 하셔야 합니다. 상품마다 되는 방법이 다를 수 있습니다. 영업점·앱은 상품설명서 두 개(NH올원e예금, NH장병내일준비적금)에서 확인 | 사용자 확인(2026-12-22) |
| 주소·연락처 변경 | 전화로 됨 | 915 | 0시 30분~24시 | – | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |
| 통장 비밀번호 변경 | 전화로 됨 | 917 | 0시 30분~24시(토요일 제외) | – | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | 신분증을 가지고 영업점에 방문해 신청하시면 됩니다. | [사고·분실과 변경 안내](https://banking.nonghyup.com/content/html/ip/ec/IPEC0002C.html) |
| 거래중지계좌 해지 | 전화로 됨 | 332 | 평일 9~18시 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 텔레뱅킹 가입 | 영업점·앱 | – | – | 영업점에 방문해 가입하시면 됩니다. 조회와 안내는 가입하지 않아도 이용하실 수 있습니다. | [텔레뱅킹 안내](https://branch.nonghyup.com/content/html/ip/ne/ipne1251c.html) |
| 통장·인감 분실신고 | 전화로 됨 | 통장 314, 인감 315 | 1~24시 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 317 | 1~24시 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |

### 농협은행 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 신용·체크카드 분실신고 | 전화로 됨 | 농협카드 1644-4000 | 24시간 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 현금카드 분실신고 | 전화로 됨 | 313 | 24시간 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 카드 이용한도 확인 | 전화로 됨 | 농협카드 1644-4000 → 2 → 1 → 1 | 24시간 | – | [농협카드 ARS 이용안내](https://card.nonghyup.com/content/html/ip/ci/ipci1097c.html) |
| 카드 결제금액 확인 | 전화로 됨 | 농협카드 1644-4000 → 2 → 2 → 1 | 24시간 | – | [농협카드 ARS 이용안내](https://card.nonghyup.com/content/html/ip/ci/ipci1097c.html) |

### 농협은행 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 대출 조회와 상환 예상 금액 | 전화로 됨 | 기본정보 241, 거래내역 242, 상환 예상 243 | 24시간 | – | [조회 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7005c.html) |
| 대출 원금·이자 납부 | 전화로 됨 | 131 | 4~24시(휴일 제외) | – | [이체 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7004c.html) |
| 대출 만기 연장 | 전화로 됨 | – | – | 상품과 조건에 따라 다름 | 사용자 확인(2026-12-22) |

### 농협은행 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 #4 또는 218, 무통장 입금 213 | 24시간 | – | [조회 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7005c.html) |
| 이체 한도 낮추기 | 전화로 됨 | 1일 913, 1회 914 | 0시 30분~24시 | 안내에는 '한도 변경'이라고만 나옴 | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |
| 지연이체 등록·취소 | 전화로 됨 | 등록 194, 취소 195 | 등록 4~19시, 취소 0시 30분~24시 | – | [이체 서비스](https://banking.nonghyup.com/content/html/ip/ne/ipne7004c.html) |
| 통장·인감 분실신고 | 전화로 됨 | 통장 314, 인감 315 | 1~24시 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 317 | 1~24시 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 신용·체크카드 분실신고 | 전화로 됨 | 농협카드 1644-4000 | 24시간 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 현금카드 분실신고 | 전화로 됨 | 313 | 24시간 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 금융사기 신고(상담원) | 전화로 됨 | 331 | 24시간 | – | [사고신고](https://banking.nonghyup.com/content/html/ip/ne/ipne7006c.html) |
| 전자금융 사기예방 서비스 상담 | 전화로 됨 | 929 → 4 | 24시간 | – | [이용자 정보변경](https://banking.nonghyup.com/content/html/ip/ne/ipne7012c.html) |

## 아이엠뱅크

대표번호 1588-5050, 1566-5050 · 상담원 평일 9~18시(사고신고는 24시간)

> 이체 한도 올리기와 주소·전화번호 변경은 2018년 약관에서만 확인했다.

### 아이엠뱅크 · 일반

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 잔액 조회 | 전화로 됨 | 3 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 41, 입금 42, 출금 43 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 이체 한도 확인 | 전화로 됨 | 6472 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 이체 한도 낮추기 | 전화로 됨 | 6473 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 이체 한도 올리기 | 영업점·앱 | – | – | 은행에 서면으로 신청하셔야 합니다. 코드표에는 낮추기만 있음 | [전자금융서비스 이용약관(2018)](https://www.imbank.co.kr/hmp/bbs/bbs_ebz_file_down_view.jsp?filePath=%2Fupload%2Fnewbbs%2FFNM001%2F&fileName=%EC%A0%84%EC%9E%90%EA%B8%88%EC%9C%B5%EC%84%9C%EB%B9%84%EC%8A%A4+%EC%9D%B4%EC%9A%A9%EC%95%BD%EA%B4%80+%EC%A0%84%EB%AC%B8.pdf&realName=201809041529199891012027.pdf) |
| 송금 | 전화로 됨 | 아이엠뱅크 1, 다른 은행 2 | 아이엠뱅크 24시간, 다른 은행 0시 5분~23시 50분 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 예약송금 등록·조회·취소 | 전화로 됨 | 633, 634, 635 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 지연이체 취소 | 전화로 됨 | #7 또는 6244 | 1시~21시 30분 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 자동이체 등록·해지 | 전화로 됨 | 622 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 예금 가입·해지 상담 | 전화로 됨 | 09 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 공과금·세금 납부 | 전화로 됨 | 621 | 항목마다 다름 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 거래중지계좌 해지 | 전화로 됨 | 644 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 폰뱅킹 비밀번호 변경 | 전화로 됨 | 6471 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 비밀번호 오류 해제 | 영업점·앱 | – | – | 방법 안내와 상담은 전화로 받으실 수 있지만, 해제는 모바일 앱이나 영업점에서 하셔야 합니다. | 사용자 확인(2026-12-22) |
| 주소·전화번호 변경 | 영업점·앱 | – | – | 영업점 창구에서 서면으로 신청하셔야 합니다. 은행이 따로 정한 사항은 전자적 장치로도 된다고 나옴 | [전자금융서비스 이용약관(2018)](https://www.imbank.co.kr/hmp/bbs/bbs_ebz_file_down_view.jsp?filePath=%2Fupload%2Fnewbbs%2FFNM001%2F&fileName=%EC%A0%84%EC%9E%90%EA%B8%88%EC%9C%B5%EC%84%9C%EB%B9%84%EC%8A%A4+%EC%9D%B4%EC%9A%A9%EC%95%BD%EA%B4%80+%EC%A0%84%EB%AC%B8.pdf&realName=201809041529199891012027.pdf) |
| 통장·인감 분실신고 | 전화로 됨 | 통장 #41, 인감 #42 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 보안카드 #31, OTP #32 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |

### 아이엠뱅크 · 카드

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 신용·체크카드 분실신고 | 전화로 됨 | #1 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 현금카드 분실신고 | 전화로 됨 | #2 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 카드 이용한도 확인 | 전화로 됨 | 51 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 카드 결제금액·승인내역 확인 | 전화로 됨 | 결제금액 541, 승인내역 542 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 카드 대금 선결제 | 전화로 됨 | 53 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 카드 사용등록 | 전화로 됨 | 561 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 신용카드 해지 | 전화로 됨 | 563 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 단기카드대출 신청 | 전화로 됨 | 521 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 장기카드대출 신청 | 전화로 됨 | 581 | 평일 9~17시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |

### 아이엠뱅크 · 대출

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 단기카드대출 신청 | 전화로 됨 | 521 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 장기카드대출 신청 | 전화로 됨 | 581 | 평일 9~17시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 대출 이자·잔액·거래내역 조회 | 전화로 됨 | 이자 611, 잔액 613, 거래내역 614 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 대출이자 납부 | 전화로 됨 | 612 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 대출 상담 | 전화로 됨 | 012 | 평일 9~18시 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 대출 만기 연장 | 전화로 됨 | – | – | 경우에 따라 다름. 대출 상담 012 | 사용자 확인(2026-12-22) |

### 아이엠뱅크 · 사기

| 케이스 | 전화로 되나 | ARS 메뉴·번호 | 이용 시간 | 방법·참고 | 출처 |
| --- | --- | --- | --- | --- | --- |
| 거래내역 조회(입금 확인) | 전화로 됨 | 입출금 41, 입금 42, 출금 43 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 이체 한도 낮추기 | 전화로 됨 | 6473 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 지연이체 취소 | 전화로 됨 | #7 또는 6244 | 1시~21시 30분 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 통장·인감 분실신고 | 전화로 됨 | 통장 #41, 인감 #42 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 보안카드·OTP 분실신고 | 전화로 됨 | 보안카드 #31, OTP #32 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 신용·체크카드 분실신고 | 전화로 됨 | #1 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 현금카드 분실신고 | 전화로 됨 | #2 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |
| 보이스피싱 피해신고 | 전화로 됨 | #6 | 24시간 | – | [폰뱅킹 코드표](https://www.imbank.co.kr/cms/fsv/sdb_2/sdb_22/sdb_222/1187032_1468.html) |

## 모든 은행에 공통

- 사기 피해를 입었으면 입금한 은행이나 송금한 은행 고객센터에 바로 전화해 피해신고와 지급정지를 신청한다. 경찰 112, 금융감독원 1332로도 신고·상담할 수 있다([국민카드 안내](https://m.kbcard.com/SVC/DVIEW/MSFM0002)).
- 신한은행과 농협은행 대표번호는 [은행연합회 콜센터 목록](https://portal.kfb.or.kr/consumer/callcenter.php)에서 확인했다.

## 직접 확인할 곳

### 답은 찾았지만 한 번 더 확인할 업무

| 은행·전화번호 | 업무 | 찾아본 결과 | 이렇게 물어보기 |
| --- | --- | --- | --- |
| 하나은행 1588-1111, 1599-1111 | 대출 조회 | 잔액이나 이자도 음성으로 알려 주는지는 공식 안내에 나오지 않는다 | 전화 자동 조회(5 → 1 → 3)에서 대출 잔액과 다음 이자도 들을 수 있나요? |
| 국민은행 1588-9999, 1599-9999, 1644-9999 | 정기예금·적금 가입 | 가입은 자주 묻는 질문에 있고, ARS 코드표에는 예금 해지 메뉴가 없다 | 정기예금·적금 해지도 상담원 전화로 할 수 있나요? |
| 국민은행 1588-9999, 1599-9999, 1644-9999 | 휴대폰번호 등록·변경 | 안내에는 휴대폰번호만 나온다 | 집 주소 변경도 상담원 전화로 할 수 있나요? |
| 신한은행 1577-8000, 1599-8000, 1544-8000 | 예금 가입 | 코드표에는 '전화로 신규 및 예금담보대출'만 있다 | 예금·적금 해지도 상담원 전화로 할 수 있나요? 통장을 만든 경우에도 되나요? |
| 신한은행 1577-8000, 1599-8000, 1544-8000 | 연락처 등록 | 2017년 약관에만 있고 지금 코드표에는 없다 | 주소와 전화번호를 상담원 전화로 바꿀 수 있나요? |
| 신한은행 1577-8000, 1599-8000, 1544-8000 | 이체 한도 올리기 | 영업점에서 해야 한다는 근거가 2017년 약관이다 | 이체 한도 올리기는 영업점에서만 되나요, 신한 SOL뱅크 앱에서도 되나요? |
| 신한은행 1577-8000, 1599-8000, 1544-8000 | 비밀번호 오류 해제 | 근거가 2017년 약관이다 | 계좌 비밀번호를 5회 틀렸을 때 전화로 풀 수 있나요, 영업점이나 앱에서만 되나요? |
| 아이엠뱅크 1588-5050, 1566-5050 | 이체 한도 올리기 | 서면으로 신청해야 한다는 근거가 2018년 약관이다 | 이체 한도 올리기는 영업점에서만 되나요, 앱에서도 되나요? |
| 아이엠뱅크 1588-5050, 1566-5050 | 주소·전화번호 변경 | 근거가 2018년 약관이고 예외가 무엇인지 나오지 않는다 | 주소와 전화번호를 상담원 전화나 앱에서 바꿀 수 있나요? |
