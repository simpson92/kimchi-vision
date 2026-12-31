# 8. KPI 정의

> 02 DB설계서 · 8 / 9 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 계산 기준 테이블 | 판정 건수 `dashboard_inspectionmart` (날짜 1일당 1줄) · 실패 · 처리 시간 `inspections_inspectionjob` · 이물 수 · 이물 종류 `dashboard_inspectiondefectmart` (날짜 + 이물 종류) · 장치 · 모델별 `inspections_inferenceevent` |
| 사용처 | 관리자 대시보드 `/dashboard/`, 발표 자료 |

## KPI 목록

KPI ID 는 이 표에 생긴 순서대로 붙이고, 다른 문서에서는 `KPI-06 불량 판정률` 처럼 이름과 함께 씁니다 (공통개발규약 ID-04).

| KPI ID | KPI | 계산 방법 | 원본 테이블 · 컬럼 | 단위 |
| --- | --- | --- | --- | --- |
| KPI-01 | 전체 검사 요청 수 | 요청 행 수 (대기 · 성공 · 실패 모두) | inspectionjob | 건 |
| KPI-02 | 정상 판정 수 | 마트 `ok_count` | inspectionmart | 건 |
| KPI-03 | 불량 판정 수 | 마트 `ng_count` | inspectionmart | 건 |
| KPI-04 | 판정 불가 수 | 마트 `unknown_count` (규칙 v1 에서는 항상 0) | inspectionmart | 건 |
| KPI-05 | 작업 실패 수 | `status = FAILED` 건수 | inspectionjob.status | 건 |
| KPI-06 | **불량 판정률** | NG ÷ (OK + NG) × 100 | inspectionmart | % |
| KPI-07 | **작업 실패율** | FAILED ÷ (SUCCESS + FAILED) × 100 | inspectionjob.status | % |
| KPI-08 | 평균 처리 시간 | 성공한 요청의 `duration_ms` 평균 (업로드 저장 → 결과 저장 전체) | inspectionjob.duration_ms | ms |
| KPI-09 | 검출 이물 수 | 이물 유형 마트 `detection_count` 합계 (= 검출 상세 행 수) | inspectiondefectmart | 개 |
| KPI-10 | 이물 종류별 검출 수 | 이물 유형 마트를 이물 종류별로 합계 | inspectiondefectmart | 개 |
| KPI-11 | 일별 검사 수 | 마트 `total_count` (날짜 = 한국시간 기준) | inspectionmart.date | 건 |
| KPI-12 | 장치별 검사 수 | 결과를 `device` 별 건수 | inferenceevent.device_id | 건 |
| KPI-13 | 모델별 검사 수 · 불량률 | 결과를 `ai_model` (이름 + 버전) 별 건수 · 불량률 | inferenceevent.ai_model_id, decision | 건, % |
| KPI-14 | 회원별 검사 수 | 요청을 `user` 별 건수 | inspectionjob.user_id | 건 |

## 계산 규칙

| 규칙 | 내용 |
| --- | --- |
| 분모가 0 | 0% 가 아니라 **N/A (계산 불가)** 로 표시 |
| 불량률의 분모 | 판정이 난 건수(OK + NG). 실패한 요청 · UNKNOWN 은 넣지 않음 |
| 실패율의 분모 | 끝난 요청 수(SUCCESS + FAILED). 아직 진행 중인 PENDING · RUNNING 은 빼고 계산 |
| 처리 시간 | `duration_ms` 는 DRF 가 잰 **요청 전체 시간**(이미지 저장 + AI 호출 + DB 저장). 모델 추론만의 시간은 `lakehouseraw.raw_payload["inference_ms"]` |
| 날짜 기준 | DB는 UTC 저장 → 일별 통계는 **한국시간(Asia/Seoul)으로 바꾼 뒤** 날짜를 자름. 마트는 이미 한국 날짜로 집계 (`build_mart_daily` · `build_mart_defect`) |
| 결과 날짜 vs 요청 날짜 | 마트는 결과 기록 시각(`recorded_at`) 기준, 실패율은 요청 시각(`requested_at`) 기준 |
| 검사 수 vs 이물 수 | "불량 판정 수"(검사 단위)와 "검출 이물 수"(박스 단위)를 섞지 않음 |
| 소수점 | 비율은 소수 둘째 자리, 시간은 소수 첫째 자리까지 |

## 예시 (7번 테스트 데이터)

| 요청 | 상태 | 판정 | 검출 | 처리 시간 |
| --- | --- | --- | --- | --- |
| 김치 사진 1.jpg | SUCCESS | NG | 2 (insect, leaf) | 8 ms |
| clean.jpg | SUCCESS | OK | 0 | 4 ms |
| err.jpg | FAILED | - | - | 3 ms |

| KPI ID | KPI | 결과 | 계산 |
| --- | --- | --- | --- |
| KPI-01 | 전체 검사 요청 수 | 3건 | |
| - | 마트 (그날) | OK 1 · NG 1 · UNKNOWN 0 · 전체 2 | 실패 건은 결과가 없어 마트에 안 들어감 |
| KPI-06 | 불량 판정률 | 50.00% | 1 ÷ (1 + 1) × 100 |
| KPI-07 | 작업 실패율 | 33.33% | 1 ÷ (2 + 1) × 100 |
| KPI-08 | 평균 처리 시간 | 6.0 ms | (8 + 4) ÷ 2 |
| KPI-09 | 검출 이물 수 | 2개 | 2 + 0 |

## 주의

- **OK 비율이 높다고 AI 모델이 정확한 것은 아닙니다.** 모델 정확도(Precision · Recall · mAP)는 정답 라벨과 비교해야 알 수 있고, 이는 `AI/detection-model/reports/` 의 평가 결과로 따로 관리합니다.
- 알려진 약점: 병해 · 갈변(disease_browning)은 Final Model에서도 검출이 약합니다. 이물 종류별 통계를 볼 때 함께 표시하는 것이 좋습니다.
- 모델을 바꾸면(`MODEL_VERSION`) 결과마다 새 버전이 기록되므로, 모델별 불량률로 바꾸기 전후를 비교할 수 있습니다.

---

[← 7. Data Mart 테이블 명세](07_DataMart테이블명세.md) · [목차](README.md) · [9. 데이터 매핑 정의 →](09_데이터매핑정의.md)
