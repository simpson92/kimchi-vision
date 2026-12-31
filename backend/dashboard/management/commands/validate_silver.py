import json
import math

import pandas as pd

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Validate Silver data integrity"

    def handle(self, *args, **options):
        lakehouse_dir = settings.BASE_DIR / "lakehouse"
        bronze_dir = lakehouse_dir / "bronze"
        silver_dir = lakehouse_dir / "silver"

        datasets = {
            "inspection_jobs": "id",
            "inference_events": "id",
            "detection_results": "id",
            "lakehouse_raw": "id",
        }

        frames = {}
        checks = {}

        for name, pk in datasets.items():
            df = pd.read_parquet(
                silver_dir / f"{name}.parquet"
            )
            frames[name] = df

            with (bronze_dir / f"{name}.jsonl").open(
                encoding="utf-8"
            ) as file:
                # Silver 는 중복을 뺀 결과라서 Bronze 도 번호 기준으로 셈
                bronze_count = len({
                    json.loads(line)["id"]
                    for line in file if line.strip()
                })

            checks[f"V01 {name} count"] = (
                len(df) == bronze_count
            )

            checks[f"V02 {name} primary key"] = (
                df[pk].notna().all()
                and df[pk].is_unique
            )

        jobs = frames["inspection_jobs"]
        events = frames["inference_events"]
        detections = frames["detection_results"]
        raw = frames["lakehouse_raw"]

        # 외래키 검증
        checks["V03 Event -> Job"] = (
            events["job_id"].isin(jobs["id"]).all()
        )

        checks["V04 Detection -> Event"] = (
            detections["inference_id"]
            .isin(events["id"]).all()
        )

        checks["V05 Raw -> Event"] = (
            raw["inference_id"].isin(events["id"]).all()
        )

        # 검사 상태와 결과 일관성
        success_ids = set(
            jobs.loc[
                jobs["status"] == "SUCCESS", "id"
            ]
        )

        checks["V06 Job status consistency"] = (
            jobs["status"].isin([
                "PENDING", "RUNNING",
                "SUCCESS", "FAILED",
            ]).all()
            and success_ids == set(events["job_id"])
            and set(events["id"]) == set(raw["inference_id"])
        )

        # 판정값 검증
        checks["V07 Decision"] = (
            events["decision"]
            .isin(["OK", "NG", "UNKNOWN"]).all()
        )

        # 신뢰도 검증
        checks["V08 Confidence"] = (
            detections["confidence"].notna().all()
            and detections["confidence"]
            .between(0, 1).all()
        )

        # Bounding Box 검증
        bbox = detections[["x1", "y1", "x2", "y2"]]

        checks["V09 Bounding Box"] = (
            bbox.notna().all().all()
            and all(
                math.isfinite(value)
                for row in bbox.itertuples(
                    index=False, name=None
                )
                for value in row
            )
            and (detections["x1"] >= 0).all()
            and (detections["y1"] >= 0).all()
            and (detections["x1"] < detections["x2"]).all()
            and (detections["y1"] < detections["y2"]).all()
        )

        # OneToOne 관계 검증
        checks["V10 OneToOne consistency"] = (
            events["job_id"].is_unique
            and raw["inference_id"].is_unique
        )

        # 외부 식별자 검증
        checks["V11 Event identifier"] = (
            events["event_id"].notna().all()
            and events["event_id"].str.strip().ne("").all()
            and events["event_id"].is_unique
        )

        # 추론 결과별 검출 개수 일치 여부
        detection_counts = detections.groupby(
            "inference_id"
        ).size()

        actual_counts = (
            events["id"]
            .map(detection_counts)
            .fillna(0)
            .astype("Int64")
        )

        checks["V12 Detection count consistency"] = (
            events["detection_count"].notna().all()
            and (events["detection_count"] == actual_counts).all()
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
            raise CommandError("Silver validation failed.")

        self.stdout.write(
            self.style.SUCCESS(
                "Silver validation completed."
            )
        )