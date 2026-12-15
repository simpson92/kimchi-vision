# 6. Lakehouse 데이터 명세

> 02 DB설계서 · 6 / 9 · [목차로](README.md)

들어온 데이터를 **원본(Bronze) → 정제(Silver) → 집계(Gold)** 3단계로 나눠 저장합니다. 구조 그림은 02 DB설계서 1-5절, 컬럼 단위 변환은 이 문서 9장(데이터 매핑)을 봅니다.

## 계층별 저장 기준

| 층 | 저장 위치 | 한 줄의 의미 (Grain) | 저장하는 것 | 만드는 곳 | 만드는 때 |
| --- | --- | --- | --- | --- | --- |
| Bronze (원본) | 이미지 파일 `media/uploads/YYYY/MM/DD/` + 테이블 `dashboard_lakehouseraw` | 추론 결과 1건 | 원본 이미지 위치(`object_uri`) · 해시(`file_sha256`) · AI 서버 응답 JSON 그대로(`raw_payload`) | `dashboard/services.py` 의 `lakehouse_raw_create()` | 검사 성공 시, 결과 저장과 같은 트랜잭션 |
| Silver (정제) | `inspections_inspectionjob` · `inspections_inferenceevent` · `inspections_detectionresult` | 요청 1회 · 결과 1건 · 이물 1개 | AI 응답을 컬럼 · 자료형으로 나누고 서비스 판정(`decision`)을 붙인 값 | `inspections/services.py` 의 `inspection_queue()` (요청) · `inspection_run_ai()` (결과, Celery Worker) | 검사 접수 · 결과 저장 시 |
| Gold (집계) | `dashboard_inspectionmart` | 날짜 1일 (한국시간) | 판정별 건수 (OK · NG · UNKNOWN · 전체) | `dashboard/services.py` 의 `mart_build_daily()` · `mart_build_for()` | 결과를 저장한 직후 그날 줄을 다시 계산 |

- 관리자 통계 API(S1 ~ S3)는 Gold 를 기본으로 쓰고, Gold 에 없는 값(실패 수 · 처리 시간 · 이물 종류별 수)은 Silver 에서 바로 셉니다. (03 API명세서 3장)

## 변환 기준

| 단계 | 입력 | 변환 | 출력 |
| --- | --- | --- | --- |
| 수집 → Bronze | 업로드 이미지 · AI 서버 응답 | 이미지는 파일로 저장하고 위치 · SHA-256 해시만 기록, AI 응답은 손대지 않고 JSON 그대로 | `lakehouseraw` 1줄 |
| Bronze → Silver | AI 응답 (`is_defect` · `detections` · `confidence` · `model`) | 판정 규칙 v1(`inspection_decide()`)로 `decision` 결정, 검출 목록을 이물 1개당 1줄로 분리, 이물 0개일 때 확신도 0.0 → NULL, 처음 보는 모델 버전은 AI 모델 테이블에 자동 등록 | `inferenceevent` 1줄 + `detectionresult` N줄 |
| Silver → Gold | `inferenceevent.recorded_at` · `decision` | 한국 날짜로 바꿔 날짜별로 묶고 판정별 개수 세기, 같은 날짜는 덮어쓰기(`update_or_create`) | `inspectionmart` 날짜 1줄 |

- 실제 코드에서는 Bronze 와 Silver 를 **같은 트랜잭션**에서 만듭니다. 하나라도 실패하면 둘 다 저장하지 않고 요청만 `FAILED` 로 남습니다. (이 문서 2장 저장 정책)
- 실패한 요청은 결과가 없으므로 Bronze · Gold 에 들어가지 않습니다. 이미지 파일은 `inspectionjob.img_path` 에 남습니다.

## 보관 기준

| 항목 | 기준 |
| --- | --- |
| Bronze 보관 | 지우지 않습니다. 사용자가 기록을 숨겨도(I5) 원본 · 마트는 그대로 둡니다 |
| 재처리 근거 | 판정 규칙이 바뀌면(`rule_version`) `raw_payload` 의 AI 응답으로 Silver · Gold 를 다시 계산할 수 있습니다 |
| 중복 확인 | 같은 사진은 `file_sha256` 이 같아서 찾을 수 있습니다. 다시 올리면 새 검사로 기록합니다 (UK 아님) |
| 보안 | 이미지는 NDA 데이터라 `media/` 를 Git 에 올리지 않고, 화면에는 로그인 확인 API(I4)로만 보여줍니다 |

## 교과 방식과 다른 점

| 항목 | 교과 실습 | 우리 프로젝트 | 이유 |
| --- | --- | --- | --- |
| Bronze | `bronze_events.jsonl` 파일 | `dashboard_lakehouseraw` 테이블 + 이미지 파일 | 원본을 결과(InferenceEvent)와 FK 로 묶어 바로 찾기 위해 |
| Silver | `silver_events.parquet` 파일 | 운영 테이블 3개 | 서비스가 쓰는 정제 데이터가 이미 운영 테이블에 있음 |
| Gold | `gold_summary.json` · `mart_daily.parquet` 파일 | `dashboard_inspectionmart` 테이블 | 관리자 화면에서 API 로 바로 조회 |
| 생성 이력 | `MartSnapshot` (집계 실행 1회당 1줄) | 두지 않음 | 결과를 저장할 때마다 그날 마트를 다시 계산해서 따로 실행 이력이 생기지 않음 |
| 집계 기준 | 날짜 + 검사 종류(`task`) | 날짜만 | 검사 종류가 김치 이물 검사 하나뿐 |

- 데이터가 많아져 분석용 파일이 필요해지면, Silver 테이블을 Parquet 으로 내보내는 단계를 추가합니다.

---

[← 5. 사용자 정보 정의](05_사용자정보정의.md) · [목차](README.md) · [7. Data Mart 테이블 명세 →](07_DataMart테이블명세.md)
