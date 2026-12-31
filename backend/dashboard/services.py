import logging
from datetime import date, datetime, time, timedelta
from io import StringIO

import pandas as pd
from django.conf import settings
from django.core.management import call_command
from django.db import connection, transaction
from django.db.models import Avg, Count, Max, Q, Sum
from django.utils import timezone

from inspections.models import InferenceEvent, InspectionJob

from .models import InspectionDefectMart, InspectionMart, LakehouseRaw

logger = logging.getLogger(__name__)

# 레이크하우스 집계가 동시에 두 번 돌지 않게 잡는 잠금 번호 (16-4 수업에서 따온 숫자, 다른 뜻 없음)
LAKEHOUSE_LOCK_KEY = 1604


@transaction.atomic
def mart_build_daily(target_date: date) -> InspectionMart:
    """
    [마트 만들기] 하루치 추론 결과 → 검사 마트 1줄

    - 원본: InferenceEvent (recorded_at 기준)
    - 날짜는 settings.TIME_ZONE(Asia/Seoul) 기준 하루(00:00 ~ 다음 날 00:00)로 자릅니다.
      DB 에는 UTC 로 저장되므로, "한국 날짜"로 자르지 않으면 오전 9시 이전 검사가 전날로 잡혀요.
    - 같은 날짜로 다시 부르면 새로 만들지 않고 덮어씁니다.
      → 하루에 몇 번을 다시 실행해도 결과가 같습니다.
    - 검사 2건이 동시에 끝나도 한 건씩 차례로 계산합니다. (그 날짜 줄을 잠근 뒤에 셈)
      → 먼저 센 옛 숫자가 나중에 저장되어 건수가 줄어드는 일을 막습니다.
    """

    # 1️⃣ 한국 시간 기준 하루의 시작과 끝 (시작 ≤ recorded_at < 끝) — 기간 계산은 to_kst_range 하나로
    start, end = to_kst_range(target_date, target_date)

    # 2️⃣ 그 날짜 줄을 잠그기 (없으면 0건으로 만들기) → 다른 Worker 는 여기서 기다림
    mart, _ = InspectionMart.objects.select_for_update().get_or_create(date=target_date)

    # 3️⃣ 그날의 추론 결과를 판정별로 한 번에 세기 (SQL 의 COUNT ... FILTER / CASE WHEN)
    counts = InferenceEvent.objects.filter(
        recorded_at__gte=start,
        recorded_at__lt=end,
    ).aggregate(
        ok=Count("id", filter=Q(decision=InferenceEvent.Decision.OK)),
        ng=Count("id", filter=Q(decision=InferenceEvent.Decision.NG)),
        unknown=Count("id", filter=Q(decision=InferenceEvent.Decision.UNKNOWN)),
        total=Count("id"),
    )

    # 4️⃣ 마트에 저장 (덮어쓰기)
    mart.ok_count = counts["ok"]
    mart.ng_count = counts["ng"]
    mart.unknown_count = counts["unknown"]
    mart.total_count = counts["total"]
    mart.save(update_fields=["ok_count", "ng_count", "unknown_count", "total_count"])
    return mart


def mart_build_today() -> InspectionMart:
    """오늘(한국 시간) 마트 만들기 — 관리자 버튼이나 스케줄러에서 부르기 편하게"""
    return mart_build_daily(timezone.localdate())


def lakehouse_raw_create(event, device, object_uri, file_sha256, payload) -> LakehouseRaw:
    """
    [원본 보관] 추론 결과 1건 → 레이크하우스 원본 1줄
    - object_uri : 원본 이미지가 저장된 위치 (media 폴더 기준, 예: uploads/2026/12/04/abc.jpg)
                   웹 주소가 아님 — 화면에 보여줄 때는 로그인 확인 API(I4)를 거침
    - payload    : AI 서버 응답 JSON 그대로 (나중에 재처리 · 재학습 근거)
    """
    return LakehouseRaw.objects.create(
        inference=event,
        device=device,
        object_uri=object_uri,
        file_sha256=file_sha256,
        raw_payload=payload,
    )


def to_kst_range(date_from: date, date_to: date):
    """한국 날짜 기간 → (시작 00:00, 끝 다음 날 00:00). 시작 ≤ 시각 < 끝"""
    tz = timezone.get_current_timezone()
    start = datetime.combine(date_from, time.min, tzinfo=tz)
    end = datetime.combine(date_to, time.min, tzinfo=tz) + timedelta(days=1)
    return start, end


def to_percent(part, whole):
    """비율(%) 소수 둘째 자리. 분모가 0이면 None"""
    if not whole:
        return None
    return round(part / whole * 100, 2)


