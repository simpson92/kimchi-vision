from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from dashboard.mart_utils import load_operational_data


class Command(BaseCommand):
    help = "Build defect type statistics"

    def handle(self, *args, **options):
        lakehouse_dir = settings.BASE_DIR / "lakehouse"
        silver_dir = lakehouse_dir / "silver"
        gold_dir = lakehouse_dir / "gold"

        gold_dir.mkdir(parents=True, exist_ok=True)

        # 1. 실제 검사 데이터 읽기
        events, detections = load_operational_data(
            silver_dir
        )

        # 2. 검사 날짜 추출
        events["date"] = (
            events["recorded_at"]
            .dt.strftime("%Y-%m-%d")
        )

        # 3. 검출 데이터와 검사 날짜 결합
        event_dates = events[["id", "date"]].rename(
            columns={"id": "inference_id"}
        )

        merged = detections.merge(
            event_dates,
            on="inference_id",
            how="left",
            validate="many_to_one",
        )

        # 4. 참조 데이터 검증
        if merged[
            ["date", "class_id", "class_name"]
        ].isna().any().any():
            raise CommandError(
                "Missing event date or defect class."
            )

        # 5. 날짜 및 결함 유형별 집계
        defect = merged.groupby(
            ["date", "class_id", "class_name"],
            as_index=False,
        ).agg(
            detection_count=("id", "count"),
            # 그 이물이 1개 이상 나온 검사 수 (한 사진에 3개 있어도 1)
            inspection_count=("inference_id", "nunique"),
        )

        defect = defect.sort_values(
            ["date", "class_id", "class_name"]
        )

        # 6. Gold Layer 저장
        target_path = gold_dir / "mart_defect.parquet"

        defect.to_parquet(
            target_path,
            engine="pyarrow",
            index=False,
        )

        self.stdout.write(
            defect.to_string(index=False)
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Defect Mart: {len(defect)} records generated"
            )
        )