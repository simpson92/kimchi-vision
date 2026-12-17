from datetime import date, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

import pandas as pd

from django.core.management import call_command, CommandError
from django.test import TestCase

from inspections.models import (
    AIModel,
    Device,
    DetectionResult,
    InferenceEvent,
    InspectionJob,
)

from .models import InspectionMart, LakehouseRaw
from .services import mart_build_daily


KST = ZoneInfo("Asia/Seoul")


class LakehouseTests(TestCase):
    """Lakehouse 관리 명령어 및 데이터 무결성 테스트"""

    def setUp(self):
        # 실제 Lakehouse 산출물과 분리된 임시 경로
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)

        self.base_dir = Path(temp_dir.name)
        self.lakehouse_dir = self.base_dir / "lakehouse"

        settings_override = self.settings(
            BASE_DIR=self.base_dir
        )
        settings_override.enable()
        self.addCleanup(settings_override.disable)

        self.model = AIModel.objects.create(
            name="kimchi-yolo11",
            version="exp001",
            weights_path="w.pt",
            imgsz=1280,
            conf_threshold=0.25,
        )

        self.device = Device.objects.create(
            name="test-device",
            device_type="upload",
        )

        self.target_date = date(2026, 12, 17)

    def make_event(self, decision, boxes=0):
        """테스트용 검사 및 추론 결과 생성"""

        when = datetime(
            2026, 12, 17, 8, 30, tzinfo=KST
        )

        job = InspectionJob.objects.create(
            img_path="uploads/test.jpg",
            status="SUCCESS",
            ai_model=self.model,
        )

        event = InferenceEvent.objects.create(
            job=job,
            ai_model=self.model,
            device=self.device,
            decision=decision,
            file_name="test.jpg",
            detection_count=boxes,
            recorded_at=when,
        )

        for _ in range(boxes):
            DetectionResult.objects.create(
                inference=event,
                class_id=3,
                class_name="insect",
                x1=1,
                y1=2,
                x2=3,
                y2=4,
                confidence=0.9,
            )

        LakehouseRaw.objects.create(
            inference=event,
            device=self.device,
            object_uri="uploads/test.jpg",
            file_sha256="a" * 64,
            raw_payload={"decision": decision},
        )

        mart_build_daily(self.target_date)

        return event

    def run_command(self, name):
        """명령어 실행 및 출력 반환"""

        output = StringIO()
        call_command(name, stdout=output)
        return output.getvalue()

    def run_pipeline(self):
        """Lakehouse 전체 파이프라인 실행"""

        commands = [
            "export_bronze",
            "build_silver",
            "validate_silver",
            "build_mart_daily",
            "build_mart_defect",
            "validate_marts",
        ]

        return {
            name: self.run_command(name)
            for name in commands
        }

    def read_daily(self):
        return pd.read_parquet(
            self.lakehouse_dir
            / "gold"
            / "mart_daily.parquet"
        )

    def read_defect(self):
        return pd.read_parquet(
            self.lakehouse_dir
            / "gold"
            / "mart_defect.parquet"
        )

    def test_전체_파이프라인_및_판정별_집계(self):
        self.make_event("OK")
        self.make_event("NG", boxes=2)
        self.make_event("UNKNOWN")

        InspectionJob.objects.create(
            img_path="failed.jpg",
            status="FAILED",
        )

        outputs = self.run_pipeline()

        self.assertIn(
            "18/18 passed",
            outputs["validate_silver"],
        )

        self.assertIn(
            "13/13 passed",
            outputs["validate_marts"],
        )

        daily = self.read_daily()
        defect = self.read_defect()

        self.assertEqual(len(daily), 1)

        row = daily.iloc[0]

        self.assertEqual(row["date"], "2026-12-17")
        self.assertEqual(row["total_count"], 3)
        self.assertEqual(row["ok_count"], 1)
        self.assertEqual(row["ng_count"], 1)
        self.assertEqual(row["unknown_count"], 1)
        self.assertEqual(row["detection_count"], 2)

        self.assertEqual(len(defect), 1)
        self.assertEqual(
            defect.iloc[0]["class_name"],
            "insect",
        )
        self.assertEqual(
            defect.iloc[0]["detection_count"],
            2,
        )

    def test_빈_데이터에서도_정상_실행(self):
        outputs = self.run_pipeline()

        self.assertIn(
            "18/18 passed",
            outputs["validate_silver"],
        )

        self.assertIn(
            "13/13 passed",
            outputs["validate_marts"],
        )

        self.assertTrue(self.read_daily().empty)
        self.assertTrue(self.read_defect().empty)

    def test_OK_검사는_검출_건수가_0이다(self):
        self.make_event("OK")

        self.run_pipeline()

        daily = self.read_daily()

        self.assertEqual(len(daily), 1)
        self.assertEqual(daily.iloc[0]["ok_count"], 1)
        self.assertEqual(
            daily.iloc[0]["detection_count"],
            0,
        )
        self.assertTrue(self.read_defect().empty)

    def test_비정상_신뢰도는_Silver_검증에_실패한다(self):
        self.make_event("NG", boxes=1)

        self.run_command("export_bronze")
        self.run_command("build_silver")

        path = (
            self.lakehouse_dir
            / "silver"
            / "detection_results.parquet"
        )

        detections = pd.read_parquet(path)
        detections.loc[0, "confidence"] = 1.5
        detections.to_parquet(path, index=False)

        with self.assertRaisesMessage(
            CommandError,
            "Silver validation failed.",
        ):
            self.run_command("validate_silver")

    def test_반복_실행해도_중복_집계되지_않는다(self):
        self.make_event("NG", boxes=2)

        self.run_pipeline()

        first_daily = self.read_daily()
        first_defect = self.read_defect()

        self.run_pipeline()

        pd.testing.assert_frame_equal(
            first_daily,
            self.read_daily(),
        )

        pd.testing.assert_frame_equal(
            first_defect,
            self.read_defect(),
        )

    def test_DB_마트가_다르면_Gold_검증에_실패한다(self):
        self.make_event("NG", boxes=1)

        self.run_pipeline()

        InspectionMart.objects.filter(
            date=self.target_date
        ).update(
            ng_count=2,
            total_count=2,
        )

        with self.assertRaisesMessage(
            CommandError,
            "Data Mart validation failed.",
        ):
            self.run_command("validate_marts")