def stats_build_summary(date_from: date, date_to: date) -> dict:
    """
    [S1] 요약 숫자 카드
    - 요청 수 · 실패율 · 평균 처리 시간 : InspectionJob (요청 시각 기준)
    - 검사량(total_count) · OK · NG · UNKNOWN · 불량률 : InspectionMart (날짜 기준)
    - 검출 이물 수 : InspectionDefectMart (날짜 기준)
    - job_count 는 실패 · 대기 중인 요청까지 세고, total_count 는 결과가 나온 검사만 셈
    - mart_updated_at : 마지막으로 Gold 를 옮겨 담은 시각 (조회 기간과 상관없음)
    """
    start, end = to_kst_range(date_from, date_to)

    jobs = InspectionJob.objects.filter(requested_at__gte=start, requested_at__lt=end).aggregate(
        total=Count("id"),
        success=Count("id", filter=Q(status=InspectionJob.Status.SUCCESS)),
        failed=Count("id", filter=Q(status=InspectionJob.Status.FAILED)),
        avg_ms=Avg("duration_ms", filter=Q(status=InspectionJob.Status.SUCCESS)),
    )

    mart = InspectionMart.objects.filter(date__gte=date_from, date__lte=date_to).aggregate(
        ok=Sum("ok_count"),
        ng=Sum("ng_count"),
        unknown=Sum("unknown_count"),
        total=Sum("total_count"),
    )
    ok = mart["ok"] or 0
    ng = mart["ng"] or 0
    unknown = mart["unknown"] or 0

    detection_count = InspectionDefectMart.objects.filter(
        date__gte=date_from, date__lte=date_to,
    ).aggregate(total=Sum("detection_count"))["total"] or 0

    return {
        "date_from": date_from,
        "date_to": date_to,
        "job_count": jobs["total"],
        "success_count": jobs["success"],
        "failed_count": jobs["failed"],
        "total_count": mart["total"] or 0,
        "ok_count": ok,
        "ng_count": ng,
        "unknown_count": unknown,
        "defect_rate": to_percent(ng, ok + ng),
        "failure_rate": to_percent(jobs["failed"], jobs["success"] + jobs["failed"]),
        "detection_count": detection_count,
        "avg_duration_ms": round(jobs["avg_ms"], 1) if jobs["avg_ms"] is not None else None,
        "mart_updated_at": InspectionMart.objects.aggregate(last=Max("updated_at"))["last"],
    }


def stats_build_daily(date_from: date, date_to: date) -> dict:
    """
    [S2] 일별 OK / NG
    - 원본 : InspectionMart (날짜 1줄)
    - 검사가 없는 날도 0으로 채워서 날짜 순서대로 (그래프 막대가 빠지지 않게)
    """
    marts = {
        mart.date: mart
        for mart in InspectionMart.objects.filter(date__gte=date_from, date__lte=date_to)
    }

    days = []
    day = date_from
    while day <= date_to:
        mart = marts.get(day)
        days.append({
            "date": day,
            "ok_count": mart.ok_count if mart else 0,
            "ng_count": mart.ng_count if mart else 0,
            "unknown_count": mart.unknown_count if mart else 0,
            "total_count": mart.total_count if mart else 0,
        })
        day += timedelta(days=1)

    return {"date_from": date_from, "date_to": date_to, "days": days}


def stats_build_classes(date_from: date, date_to: date) -> dict:
    """
    [S3] 클래스별 검출 수
    - 원본 : InspectionDefectMart (날짜 + 이물 클래스 1줄)
    - detection_count : 이물 개수 / inspection_count : 그 이물이 1개 이상 나온 검사 수
    - 검출 수가 많은 순서. 한 번도 안 나온 클래스는 빠짐
    """
    # 검사 1건은 하루에만 속하므로 날짜별 검사 수를 그냥 더해도 겹치지 않음
    rows = (
        InspectionDefectMart.objects.filter(date__gte=date_from, date__lte=date_to)
        .values("class_id", "class_name")
        .annotate(detections=Sum("detection_count"), inspections=Sum("inspection_count"))
        .order_by("-detections", "class_id")
    )
    classes = [
        {
            "class_id": row["class_id"],
            "class_name": row["class_name"],
            "detection_count": row["detections"],
            "inspection_count": row["inspections"],
        }
        for row in rows
    ]

    return {"date_from": date_from, "date_to": date_to, "classes": classes}


# ─────────────────────────────────────────────
# 레이크하우스 자동 집계 (16-4)
# ─────────────────────────────────────────────

