from datetime import date, datetime, time, timedelta

from django.db.models import Count, Q
from django.utils import timezone

from inspections.models import InferenceEvent

from .models import InspectionMart, LakehouseRaw


def build_daily_mart(target_date: date) -> InspectionMart:
    """
    [마트 만들기] 하루치 추론 결과 → 검사 마트 1줄

    - 원본: InferenceEvent (recorded_at 기준)
    - 날짜는 settings.TIME_ZONE(Asia/Seoul) 기준 하루(00:00 ~ 다음 날 00:00)로 자릅니다.
      DB 에는 UTC 로 저장되므로, "한국 날짜"로 자르지 않으면 오전 9시 이전 검사가 전날로 잡혀요.
    - 같은 날짜로 다시 부르면 새로 만들지 않고 덮어씁니다. (update_or_create)
      → 하루에 몇 번을 다시 실행해도 결과가 같습니다.
    """

    # 1️⃣ 한국 시간 기준 하루의 시작과 끝 (시작 ≤ recorded_at < 끝)
    tz = timezone.get_current_timezone()
    start = datetime.combine(target_date, time.min, tzinfo=tz)
    end = start + timedelta(days=1)

    # 2️⃣ 그날의 추론 결과를 판정별로 한 번에 세기 (SQL 의 COUNT ... FILTER / CASE WHEN)
    counts = InferenceEvent.objects.filter(
        recorded_at__gte=start,
        recorded_at__lt=end,
    ).aggregate(
        ok=Count("id", filter=Q(decision=InferenceEvent.Decision.OK)),
        ng=Count("id", filter=Q(decision=InferenceEvent.Decision.NG)),
        unknown=Count("id", filter=Q(decision=InferenceEvent.Decision.UNKNOWN)),
        total=Count("id"),
    )

    # 3️⃣ 마트에 저장 (그 날짜 줄이 있으면 덮어쓰기, 없으면 새로 만들기)
    mart, _ = InspectionMart.objects.update_or_create(
        date=target_date,
        defaults={
            "ok_count": counts["ok"],
            "ng_count": counts["ng"],
            "unknown_count": counts["unknown"],
            "total_count": counts["total"],
        },
    )
    return mart


def build_today_mart() -> InspectionMart:
    """오늘(한국 시간) 마트 만들기 — 관리자 버튼이나 스케줄러에서 부르기 편하게"""
    return build_daily_mart(timezone.localdate())


def refresh_mart_for(recorded_at: datetime) -> InspectionMart:
    """
    [검사 직후 마트 갱신]
    - 추론 결과가 저장된 시각(recorded_at)의 한국 날짜 마트를 다시 계산
    - 집계 쿼리 1번이라 검사할 때마다 불러도 부담이 적음
    """
    return build_daily_mart(timezone.localdate(recorded_at))


def save_lakehouse_raw(event, device, object_uri, file_sha256, payload) -> LakehouseRaw:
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
