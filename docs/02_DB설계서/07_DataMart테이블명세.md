# 7. Data Mart 테이블 명세

> 02 DB설계서 · 7 / 9 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 구현 | 테이블 `dashboard_inspectionmart` · `dashboard_inspectiondefectmart` · 함수 `dashboard/services.py` 의 `lakehouse_run()` · `mart_build_from_gold()` |

## 마트 정의 — `inspection_mart`

| 항목 | 정의 |
| --- | --- |
| 목적 | 관리자 통계의 기본: 일별 검사 수 · 판정별 건수 · 불량률 |
| 원본 데이터 | Gold `mart_daily.parquet` (처음 원본은 InferenceEvent 의 `recorded_at`, `decision`) |
| 저장 단위 (Grain) | **날짜 1일당 1줄** (한국시간 기준) |
| 분석 기준 (Dimension) | 날짜(`date`) |
| 측정값 (Measure) | `ok_count`, `ng_count`, `unknown_count`, `total_count` |
| 생성 방식 | Celery Beat 가 10초마다 부르는 `lakehouse_run()` 이 Bronze → Silver → Gold 를 만든 뒤 `mart_build_from_gold()` 로 옮겨 담음 |
| 재생성 | 같은 날짜는 덮어쓰고 Gold 에 없는 날짜는 지움 → 몇 번을 다시 돌려도 결과가 같음 |
| 저장 위치 | 운영 DB(PostgreSQL) 안의 테이블 |
| 활용 | 관리자 통계 API S1 · S2 → 대시보드 |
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
| updated_at | 집계 시각 | TIMESTAMP WITH TIME ZONE (NULL 가능) | 마지막으로 Gold 를 옮겨 담은 시각 → 화면의 "마지막 집계" |

## 이물 유형 마트 — `inspection_defect_mart`

| 항목 | 정의 |
| --- | --- |
| 목적 | 이물 종류별 검출 수 (S3 그래프) · 검출 이물 수 카드 (S1) |
| 원본 데이터 | Gold `mart_defect.parquet` |
| 저장 단위 (Grain) | **날짜 1일 + 이물 종류 1개당 1줄** |
| 재생성 | 한 트랜잭션 안에서 모두 지우고 다시 넣음 → 화면에는 옛 숫자 또는 새 숫자만 보임 |
| 따로 둔 이유 | `inspection_mart` 는 날짜당 1줄이라 이물 종류를 담을 칸이 없음 |

| 컬럼명 | 역할 | 자료형 | 출처 · 계산 |
| --- | --- | --- | --- |
| id | PK (자동) | BIGINT | Django |
| date | Dimension (UK) | DATE | 결과 기록 시각의 한국 날짜 |
| class_id · class_name | Dimension (UK) | SMALLINT · VARCHAR(50) | 이물 종류 |
| detection_count | Measure | INTEGER | 이물 개수 |
| inspection_count | Measure | INTEGER | 그 이물이 1개 이상 나온 검사 수 |

UK 는 `date` + `class_id` + `class_name` 입니다.

## 집계 방법

```
build_mart_daily  : Silver inference_events 를 한국 날짜로 묶어 판정별로 세기      → gold/mart_daily.parquet
build_mart_defect : Silver detection_results 를 날짜 + 이물 종류로 묶어 세기       → gold/mart_defect.parquet
mart_build_from_gold() : 두 파일을 한 트랜잭션으로 통계 테이블에 옮겨 담기 → validate_marts 가 실패하면 되돌림
```

- DB 는 UTC 로 저장하므로 **한국 날짜로 바꾼 뒤** 묶습니다. 이렇게 해야 한국 오전 9시 이전 검사가 전날로 잡히지 않습니다. (테스트: `dashboard/test_lakehouse.py`)
- 집계 작업이 겹치면 뒤의 것은 건너뜁니다(advisory lock).

마트로 만드는 통계 예시

| 통계 | ORM |
| --- | --- |
| 최근 7일 일별 현황 | `InspectionMart.objects.order_by("-date")[:7]` |
| 이물 종류별 검출 수 | `InspectionDefectMart.objects.values("class_name").annotate(n=Sum("detection_count"))` |
| 기간 불량률 | `InspectionMart.objects.filter(date__range=(a, b)).aggregate(ok=Sum("ok_count"), ng=Sum("ng_count"))` → NG ÷ (OK + NG) |

마트에 없는 통계 (운영 테이블에서 바로)

| 통계 | ORM |
| --- | --- |
| 일별 실패 수 | `InspectionJob.objects.filter(status="FAILED").annotate(day=TruncDate("requested_at", tzinfo=KST)).values("day").annotate(n=Count("id"))` |
| 장치 · 모델별 검사 수 | `InferenceEvent.objects.values("device__name", "ai_model__name", "ai_model__version").annotate(n=Count("id"))` |

`KST = zoneinfo.ZoneInfo("Asia/Seoul")` · 계산 규칙은 02 DB설계서 8장을 따릅니다. 이런 통계가 자주 필요해지면 장치별 마트를 추가합니다.

---

[← 6. Lakehouse 데이터 명세](06_Lakehouse데이터명세.md) · [목차](README.md) · [8. KPI 정의 →](08_KPI정의.md)
