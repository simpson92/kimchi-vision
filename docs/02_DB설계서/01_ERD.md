# 1. ERD

> 02 DB설계서 · 1 / 9 · [목차로](README.md)

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | Vision AI 김치 이물 검사 웹 시스템 |
| 버전 | v3.0 |
| 작성일 | 2026-12-07 (강사님 공통 산출물 기준으로 통합) |
| 합친 문서 | 06 ERD · 08 DataMart설계서(마트 구조 · 원본과의 관계) |

---

## 1-1. 엔티티 목록

| 항목 | 내용 |
| --- | --- |
| 원본 | [Lucidchart ERD](https://lucid.app/lucidchart/d7021a7f-08ac-4d83-834f-14f465c291a7/edit) |
| 구현 | `backend/accounts/models.py` (User), `backend/inspections/models.py` (검사 5개), `backend/dashboard/models.py` (원본 · 마트), `backend/safety/models.py` (라인 상태 · 쓰러짐 기록, 12회차 S4) |

| 테이블 | Django 앱 | DB 테이블명 | 한 줄의 의미 (Grain) |
| --- | --- | --- | --- |
| User (회원) | accounts | `accounts_user` | 회원 1명 |
| Device (디바이스) | inspections | `inspections_device` | 장치 1대 (웹 업로드도 `web-upload` 장치 1대) |
| AIModel (AI 모델) | inspections | `inspections_aimodel` | 모델 버전 1개 (`name` + `version`) |
| InspectionJob (검사 요청) | inspections | `inspections_inspectionjob` | 검사 요청 1회 (대기 · 성공 · 실패 모두 기록) |
| InferenceEvent (추론 결과) | inspections | `inspections_inferenceevent` | 성공한 검사 요청 1회의 최종 판정 |
| DetectionResult (검출 상세) | inspections | `inspections_detectionresult` | 검출된 이물 1개 |
| LakehouseRaw (레이크하우스 원본) | dashboard | `dashboard_lakehouseraw` | 추론 결과 1건의 원본 (이미지 위치 · 해시 · 응답 JSON) |
| InspectionMart (검사 마트) | dashboard | `dashboard_inspectionmart` | 날짜 1일 (판정별 건수 집계) |
| InspectionDefectMart (이물 유형 마트) | dashboard | `dashboard_inspectiondefectmart` | 날짜 1일 + 이물 종류 1개 |
| LineState (라인 상태) | safety | `safety_linestate` | 컨베이어 라인 1개 (지금은 `line-1` 하나) |
| FallEvent (쓰러짐 기록) | safety | `safety_fallevent` | 작업자 쓰러짐 판정 1회 (정지 → 재가동까지) |

앱 구성

| 앱 | 역할 | 모델 |
| --- | --- | --- |
| accounts | 회원가입과 로그인 | User |
| inspections | 김치 사진을 받아 검사하고 기록을 남김 (검사 화면 `/`, 추론 API) | Device, AIModel, InspectionJob, InferenceEvent, DetectionResult |
| ai_gateway | AI 서버(FastAPI)에 이미지를 보내고 결과를 받아옴 (통로) | 없음 |
| dashboard | 검사 데이터를 원본 · 마트로 정리하고 통계를 보여줌 | LakehouseRaw, InspectionMart, InspectionDefectMart |
| safety | 작업자 쓰러짐을 판정해 라인을 멈추고, 관리자가 재가동 (12회차 S4) | LineState, FallEvent |

---

## 1-2. 개념 ERD

![ERD v2.0](../images/erd.png)

| 구분 | 테이블 |
| --- | --- |
| 기준 정보 (먼저 등록, 계속 재사용) | User, Device, AIModel |
| 검사 흐름 (검사할 때마다 생김) | InspectionJob, InferenceEvent, DetectionResult |
| 분석 (보관 · 집계) | LakehouseRaw, InspectionMart, InspectionDefectMart (16-4 추가, 그림에는 아직 없음) |

- User 는 Django `AbstractUser` 를 상속합니다. 전체 컬럼은 02 DB설계서 4장에 있습니다.
- 그림과 코드가 다른 부분은 아래 **5. 그림과 코드의 차이** 에 정리했습니다. **코드(models.py)가 기준**입니다.

### 그림(erd.png)과 코드의 차이

그림을 코드로 옮기면서 아래 5가지를 정했습니다. 2026-12-09 그림 수정: ③ 반영(`ai_model_id`), InspectionJob `is_hidden` 추가, Device ↔ LakehouseRaw · InferenceEvent 관계 표기 수정, 키 글자 색(PK 빨강 · UK 파랑 · FK 초록), 겹친 관계선 분리. ① ② ④ ⑤ 는 그림을 그대로 두고 이 표로 차이를 설명합니다.

| # | 그림 | 코드 | 이유 |
| --- | --- | --- | --- |
| ① | InspectionJob `data_id` → LakehouseRaw | **삭제** | Job → Raw → Event → Job 순환 참조. 원본은 `job.event.raw` 로 찾을 수 있음 |
| ② | InspectionMart `date` + `task` (UK) | **`task` 삭제, `date` 만 UK** | 검사 종류가 김치 이물 검사 하나뿐이고, InferenceEvent 에 `task` 컬럼이 없음 |
| ③ | InferenceEvent `model_id` | **`ai_model_id`** | InspectionJob 과 같은 이름으로 통일 (2026-12-09 그림에도 반영) |
| ④ | User `created_at` | **`date_joined`** | `AbstractUser` 에 이미 가입 시각이 있음 (v1.0 에서 `created_at` 삭제) |
| ⑤ | InspectionMart 에 PK 없음 | **`id` (자동 PK)** | Django 기본. 중복 방지는 `date` UK 가 담당 |

---

## 1-3. 논리 ERD

| 부모 (PK) | 자식 (FK) | 관계 | 삭제 규칙 | 이유 |
| --- | --- | --- | --- | --- |
| User.id | InspectionJob.user_id (NULL) | 1 : N | SET_NULL | 회원 1명이 여러 번 요청. 탈퇴해도 검사 기록은 남김 |
| AIModel.id | InspectionJob.ai_model_id (NULL) | 1 : N | PROTECT | 모델 1개로 여러 번 요청. 쓴 모델은 삭제 대신 `is_active=False` |
| InspectionJob.id | InferenceEvent.job_id (FK, UK) | 1 : 0..1 | CASCADE | 실패한 요청에는 결과가 없음 |
| AIModel.id | InferenceEvent.ai_model_id | 1 : N | PROTECT | 결과를 낸 모델을 반드시 기록 |
| Device.id | InferenceEvent.device_id (NULL) | 1 : N | PROTECT | 장치 1대에서 결과 여러 건 |
| InferenceEvent.id | DetectionResult.inference_id | 1 : N | CASCADE | 결과 1건에 이물 0~N개 |
| InferenceEvent.id | LakehouseRaw.inference_id (FK, UK) | 1 : 0..1 | CASCADE | 결과 1건당 원본 1건. 저장 실패 시 없을 수 있음 |
| Device.id | LakehouseRaw.device_id | 1 : N | PROTECT | 원본이 어느 장치에서 왔는지 |
| InferenceEvent ⇢ InspectionMart | (FK 없음) | 집계 | - | Bronze · Silver · Gold 파일을 거쳐 날짜별 판정 건수를 저장 (`dashboard/services.py`) |
| DetectionResult ⇢ InspectionDefectMart | (FK 없음) | 집계 | - | 같은 흐름으로 날짜 + 이물 종류별 건수를 저장 |
| LineState.id | FallEvent.line_id | 1 : N | PROTECT | 라인 1개에서 쓰러짐 여러 번. 기록이 있으면 라인 삭제 불가 |
| Device.id | FallEvent.device_id | 1 : N | PROTECT | 어느 카메라가 감지했는지 (첫 프레임 때 `camera` 로 자동 등록) |
| User.id | FallEvent.resumed_by_id (NULL) | 1 : N | SET_NULL | 재가동한 관리자. 탈퇴해도 쓰러짐 기록은 남김 |

- 1:0..1 관계(결과 · 원본)는 자식 쪽에 **FK + UK** 를 함께 걸어서 만듭니다. Django에서는 `OneToOneField` 입니다.
- 원본(LakehouseRaw)은 요청 → 결과 → 원본 순서로 찾아갑니다. (`job.event.raw`)

### 설계 포인트 (발표용)

| 질문 | 답 |
| --- | --- |
| 왜 검사 요청과 추론 결과를 나눴나요? | 요청 상태(대기 · 성공 · 실패)와 판정 결과(OK · NG · UNKNOWN)는 다른 정보입니다. 실패한 요청은 결과가 없으므로 "요청 5건, 결과 4건" 이 될 수 있습니다. |
| `FAILED` 와 `NG` 는 뭐가 다른가요? | `FAILED` 는 작업 자체가 실패(AI 서버 연결 실패 등), `NG` 는 검사는 성공했고 이물이 있다는 판정입니다. |
| 왜 검출 상세를 따로 뒀나요? | 검사 1건에 이물이 여러 개 나올 수 있습니다. 검사 수와 이물 수를 섞어 세지 않기 위해 1:N 으로 분리했습니다. |
| `id` 가 있는데 `event_id` 는 왜 필요한가요? | `id` 는 우리 DB 안에서만 쓰는 번호입니다. `event_id` 는 AI 서버 · 원본 파일 · 로그처럼 DB 바깥에서도 같은 결과를 가리키는 이름입니다. (자동 생성: `evt_` + UUID) |
| AI 모델은 왜 삭제가 안 되나요? | 어떤 모델로 판정했는지는 품질 추적에 꼭 필요합니다. 그래서 PROTECT 로 막고, 쓰지 않는 모델은 `is_active=False` 로 바꿉니다. |
| 마트는 왜 FK 가 없나요? | 마트는 InferenceEvent 를 날짜별로 **집계한 결과**입니다. 특정 결과 1건을 가리키지 않습니다. |
| 같은 사진을 다시 올리면? | 새 검사입니다. 요청이 1줄 더 생깁니다. 그래서 `file_sha256` 에 UK 를 걸지 않았습니다. |

---

## 1-4. 물리 ERD

```mermaid
erDiagram
    USER |o--o{ INSPECTION_JOB : requests
    AI_MODEL |o--o{ INSPECTION_JOB : uses
    INSPECTION_JOB ||--o| INFERENCE_EVENT : result
    AI_MODEL ||--o{ INFERENCE_EVENT : predicts
    DEVICE |o--o{ INFERENCE_EVENT : captures
    INFERENCE_EVENT ||--o{ DETECTION_RESULT : detections
    INFERENCE_EVENT ||--o| LAKEHOUSE_RAW : raw
    DEVICE ||--o{ LAKEHOUSE_RAW : stores

    USER {
        bigint id PK
        varchar username UK
        varchar password
        datetime date_joined
        boolean is_staff
    }
    DEVICE {
        bigint id PK
        varchar name UK
        varchar device_type "upload / camera"
        datetime last_seen_at "NULL"
        boolean is_connected
    }
    AI_MODEL {
        bigint id PK
        varchar name UK "name + version"
        varchar version UK "name + version"
        varchar weights_path
        int imgsz
        float conf_threshold
        boolean is_active
    }
    INSPECTION_JOB {
        bigint id PK
        bigint user_id FK "NULL"
        bigint ai_model_id FK "NULL"
        varchar status "PENDING / RUNNING / SUCCESS / FAILED"
        varchar img_path
        datetime requested_at
        datetime started_at "NULL"
        int duration_ms "NULL"
        text error_msg "NULL"
    }
    INFERENCE_EVENT {
        bigint id PK
        varchar event_id UK
        bigint job_id FK,UK
        bigint ai_model_id FK
        bigint device_id FK "NULL"
        varchar decision "OK / NG / UNKNOWN"
        varchar file_name
        int detection_count
        float confidence "NULL"
        varchar rule_version
        datetime recorded_at
    }
    DETECTION_RESULT {
        bigint id PK
        bigint inference_id FK
        smallint class_id
        varchar class_name
        float x1
        float y1
        float x2
        float y2
        float confidence
    }
    LAKEHOUSE_RAW {
        bigint id PK
        bigint inference_id FK,UK
        bigint device_id FK
        varchar object_uri
        char file_sha256
        json raw_payload
        datetime ingested_at
    }
    INSPECTION_MART {
        bigint id PK
        date date UK
        int ok_count
        int ng_count
        int unknown_count
        int total_count
    }
```

---

## 1-5. Lakehouse 데이터 구조

| 층 | 우리 프로젝트 | 내용 |
| --- | --- | --- |
| 원본 (Bronze) | `lakehouse/bronze/*.jsonl` (운영 테이블의 사본, 덧붙이기만) | 들어온 그대로 (요청 · 결과 · 검출 · 원본 응답) |
| 정제 (Silver) | `lakehouse/silver/*.parquet` | 자료형을 맞추고 중복을 없앤 값 |
| 마트 (Gold) | `lakehouse/gold/*.parquet` → `dashboard_inspectionmart` · `dashboard_inspectiondefectmart` | 날짜별 판정 건수 · 이물 종류별 건수 |

- 교과 실습처럼 Bronze · Silver · Gold 를 **파일**(jsonl · parquet)로 만들고, 웹에서 바로 조회하도록 Gold 결과를 **통계 테이블**에 옮겨 담습니다. 자세한 흐름은 6장.

---

## 1-6. Data Mart 구조

| 구분 | 운영 테이블 (요청 · 결과 · 검출 상세 …) | 검사 마트 |
| --- | --- | --- |
| 목적 | 서비스 운영 (저장 · 화면 표시) | 통계 · 분석 |
| 설계 방식 | 정규화 (중복 없이 나눠서 FK로 연결) | 집계 (날짜별로 미리 세어 둔 숫자) |
| 조회 | 여러 테이블 JOIN · COUNT | 마트 한 테이블에서 바로 읽음 |
| 주요 질문 | "이번 검사의 결과는?" | "오늘 몇 건 검사했고 불량은 몇 건?" |

---

[목차](README.md) · [2. 데이터 기준 정의 →](02_데이터기준정의.md)
