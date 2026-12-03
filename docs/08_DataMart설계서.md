# 08. Data Mart 설계서

| 항목 | 내용 |
| --- | --- |
| 버전 | v1.0 |
| 작성일 | 2026-12-03 |
| 구현 | 테이블 `dashboard_inspectionmart` · 함수 `dashboard/services.py` 의 `build_mart()` |

---

## 1. 운영 테이블과 마트의 차이

| 구분 | 운영 테이블 (추론 시도 · 결과 · 박스 …) | 검사 마트 |
| --- | --- | --- |
| 목적 | 서비스 운영 (저장 · 화면 표시) | 통계 · 분석 |
| 설계 방식 | 정규화 (중복 없이 나눠서 FK로 연결) | 비정규화 (필요한 값을 한 줄에 복사) |
| 조회 | 여러 테이블 JOIN | 마트 한 테이블만 읽음 |
| 주요 질문 | "이번 검사의 결과는?" | "오늘 몇 건 검사했고 불량률은?" |

---

## 2. 마트 정의 — `inspection_mart`

| 항목 | 정의 |
| --- | --- |
| 목적 | 관리자 통계 (검사 수, 불량률, 실패율, 추론 시간, 이물 종류, 장치 · 모델별 현황) |
| 원본 데이터 | Inference Attempt, User, Device, AI Model, Inference Result, Detection Box |
| 저장 단위 (Grain) | **검사 요청 1회당 1줄 (실패 포함)** |
| 분석 기준 (Dimension) | 날짜(`requested_at`), 장치(`device_code`, `device_type`), 모델(`model_key`), 회원(`username`), 상태(`status`), 판정(`decision`) |
| 측정값 (Measure) | `box_count`, `max_confidence`, `inference_ms`, `label_counts` |
| 생성 방식 | 검사를 저장할 때 바로 `build_mart(attempt)` 호출 (실시간) |
| 재생성 | 같은 시도로 다시 부르면 덮어씀 (`update_or_create`) |
| 저장 위치 | 운영 DB 안의 테이블 (SQLite → 나중 PostgreSQL) |
| 활용 | 관리자 통계 API → 화면 그래프 (나중) |
| 검증 기준 | 마트 행 수 = 추론 시도 행 수, 마트 `box_count` 합 = 상세 결과 행 수 (10 데이터검증시나리오) |

교과와의 차이
- 교과의 기본 마트(`mart_daily`)는 **날짜 + 검사 종류별 1줄**(집계된 형태)입니다.
- 우리 마트는 **검사 1건당 1줄**로, 교과의 Fact 테이블(FactInference)에 가깝습니다. 날짜 · 장치 · 모델 어느 기준으로든 다시 집계할 수 있습니다.
- 날짜별 집계 마트(`mart_daily`)는 필요해지면 이 마트에서 GROUP BY 로 만듭니다. (11 설계변경이력의 다음 변경 후보)

---

## 3. 컬럼 명세

| 컬럼명 | 역할 | 자료형 | 출처 |
| --- | --- | --- | --- |
| attempt_id | 기준 키 (1:1) | BIGINT | 추론 시도 |
| requested_at | Dimension: 날짜 | DATETIME | 추론 시도 |
| username | Dimension: 회원 | VARCHAR(150) | User |
| device_code | Dimension: 장치 | VARCHAR(50) | Device |
| device_type | Dimension: 장치 종류 | VARCHAR(20) | Device |
| model_key | Dimension: 모델 | VARCHAR(100) | AI Model |
| conf_threshold | 참고: 당시 확신도 기준점 | FLOAT | AI Model |
| status | Dimension: 작업 상태 | VARCHAR(10) | 추론 시도 |
| error_message | 참고: 실패 이유 | TEXT | 추론 시도 |
| decision | Dimension: 판정 | VARCHAR(2) | 추론 결과 |
| max_confidence | Measure | FLOAT | 추론 결과 |
| box_count | Measure | INTEGER | 추론 결과 |
| inference_ms | Measure | FLOAT | 추론 결과 |
| label_counts | Measure: 이물 종류별 개수 | JSON | 상세 결과 (집계) |
| top_label | Dimension: 대표 이물 | VARCHAR(50) | 상세 결과 (집계) |

---

## 4. 마트로 만드는 통계 예시

| 통계 | ORM |
| --- | --- |
| 일별 검사 · 불량 · 실패 수 | `InspectionMart.objects.annotate(day=TruncDate("requested_at", tzinfo=KST)).values("day").annotate(total=Count("id"), ng=Count("id", filter=Q(decision="NG")), failed=Count("id", filter=Q(status="FAILED")))` |
| 장치별 검사 수 | `InspectionMart.objects.values("device_code").annotate(total=Count("id"))` |
| 모델별 평균 추론 시간 | `InspectionMart.objects.values("model_key").annotate(avg_ms=Avg("inference_ms"))` |
| 대표 이물별 불량 건수 | `InspectionMart.objects.filter(decision="NG").values("top_label").annotate(n=Count("id"))` |

`KST = zoneinfo.ZoneInfo("Asia/Seoul")` · 계산 규칙은 05 KPI정의서를 따릅니다.

---

## 5. 레이크하우스 원본과의 관계

| 층 | 우리 프로젝트 | 내용 |
| --- | --- | --- |
| 원본 (Bronze) | `dashboard_lakehouseraw` + `media/raw/` 이미지 파일 | 들어온 그대로 (위치 · 해시 · 업로드 정보) |
| 정제 (Silver) | 운영 테이블 (추론 시도 · 결과 · 박스) | 컬럼 · 자료형을 정리해 나눠 저장 |
| 마트 (Gold) | `dashboard_inspectionmart` | 통계용으로 한 줄에 펼침 |

- 교과 실습은 Bronze · Silver · Gold 를 **파일**(jsonl · parquet)로 만들지만, 우리는 원본 · 마트를 **DB 테이블**로 두었습니다. 웹 서비스에서 바로 조회하기 위해서입니다.
