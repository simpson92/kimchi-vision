# 6. Lakehouse 데이터 명세

> 02 DB설계서 · 6 / 9 · [목차로](README.md)

들어온 데이터를 **원본(Bronze) → 정제(Silver) → 집계(Gold)** 3단계로 나눠 저장합니다. 구조 그림은 02 DB설계서 1-5절, 컬럼 단위 변환은 이 문서 9장(데이터 매핑)을 봅니다.

## 계층별 저장 기준

| 층 | 저장 위치 | 한 줄의 의미 (Grain) | 저장하는 것 | 만드는 곳 | 만드는 때 |
| --- | --- | --- | --- | --- | --- |
| 원본 보관 (DB) | 이미지 파일 `media/uploads/YYYY/MM/DD/` + 테이블 `dashboard_lakehouseraw` | 추론 결과 1건 | 원본 이미지 위치(`object_uri`) · 해시(`file_sha256`) · AI 서버 응답 JSON 그대로(`raw_payload`) | `dashboard/services.py` 의 `lakehouse_raw_create()` | 검사 성공 시, 결과 저장과 같은 트랜잭션 |
| 운영 기록 (DB) | `inspections_inspectionjob` · `inspections_inferenceevent` · `inspections_detectionresult` | 요청 1회 · 결과 1건 · 이물 1개 | AI 응답을 컬럼 · 자료형으로 나누고 서비스 판정(`decision`)을 붙인 값 | `inspections/services.py` 의 `inspection_queue()` (요청) · `inspection_run_ai()` (결과, Celery Worker) | 검사 접수 · 결과 저장 시 |
| Bronze (원본 사본) | `backend/lakehouse/bronze/` 의 `inspection_jobs` · `inference_events` · `detection_results` · `lakehouse_raw` `.jsonl` | DB 1줄 = 파일 1줄 | 운영 테이블 값 그대로 | `export_bronze` | 자동 집계 때마다 **새로 끝난 검사만 뒤에 덧붙임** |
| Silver (정제) | `backend/lakehouse/silver/*.parquet` | 요청 1회 · 결과 1건 · 이물 1개 · 원본 1건 | 자료형을 맞추고 같은 `id` 는 마지막 줄만 남긴 값 | `build_silver` → `validate_silver` | 자동 집계 때마다 다시 만듦 |
| Gold (집계) | `backend/lakehouse/gold/mart_daily.parquet` · `mart_defect.parquet` | 날짜 1일 · 날짜 + 이물 종류 | 판정별 건수 · 이물 종류별 이물 수와 검사 수 | `build_mart_daily` · `build_mart_defect` | 자동 집계 때마다 다시 만듦 |
| 통계 테이블 (DB) | `dashboard_inspectionmart` · `dashboard_inspectiondefectmart` | Gold 와 같음 | Gold 파일 값 그대로 | `dashboard/services.py` 의 `mart_build_from_gold()` → `validate_marts` | Gold 를 만든 직후 |

- 관리자 통계 API(S1 ~ S3)는 Gold 를 옮겨 담은 통계 테이블을 읽고, Gold 에 없는 값(요청 수 · 실패 수 · 처리 시간)만 `inspectionjob` 에서 바로 셉니다. (03 API명세서 3장)

## 자동 집계 (16-4)

```
Celery Beat (10초마다) → Redis → Celery Worker : dashboard.tasks.lakehouse_run_task → services.lakehouse_run()
   export_bronze → build_silver → validate_silver → build_mart_daily → build_mart_defect → mart_build_from_gold() → validate_marts
```

| 항목 | 기준 |
| --- | --- |
| 간격 | `config/settings.py` 의 `CELERY_BEAT_SCHEDULE` 10초. 8초 안에 시작하지 못한 작업은 버려서 쌓이지 않음 (`expires`) |
| 겹침 방지 | PostgreSQL advisory lock. 앞의 집계가 끝나지 않았으면 이번 것은 건너뜀 (`event=lakehouse_skipped`) |
| 실패했을 때 | 그 단계에서 멈추고 통계 테이블은 바꾸지 않음 → 화면에는 마지막 정상 숫자가 남음 |
| 여러 번 실행 | Silver · Gold 를 매번 처음부터 만들어 숫자가 두 배가 되지 않음 |
| DB 를 새로 만들었을 때 | Bronze 에 다른 DB 의 기록이 섞이지 않게 `export_bronze` 가 멈추고 안내함. 기존 `lakehouse/` 폴더 이름을 바꿔 보관한 뒤 다시 실행 |

## 변환 기준