def lakehouse_call(name):
    """
    [관리 명령 1개 실행]
    - 성공하면 조용히 넘어가고, 실패하면 명령이 출력한 내용(PASS / FAIL 목록)을 로그에 남김
      → 10초마다 돌아도 로그가 수십 줄씩 쌓이지 않음
    """
    output = StringIO()
    try:
        call_command(name, stdout=output, no_color=True)
    except Exception:
        logger.error("event=lakehouse_failed command=%s output=%s", name, output.getvalue())
        raise


def lakehouse_export():
    """
    [Bronze 내보내기] 테이블 4개를 "같은 순간" 기준으로 읽기
    - 차례로 읽는 사이에 검사가 끝나면 테이블끼리 건수가 어긋날 수 있음
    - REPEATABLE READ : 처음 읽은 순간의 DB 모습을 끝까지 그대로 보여 줌 (사진을 찍어 두고 보는 것과 같음)
    """
    is_outermost = not connection.in_atomic_block
    with transaction.atomic():
        # 트랜잭션의 첫 쿼리일 때만 바꿀 수 있어서, 이미 트랜잭션 안이면(TestCase) 건너뜀
        if is_outermost:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        lakehouse_call("export_bronze")


def mart_build_from_gold():
    """
    [Gold → 통계 테이블] Gold 파일 2개를 대시보드가 읽는 테이블에 옮겨 담기
    - mart_daily.parquet  → InspectionMart        (날짜 1줄, 같은 날짜는 덮어쓰기)
    - mart_defect.parquet → InspectionDefectMart  (모두 지우고 새로 넣기)
    - Gold 에 없는 날짜의 옛 줄은 지움 → 테이블이 항상 Gold 와 똑같음
    - 트랜잭션이라 옮기는 도중 화면을 열어도 옛 숫자 또는 새 숫자만 보임 (반쪽 숫자는 안 보임)
    """
    gold_dir = settings.BASE_DIR / "lakehouse" / "gold"
    daily = pd.read_parquet(gold_dir / "mart_daily.parquet")
    defect = pd.read_parquet(gold_dir / "mart_defect.parquet")
    now = timezone.now()

    # parquet 의 숫자는 numpy 자료형이라 int() 로 바꿔서 DB 에 넣음
    marts = [
        InspectionMart(
            date=date.fromisoformat(row.date),
            ok_count=int(row.ok_count),
            ng_count=int(row.ng_count),
            unknown_count=int(row.unknown_count),
            total_count=int(row.total_count),
            updated_at=now,
        )
        for row in daily.itertuples(index=False)
    ]
    defect_marts = [
        InspectionDefectMart(
            date=date.fromisoformat(row.date),
            class_id=int(row.class_id),
            class_name=row.class_name,
            detection_count=int(row.detection_count),
            inspection_count=int(row.inspection_count),
        )
        for row in defect.itertuples(index=False)
    ]

    with transaction.atomic():
        InspectionMart.objects.exclude(date__in=[mart.date for mart in marts]).delete()
        InspectionMart.objects.bulk_create(
            marts,
            update_conflicts=True,          # 같은 날짜가 있으면 새로 넣지 않고 값만 바꿈
            unique_fields=["date"],
            update_fields=["ok_count", "ng_count", "unknown_count", "total_count", "updated_at"],
        )
        InspectionDefectMart.objects.all().delete()
        InspectionDefectMart.objects.bulk_create(defect_marts)


def lakehouse_run() -> bool:
    """
    [레이크하우스 전체 실행] Bronze → Silver → Gold → 통계 테이블을 순서대로
    - 앞의 실행이 아직 안 끝났으면 이번에는 건너뜀 (False)
    - 중간에 하나라도 실패하면 거기서 멈추고 예외를 올림
    """
    # 1️⃣ 잠금 잡기 (기다리지 않고, 못 잡으면 바로 False)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [LAKEHOUSE_LOCK_KEY])
        locked = cursor.fetchone()[0]
    if not locked:
        logger.info("event=lakehouse_skipped reason=already_running")
        return False

    # 2️⃣ 순서대로 실행
    try:
        lakehouse_export()
        lakehouse_call("build_silver")
        lakehouse_call("validate_silver")
        lakehouse_call("build_mart_daily")
        lakehouse_call("build_mart_defect")
        # 검증에 실패하면 통계 테이블도 되돌림 → 화면에는 마지막 정상 숫자가 남음
        with transaction.atomic():
            mart_build_from_gold()
            lakehouse_call("validate_marts")
        logger.info("event=lakehouse_done")
        return True
    finally:
        # 3️⃣ 성공해도 실패해도 잠금 풀기
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [LAKEHOUSE_LOCK_KEY])
