# 7. Data Mart 테이블 명세

> 02 DB설계서 · 7 / 9 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 구현 | 테이블 `dashboard_inspectionmart` · 함수 `dashboard/services.py` 의 `mart_build_daily()` · `mart_build_for()` |

## 마트 정의 — `inspection_mart`

| 항목 | 정의 |
| --- | --- |
| 목적 | 관리자 통계의 기본: 일별 검사 수 · 판정별 건수 · 불량률 |
| 원본 데이터 | InferenceEvent (`recorded_at`, `decision`) |
| 저장 단위 (Grain) | **날짜 1일당 1줄** (한국시간 기준) |
| 분석 기준 (Dimension) | 날짜(`date`) |
| 측정값 (Measure) | `ok_count`, `ng_count`, `unknown_count`, `total_count` |
| 생성 방식 | 검사 결과를 저장할 때마다 그날 줄을 다시 계산 (`mart_build_for(recorded_at)`, 실시간). 지난 날짜는 `mart_build_daily(날짜)` 로 직접 |
| 재생성 | 같은 날짜로 다시 부르면 덮어씀 (`update_or_create`) → 몇 번을 다시 돌려도 결과가 같음 |
| 저장 위치 | 운영 DB(PostgreSQL) 안의 테이블 |
| 활용 | 관리자 통계 API → 화면 그래프 (나중) |
| 검증 기준 | 마트 `total_count` = 그날 InferenceEvent 행 수, `total = ok + ng + unknown` (DB CHECK 제약) |

교과와의 관계
- 교과의 기본 마트(`mart_daily`)와 같은 형태입니다: **날짜별 1줄, 판정별 건수**.
- 교과의 `task`(검사 종류) 컬럼은 두지 않았습니다. 이 서비스의 검사 종류가 김치 이물 검사 하나뿐이기 때문입니다. (02 DB설계서 1-2절 ②)
- 실패 건수는 마트에 넣지 않습니다. 실패한 요청에는 결과(InferenceEvent)가 없기 때문입니다. 실패율은 InspectionJob 에서 셉니다. (02 DB설계서 8장)

## 컬럼 명세

| 컬럼명 | 역할 | 자료형 | 출처 · 계산 |
| --- | --- | --- | --- |
| id | PK (자동) | BIGINT | Django |
| date | Dimension: 날짜 (UK) | DATE | `inferenceevent.recorded_at` → 한국시간 날짜 |
| ok_count | Measure | INTEGER | 그날 `decision = OK` 건수 |
| ng_count | Measure | INTEGER | 그날 `decision = NG` 건수 |
| unknown_count | Measure | INTEGER | 그날 `decision = UNKNOWN` 건수 |
| total_count | Measure | INTEGER | 그날 결과 전체 건수 (= 세 값의 합) |

## 집계 방법

```python
# dashboard/services.py — mart_build_daily(target_date)
start = datetime.combine(target_date, time.min, tzinfo=Asia/Seoul)   # 그날 00:00 (한국)
end = start + timedelta(days=1)                                     # 다음 날 00:00

mart, _ = InspectionMart.objects.select_for_update().get_or_create(date=target_date)   # 그 날짜 줄 잠그기

InferenceEvent.objects.filter(recorded_at__gte=start, recorded_at__lt=end).aggregate(
    ok=Count("id", filter=Q(decision="OK")),
    ng=Count("id", filter=Q(decision="NG")),
    unknown=Count("id", filter=Q(decision="UNKNOWN")),
    total=Count("id"),
)
```

- DB 는 UTC 로 저장하므로, **한국 날짜의 시작 · 끝을 시각으로 만들어서** 범위로 자릅니다. 이렇게 해야 한국 오전 9시 이전 검사가 전날로 잡히지 않습니다. (테스트: `dashboard/tests.py`)
- 검사 2건이 동시에 끝나면 뒤에 온 Worker 는 잠금이 풀릴 때까지 기다렸다가 셉니다. 먼저 센 옛 숫자가 나중에 저장되어 건수가 줄어드는 일을 막습니다.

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

`KST = zoneinfo.ZoneInfo("Asia/Seoul")` · 계산 규칙은 02 DB설계서 8장을 따릅니다. 이런 통계가 자주 필요해지면 장치별 · 이물 종류별 마트를 추가합니다.

---

[← 6. Lakehouse 데이터 명세](06_Lakehouse데이터명세.md) · [목차](README.md) · [8. KPI 정의 →](08_KPI정의.md)
