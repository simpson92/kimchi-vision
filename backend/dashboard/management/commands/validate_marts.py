import pandas as pd

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from dashboard.mart_utils import load_operational_data
from dashboard.models import InspectionMart


class Command(BaseCommand):
    help = "Validate Gold Data Mart statistics"

    def handle(self, *args, **options):
        lakehouse_dir = settings.BASE_DIR / "lakehouse"
        silver_dir = lakehouse_dir / "silver"
        gold_dir = lakehouse_dir / "gold"

        events, detections = load_operational_data(
            silver_dir
        )

        daily = pd.read_parquet(
            gold_dir / "mart_daily.parquet"
        )

        defect = pd.read_parquet(
            gold_dir / "mart_defect.parquet"
        )

        # 일별 검출 건수 비교
        daily_counts = (
            daily.set_index("date")["detection_count"]
            .sort_index()
        )

        defect_counts = (
            defect.groupby("date")["detection_count"]
            .sum()
        )

        checks = {
            "V01 Total inspection count": (
                daily["total_count"].sum() == len(events)
            ),

            "V02 Decision count consistency": (
                daily["total_count"] ==
                daily["ok_count"] +
                daily["ng_count"] +
                daily["unknown_count"]
            ).all(),

            "V03 OK count": (
                daily["ok_count"].sum() ==
                (events["decision"] == "OK").sum()
            ),

            "V04 NG count": (
                daily["ng_count"].sum() ==
                (events["decision"] == "NG").sum()
            ),

            "V05 UNKNOWN count": (
                daily["unknown_count"].sum() ==
                (events["decision"] == "UNKNOWN").sum()
            ),

            "V06 Daily detection count": (
                daily["detection_count"].sum() ==
                len(detections)
            ),

            "V07 Defect detection count": (
                defect["detection_count"].sum() ==
                len(detections)
            ),

            "V08 Cross-mart daily consistency": (
                defect_counts.index.isin(
                    daily_counts.index
                ).all()
                and (
                    daily_counts ==
                    defect_counts.reindex(
                        daily_counts.index,
                        fill_value=0,
                    )
                ).all()
            ),

            "V09 Daily Mart unique key": (
                daily["date"].is_unique
            ),

            "V10 Defect Mart unique key": (
                not defect.duplicated(
                    subset=[
                        "date",
                        "class_id",
                        "class_name",
                    ]
                ).any()
            ),
        }

        # V11. Silver 기준 날짜별 판정 집계 비교
        events["date"] = (
            events["recorded_at"]
            .dt.strftime("%Y-%m-%d")
        )

        expected_daily = {}

        for date, group in events.groupby("date"):
            expected_daily[date] = (
                len(group),
                int((group["decision"] == "OK").sum()),
                int((group["decision"] == "NG").sum()),
                int((group["decision"] == "UNKNOWN").sum()),
            )

        actual_daily = {
            row.date: (
                row.total_count,
                row.ok_count,
                row.ng_count,
                row.unknown_count,
            )
            for row in daily.itertuples(index=False)
        }

        checks["V11 Daily values consistency"] = (
            expected_daily == actual_daily
        )

        # V12. Silver 기준 날짜별 클래스 집계 비교
        event_dates = events.set_index("id")["date"]

        detections["date"] = (
            detections["inference_id"].map(event_dates)
        )

        expected_defect = (
            detections.groupby(
                ["date", "class_id", "class_name"]
            ).size().to_dict()
        )

        actual_defect = {
            (row.date, row.class_id, row.class_name):
                row.detection_count
            for row in defect.itertuples(index=False)
        }

        checks["V12 Defect values consistency"] = (
            expected_defect == actual_defect
        )

        # V13. 기존 DB InspectionMart와 비교
        db_daily = {
            row.date.isoformat(): (
                row.total_count,
                row.ok_count,
                row.ng_count,
                row.unknown_count,
            )
            for row in InspectionMart.objects.all()
            if row.total_count > 0
        }

        checks["V13 DB InspectionMart consistency"] = (
            db_daily == actual_daily
        )

        passed = 0

        for name, result in checks.items():
            if result:
                self.stdout.write(
                    self.style.SUCCESS(f"PASS: {name}")
                )
                passed += 1
            else:
                self.stdout.write(
                    self.style.ERROR(f"FAIL: {name}")
                )

        self.stdout.write(
            f"Validation: {passed}/{len(checks)} passed"
        )

        if passed != len(checks):
            raise CommandError("Data Mart validation failed.")

        self.stdout.write(
            self.style.SUCCESS(
                "Data Mart validation completed."
            )
        )