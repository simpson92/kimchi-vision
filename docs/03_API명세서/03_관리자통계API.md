# 3. 관리자 통계 API

> 03 API명세서 · 3 / 6 · [목차로](README.md)

세 API 모두 쿼리 `date_from` · `date_to` (기본 최근 7일), 응답에 실제 적용한 기간을 함께 돌려줍니다.
에러: 401 (로그인 안 함), 403 (일반 사용자), 400 (날짜 형식 오류, `date_from` > `date_to`, 366일 초과)

## S1. 요약 숫자 카드

`GET /dashboard/api/summary/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "job_count": 128,
  "success_count": 125,
  "failed_count": 3,
  "total_count": 125,
  "ok_count": 96,
  "ng_count": 29,
  "unknown_count": 0,
  "defect_rate": 23.2,
  "failure_rate": 2.34,
  "detection_count": 47,
  "avg_duration_ms": 812.4,
  "mart_updated_at": "2026-12-04T15:20:02.103000+09:00"
}
```

| 값 | 계산 (02 DB설계서 8장) | 원본 |
| --- | --- | --- |
| job_count · success_count · failed_count | 기간 안의 요청 수 (요청 시각 기준) | InspectionJob |
| total_count · ok_count · ng_count · unknown_count | 마트 합계 (결과 시각 기준). `total_count` 는 결과가 나온 검사만, `job_count` 는 실패 · 대기까지 셈 | InspectionMart |
| defect_rate | NG ÷ (OK + NG) × 100, 분모 0이면 `null` | InspectionMart |
| failure_rate | FAILED ÷ (SUCCESS + FAILED) × 100, 분모 0이면 `null` | InspectionJob |
| detection_count | 이물 유형 마트 합계 (**이물 수**) | InspectionDefectMart |
| avg_duration_ms | 성공한 요청의 `duration_ms` 평균, 없으면 `null` | InspectionJob |
| mart_updated_at | 마지막 집계 시각 (조회 기간과 상관없음), 집계한 적이 없으면 `null` | InspectionMart |

- 마트 값은 10초마다 자동 집계되므로 검사 직후에는 잠깐 옛 숫자일 수 있습니다. `job_count` 는 바로 바뀝니다. (02 DB설계서 6장)

## S2. 일별 OK / NG

`GET /dashboard/api/daily/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "days": [
    {"date": "2026-11-28", "ok_count": 0, "ng_count": 0, "unknown_count": 0, "total_count": 0},
    {"date": "2026-11-29", "ok_count": 14, "ng_count": 5, "unknown_count": 0, "total_count": 19},
    "…",
    {"date": "2026-12-04", "ok_count": 1, "ng_count": 1, "unknown_count": 0, "total_count": 2}
  ]
}
```
- 원본: InspectionMart. **검사가 없는 날도 0으로 채워서** 날짜 순서대로 돌려줍니다. (그래프 막대가 빠지지 않게)

## S3. 클래스별 검출 수

`GET /dashboard/api/classes/`

```json
{
  "date_from": "2026-11-28",
  "date_to": "2026-12-04",
  "classes": [
    {"class_id": 3, "class_name": "insect", "detection_count": 18, "inspection_count": 12},
    {"class_id": 0, "class_name": "leaf_paper", "detection_count": 11, "inspection_count": 9},
    {"class_id": 1, "class_name": "plastic_stone_metal", "detection_count": 7, "inspection_count": 7}
  ]
}
```
- 원본: InspectionDefectMart (날짜는 결과의 `recorded_at` 기준). 검출 수가 많은 순서.
- `detection_count` = 이물 개수, `inspection_count` = 그 이물이 1개 이상 나온 **검사 수**. 사진 1장에 벌레 3마리면 detection 3 · inspection 1 입니다.
- 한 번도 검출되지 않은 클래스는 목록에 나오지 않습니다.

---

[← 2. 업무 API 상세 명세](02_업무API상세명세.md) · [목차](README.md) · [4. 회원가입 · JWT 인증 API →](04_회원가입JWT인증API.md)
