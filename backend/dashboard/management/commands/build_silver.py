import json

import pandas as pd

from django.conf import settings
from django.core.management.base import BaseCommand

from inspections.models import (
    InspectionJob,
    InferenceEvent,
    DetectionResult,
)
from dashboard.models import LakehouseRaw


class Command(BaseCommand):
    help = "Transform Bronze JSONL files into Silver Parquet files"

    def handle(self, *args, **options):
        lakehouse_dir = settings.BASE_DIR / "lakehouse"
        bronze_dir = lakehouse_dir / "bronze"
        silver_dir = lakehouse_dir / "silver"

        silver_dir.mkdir(parents=True, exist_ok=True)

        datasets = {
            "inspection_jobs": InspectionJob,
            "inference_events": InferenceEvent,
            "detection_results": DetectionResult,
            "lakehouse_raw": LakehouseRaw,
        }

        for name, model in datasets.items():
            source_path = bronze_dir / f"{name}.jsonl"
            target_path = silver_dir / f"{name}.parquet"

            # 빈 데이터에도 모델의 컬럼 구조 유지
            if source_path.stat().st_size == 0:
                df = pd.DataFrame(
                    columns=[
                        field.attname
                        for field in model._meta.concrete_fields
                    ]
                )
            else:
                df = pd.read_json(
                    source_path,
                    lines=True,
                    convert_dates=False,
                    dtype=False,
                )
                # 같은 번호가 여러 줄이면 마지막 줄만 사용
                df = (
                    df.drop_duplicates(subset="id", keep="last")
                    .sort_values("id")
                    .reset_index(drop=True)
                )

            # 정수형 ID 자료형 통일
            for column in df.columns:
                if column == "id" or (
                    column.endswith("_id")
                    and column != "event_id"
                ):
                    df[column] = df[column].astype("Int64")

            # 외부 식별자는 문자열로 유지
            if "event_id" in df.columns:
                df["event_id"] = df["event_id"].astype("string")

            # 날짜 및 시간대 통일
            for column in [
                "requested_at",
                "started_at",
                "recorded_at",
                "ingested_at",
            ]:
                if column in df.columns:
                    df[column] = pd.to_datetime(
                        df[column],
                        utc=True,
                        errors="raise",
                    ).dt.tz_convert("Asia/Seoul")

            # 정수형 수치 자료형 통일
            for column in [
                "duration_ms",
                "detection_count",
            ]:
                if column in df.columns:
                    df[column] = pd.to_numeric(
                        df[column],
                        errors="raise",
                    ).astype("Int64")

            # 실수형 수치 자료형 통일
            for column in [
                "confidence",
                "x1",
                "y1",
                "x2",
                "y2",
            ]:
                if column in df.columns:
                    df[column] = pd.to_numeric(
                        df[column],
                        errors="raise",
                    ).astype("Float64")

            # 중첩 JSON 데이터를 문자열로 보존
            if "raw_payload" in df.columns:
                df["raw_payload"] = df["raw_payload"].apply(
                    lambda value: json.dumps(
                        value,
                        ensure_ascii=False,
                    )
                ).astype("string")

            df.to_parquet(
                target_path,
                engine="pyarrow",
                index=False,
            )

            self.stdout.write(
                self.style.SUCCESS(
                    f"{name}: {len(df)} records transformed"
                )
            )

        self.stdout.write(
            self.style.SUCCESS("Silver build completed.")
        )