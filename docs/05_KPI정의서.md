# 05. KPI 정의서

| 항목 | 내용 |
| --- | --- |
| 버전 | v1.0 |
| 작성일 | 2026-12-03 |
| 계산 기준 테이블 | `dashboard_inspectionmart` (시도 1건당 1줄, 실패 포함) · 이물 종류는 `inspections_detectionbox` 도 가능 |
| 사용처 | 관리자 통계 화면 (나중), 발표 자료 |

---

## 1. KPI 목록

| KPI | 계산 방법 | 필요한 원본 데이터 | 단위 |
| --- | --- | --- | --- |
| 전체 검사 요청 수 | 마트 행 수 | attempt_id | 건 |
| 정상 판정 수 | `decision = OK` 건수 | decision | 건 |
| 불량 판정 수 | `decision = NG` 건수 | decision | 건 |
| 작업 실패 수 | `status = FAILED` 건수 | status | 건 |
| **불량 판정률** | NG ÷ (OK + NG) × 100 | decision | % |
| **작업 실패율** | FAILED ÷ 전체 검사 요청 × 100 | status | % |
| 평균 추론 시간 | `inference_ms` 평균 (실패 건 제외) | inference_ms | ms |
| 검출 이물 수 | `box_count` 합계 | box_count | 개 |
| 이물 종류별 검출 수 | `label_counts` 값 합산 (또는 상세 결과를 label 로 GROUP BY) | label_counts / detectionbox.label | 개 |
| 일별 검사 수 | `requested_at` 의 **한국시간 날짜**별 건수 | requested_at | 건 |
| 장치별 검사 수 | `device_code` 별 건수 | device_code | 건 |
| 모델별 검사 수 · 불량률 | `model_key` 별 건수 · 불량률 | model_key, decision | 건, % |
| 회원별 검사 수 | `username` 별 건수 | username | 건 |

---

## 2. 계산 규칙

| 규칙 | 내용 |
| --- | --- |
| 분모가 0 | 0% 가 아니라 **N/A (계산 불가)** 로 표시 |
| 불량률의 분모 | 판정이 난 건수(OK + NG). 실패한 시도는 넣지 않음 |
| 실패율의 분모 | 전체 검사 요청 수 |
| 평균 추론 시간 | 실패 건(NULL)은 빼고 평균. FastAPI가 잰 **모델 추론 시간**이고, DRF ↔ FastAPI HTTP 왕복 시간은 포함하지 않음 |
| 날짜 기준 | DB는 UTC 저장 → 일별 통계는 **한국시간(Asia/Seoul)으로 바꾼 뒤** 날짜를 자름 (`TruncDate("requested_at", tzinfo=...)`) |
| 검사 수 vs 이물 수 | "불량 판정 수"(검사 단위)와 "검출 이물 수"(박스 단위)를 섞지 않음 |
| 소수점 | 비율은 소수 둘째 자리, 시간은 소수 첫째 자리까지 |

---

## 3. 예시 (6번 튜토리얼 shell 테스트 데이터)

| 시도 | 상태 | 판정 | 박스 | 추론 시간 |
| --- | --- | --- | --- | --- |
| sample_ng.jpg | SUCCESS | NG | 3 | 85.3 ms |
| sample_ok.jpg | SUCCESS | OK | 0 | 79.1 ms |
| sample_fail.jpg | FAILED | - | - | - |

| KPI | 결과 | 계산 |
| --- | --- | --- |
| 전체 검사 요청 수 | 3건 | |
| 불량 판정률 | 50.0% | 1 ÷ (1 + 1) × 100 |
| 작업 실패율 | 33.33% | 1 ÷ 3 × 100 |
| 평균 추론 시간 | 82.2 ms | (85.3 + 79.1) ÷ 2 |
| 검출 이물 수 | 3개 | 3 + 0 |

---

## 4. 주의

- **OK 비율이 높다고 AI 모델이 정확한 것은 아닙니다.** 모델 정확도(Precision · Recall · mAP)는 정답 라벨과 비교해야 알 수 있고, 이는 `kimchi/detection-model/reports/` 의 평가 결과로 따로 관리합니다.
- 알려진 약점: 병해 · 갈변(disease_browning)은 Final Model에서도 검출이 약합니다. 이물 종류별 통계를 볼 때 함께 표시하는 것이 좋습니다.
