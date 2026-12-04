# 08. Data Mart 설계서

| 항목 | 내용 |
| --- | --- |
| 버전 | v2.1 |
| 작성일 | 2026-12-03 (수정 2026-12-04) |
| 구현 | 테이블 `dashboard_inspectionmart` · 함수 `dashboard/services.py` 의 `build_daily_mart()` · `refresh_mart_for()` |

---

## 1. 운영 테이블과 마트의 차이

| 구분 | 운영 테이블 (요청 · 결과 · 검출 상세 …) | 검사 마트 |
| --- | --- | --- |
| 목적 | 서비스 운영 (저장 · 화면 표시) | 통계 · 분석 |
| 설계 방식 | 정규화 (중복 없이 나눠서 FK로 연결) | 집계 (날짜별로 미리 세어 둔 숫자) |
| 조회 | 여러 테이블 JOIN · COUNT | 마트 한 테이블에서 바로 읽음 |
| 주요 질문 | "이번 검사의 결과는?" | "오늘 몇 건 검사했고 불량은 몇 건?" |

---

## 2. 마트 정의 — `inspection_mart`

| 항목 | 정의 |
| --- | --- |
| 목적 | 관리자 통계의 기본: 일별 검사 수 · 판정별 건수 · 불량률 |
| 원본 데이터 | InferenceEvent (`recorded_at`, `decision`) |
| 저장 단위 (Grain) | **날짜 1일당 1줄** (한국시간 기준) |
| 분석 기준 (Dimension) | 날짜(`date`) |
| 측정값 (Measure) | `ok_count`, `ng_count`, `unknown_count`, `total_count` |
| 생성 방식 | 검사 결과를 저장할 때마다 그날 줄을 다시 계산 (`refresh_mart_for(recorded_at)`, 실시간). 지난 날짜는 `build_daily_mart(날짜)` 로 직접 |
| 재생성 | 같은 날짜로 다시 부르면 덮어씀 (`update_or_create`) → 몇 번을 다시 돌려도 결과가 같음 |
| 저장 위치 | 운영 DB 안의 테이블 (SQLite → 나중 PostgreSQL) |
| 활용 | 관리자 통계 API → 화면 그래프 (나중) |
| 검증 기준 | 마트 `total_count` = 그날 InferenceEvent 행 수, `total = ok + ng + unknown` (DB CHECK 제약) |

교과와의 관계
- 교과의 기본 마트(`mart_daily`)와 같은 형태입니다: **날짜별 1줄, 판정별 건수**.
- 교과의 `task`(검사 종류) 컬럼은 두지 않았습니다. 이 서비스의 검사 종류가 김치 이물 검사 하나뿐이기 때문입니다. (06 ERD 5절 ②)
- 실패 건수는 마트에 넣지 않습니다. 실패한 요청에는 결과(InferenceEvent)가 없기 때문입니다. 실패율은 InspectionJob 에서 셉니다. (05 KPI정의서)

---

## 3. 컬럼 명세

| 컬럼명 | 역할 | 자료형 | 출처 · 계산 |
| --- | --- | --- | --- |
| id | PK (자동) | BIGINT | Django |
| date | Dimension: 날짜 (UK) | DATE | `inferenceevent.recorded_at` → 한국시간 날짜 |
| ok_count | Measure | INTEGER | 그날 `decision = OK` 건수 |
| ng_count | Measure | INTEGER | 그날 `decision = NG` 건수 |
| unknown_count | Measure | INTEGER | 그날 `decision = UNKNOWN` 건수 |
| total_count | Measure | INTEGER | 그날 결과 전체 건수 (= 세 값의 합) |

---

## 4. 집계 방법

```python
# dashboard/services.py — build_daily_mart(target_date)
start = datetime.combine(target_date, time.min, tzinfo=Asia/Seoul)   # 그날 00:00 (한국)
end = start + timedelta(days=1)                                     # 다음 날 00:00

InferenceEvent.objects.filter(recorded_at__gte=start, recorded_at__lt=end).aggregate(
    ok=Count("id", filter=Q(decision="OK")),
    ng=Count("id", filter=Q(decision="NG")),
    unknown=Count("id", filter=Q(decision="UNKNOWN")),
    total=Count("id"),
)
```

- DB 는 UTC 로 저장하므로, **한국 날짜의 시작 · 끝을 시각으로 만들어서** 범위로 자릅니다. 이렇게 해야 한국 오전 9시 이전 검사가 전날로 잡히지 않습니다. (테스트: `dashboard/tests.py`)

마트로 만드는 통계 예시

| 통계 | ORM |
| --- | --- |
| 최근 7일 일별 현황 | `InspectionMart.objects.order_by("-date")[:7]` |
| 기간 불량률 | `InspectionMart.objects.filter(date__range=(a, b)).aggregate(ok=Sum("ok_count"), ng=Sum("ng_count"))` → NG ÷ (OK + NG) |

마트에 없는 통계 (운영 테이블에서 바로)

| 통계 | ORM |
| --- | --- |
| 일별 실패 수 | `InspectionJob.objects.filter(status="FAILED").annotate(day=TruncDate("requested_at", tzinfo=KST)).values("day").annotate(n=Count("id"))` |
| 이물 종류별 검출 수 | `DetectionResult.objects.values("class_name").annotate(n=Count("id"))` |
| 장치 · 모델별 검사 수 | `InferenceEvent.objects.values("device__name", "ai_model__name", "ai_model__version").annotate(n=Count("id"))` |

`KST = zoneinfo.ZoneInfo("Asia/Seoul")` · 계산 규칙은 05 KPI정의서를 따릅니다. 이런 통계가 자주 필요해지면 장치별 · 이물 종류별 마트를 추가합니다. (11 설계변경이력)

---

## 5. 레이크하우스 원본과의 관계

| 층 | 우리 프로젝트 | 내용 |
| --- | --- | --- |
| 원본 (Bronze) | `dashboard_lakehouseraw` + `media/uploads/` 이미지 파일 | 들어온 그대로 (이미지 위치 · 해시 · AI 응답 JSON) |
| 정제 (Silver) | 운영 테이블 (요청 · 결과 · 검출 상세) | 컬럼 · 자료형을 정리해 나눠 저장 |
| 마트 (Gold) | `dashboard_inspectionmart` | 날짜별 판정 건수 |

- 교과 실습은 Bronze · Silver · Gold 를 **파일**(jsonl · parquet)로 만들지만, 우리는 원본 · 마트를 **DB 테이블**로 두었습니다. 웹 서비스에서 바로 조회하기 위해서입니다.
