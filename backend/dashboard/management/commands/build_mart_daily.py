from django.conf import settings
from django.core.management.base import BaseCommand

from dashboard.mart_utils import load_operational_data


class Command(BaseCommand):
    help = "Build daily inspection statistics"

    def handle(self, *args, **options):
        lakehouse_dir = settings.BASE_DIR / "lakehouse"
        silver_dir = lakehouse_dir / "silver"
        gold_dir = lakehouse_dir / "gold"

        gold_dir.mkdir(parents=True, exist_ok=True)

        # 1. 실제 검사 데이터 읽기
        events, detections = load_operational_data(
            silver_dir
        )

        # 2. 한국 시간 기준 검사 날짜 추출
        events["date"] = (
            events["recorded_at"]
            .dt.strftime("%Y-%m-%d")
        )

        # 3. 판정별 집계용 컬럼 생성
        events["ok_count"] = (
            events["decision"] == "OK"
        ).astype(int)

        events["ng_count"] = (
            events["decision"] == "NG"
        ).astype(int)

        events["unknown_count"] = (
            events["decision"] == "UNKNOWN"
        ).astype(int)

        # 4. 일별 검사 결과 집계
        daily = events.groupby(
            "date", as_index=False
        ).agg(
            total_count=("id", "count"),
            ok_count=("ok_count", "sum"),
            ng_count=("ng_count", "sum"),
            unknown_count=("unknown_count", "sum"),
        )

        # 5. 검출 데이터에 검사 날짜 연결
        event_dates = events[["id", "date"]].rename(
            columns={"id": "inference_id"}
        )

        detection_dates = detections.merge(
            event_dates,
            on="inference_id",
            how="inner",
            validate="many_to_one",
        )

        # 6. 일별 결함 검출 건수 집계
        daily_detections = (
            detection_dates.groupby(
                "date", as_index=False
            ).agg(
                detection_count=("id", "count")
            )
        )

        # 7. 두 집계 결과 결합
        daily = daily.merge(
            daily_detections,
            on="date",
            how="left",
            validate="one_to_one",
        )

        daily["detection_count"] = (
            daily["detection_count"]
            .fillna(0)
            .astype("int64")
        )

        daily = daily.sort_values("date")

        # 8. Gold Layer 저장
        target_path = gold_dir / "mart_daily.parquet"

        daily.to_parquet(
            target_path,
            engine="pyarrow",
            index=False,
        )

        self.stdout.write(
            daily.to_string(index=False)
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Daily Mart: {len(daily)} records generated"
            )
        )