| 단계 | 입력 | 변환 | 출력 |
| --- | --- | --- | --- |
| 수집 → 원본 보관 | 업로드 이미지 · AI 서버 응답 | 이미지는 파일로 저장하고 위치 · SHA-256 해시만 기록, AI 응답은 손대지 않고 JSON 그대로 | `lakehouseraw` 1줄 |
| 원본 → 운영 기록 | AI 응답 (`is_defect` · `detections` · `confidence` · `model`) | 판정 규칙 v1(`inspection_decide()`)로 `decision` 결정, 검출 목록을 이물 1개당 1줄로 분리, 이물 0개일 때 확신도 0.0 → NULL, 처음 보는 모델 버전은 AI 모델 테이블에 자동 등록 | `inferenceevent` 1줄 + `detectionresult` N줄 |
| 운영 기록 → Bronze | 상태가 `SUCCESS` · `FAILED` 인 요청과 그 결과 | 파일에 없는 `id` 만 JSONL 뒤에 덧붙임. 이미 쓴 줄은 고치지 않음 | `bronze/*.jsonl` |
| Bronze → Silver | JSONL 4개 | 자료형 맞추기, 같은 `id` 가 여러 줄이면 마지막 줄만, 부모 · 자식 관계와 건수 검증 | `silver/*.parquet` |
| Silver → Gold | `recorded_at` · `decision` · `class_id` | 한국 날짜로 바꿔 날짜별 · 이물 종류별로 묶어 세기 | `gold/*.parquet` |
| Gold → 통계 테이블 | Gold 파일 2개 | 한 트랜잭션으로 옮겨 담고 검증, Gold 에 없는 날짜는 지움 | `inspectionmart` · `inspectiondefectmart` |

- 원본 보관과 운영 기록은 **같은 트랜잭션**에서 만듭니다. 하나라도 실패하면 둘 다 저장하지 않고 요청만 `FAILED` 로 남습니다. (이 문서 2장 저장 정책)
- 실패한 요청은 `inspection_jobs` 에만 있고, 결과가 없으므로 Gold 에 들어가지 않습니다. 이미지 파일은 `inspectionjob.img_path` 에 남습니다.

## 보관 기준

| 항목 | 기준 |
| --- | --- |
| Bronze 보관 | 지우지 않습니다. 사용자가 기록을 숨겨도(I5) 원본 · 마트는 그대로 둡니다 |
| 파일 보관 | `lakehouse/` 폴더는 Git 에 올리지 않습니다. Docker 는 `backend/lakehouse/`, Kubernetes 는 PVC `lakehouse-data` 에 둡니다 |
| 재처리 근거 | 판정 규칙이 바뀌면(`rule_version`) `raw_payload` 의 AI 응답으로 Silver · Gold 를 다시 계산할 수 있습니다 |
| 중복 확인 | 같은 사진은 `file_sha256` 이 같아서 찾을 수 있습니다. 다시 올리면 새 검사로 기록합니다 (UK 아님) |
| 보안 | 이미지는 NDA 데이터라 `media/` 를 Git 에 올리지 않고, 화면에는 로그인 확인 API(I4)로만 보여줍니다 |

## 교과 방식과 다른 점

| 항목 | 교과 실습 | 우리 프로젝트 | 이유 |
| --- | --- | --- | --- |
| Bronze | `bronze_events.jsonl` 파일 | JSONL 4개 (운영 테이블과 같은 모양) + `dashboard_lakehouseraw` 테이블 | 원본을 결과(InferenceEvent)와 FK 로도 묶어 바로 찾기 위해 |
| Silver | `silver_events.parquet` 파일 | Parquet 4개 | 요청 · 결과 · 이물 · 원본의 한 줄 의미가 서로 다름 |
| Gold | `gold_summary.json` · `mart_daily.parquet` 파일 | `mart_daily` · `mart_defect` `.parquet` + 통계 테이블 2개 | 관리자 화면에서 API 로 바로 조회 |
| 생성 이력 | `MartSnapshot` (집계 실행 1회당 1줄) | 두지 않음 | 마지막 집계 시각은 `inspectionmart.updated_at`, 실행 기록은 Worker 로그(`event=lakehouse_done`)로 확인 |
| 집계 기준 | 날짜 + 검사 종류(`task`) | 날짜만 | 검사 종류가 김치 이물 검사 하나뿐 |

- 데이터가 많아지면 Silver · Gold 를 매번 전부 만드는 대신 바뀐 날짜만 다시 계산하는 방식을 검토합니다.

---

[← 5. 사용자 정보 정의](05_사용자정보정의.md) · [목차](README.md) · [7. Data Mart 테이블 명세 →](07_DataMart테이블명세.md)
