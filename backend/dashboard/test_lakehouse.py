import shutil
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from django.conf import settings
from django.core.management import call_command, CommandError
from django.db import connection, connections
from django.test import TestCase, TransactionTestCase

from inspections.models import (
    AIModel,
    Device,
    DetectionResult,
    InferenceEvent,
    InspectionJob,
)

from .models import InspectionDefectMart, InspectionMart, LakehouseRaw
from .services import LAKEHOUSE_LOCK_KEY, lakehouse_run, mart_build_daily
from .tasks import lakehouse_run_task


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

    def test_한_번에_실행하면_Gold_까지_만들어진다(self):
        self.make_event("NG", boxes=2)

        lakehouse_run_task()

        self.assertEqual(self.read_daily()["total_count"].sum(), 1)
        self.assertEqual(self.read_defect()["detection_count"].sum(), 2)

    def read_bronze(self, name="inspection_jobs"):
        path = self.lakehouse_dir / "bronze" / f"{name}.jsonl"
        return path, path.read_text(encoding="utf-8").splitlines()

    def test_Bronze_는_새_기록만_뒤에_추가한다(self):
        self.make_event("NG", boxes=2)
        self.run_pipeline()
        _, before = self.read_bronze()

        self.make_event("OK")
        self.run_pipeline()
        _, after = self.read_bronze()

        self.assertEqual(after[:1], before)          # 옛 줄은 그대로
        self.assertEqual(len(after), 2)
        self.assertEqual(len(self.read_bronze("detection_results")[1]), 2)

    def test_끝나지_않은_검사는_끝난_뒤에_추가한다(self):
        job = InspectionJob.objects.create(img_path="uploads/a.jpg", status="RUNNING")
        self.make_event("OK")                        # 번호가 더 큰 검사가 먼저 끝남
        self.run_command("export_bronze")
        self.assertEqual(len(self.read_bronze()[1]), 1)

        InspectionJob.objects.filter(pk=job.pk).update(status="FAILED")
        self.run_command("export_bronze")
        self.assertEqual(len(self.read_bronze()[1]), 2)

    def test_옛_파일에_실행_중으로_적힌_검사는_끝난_내용으로_바뀐다(self):
        self.make_event("OK")
        self.run_command("export_bronze")
        path, lines = self.read_bronze()
        path.write_text(lines[0].replace("SUCCESS", "RUNNING") + "\n", encoding="utf-8")

        self.run_pipeline()

        self.assertEqual(len(self.read_bronze()[1]), 2)
        jobs = pd.read_parquet(self.lakehouse_dir / "silver" / "inspection_jobs.parquet")
        self.assertEqual(jobs["status"].tolist(), ["SUCCESS"])

    def test_마지막_줄이_잘렸으면_그_줄만_다시_추가한다(self):
        self.make_event("OK")
        self.make_event("NG", boxes=1)
        self.run_command("export_bronze")
        path, lines = self.read_bronze()
        path.write_text(lines[0] + "\n" + lines[1][:20], encoding="utf-8")

        self.run_pipeline()

        self.assertEqual(self.read_bronze()[1], lines)

    def test_다른_DB의_Bronze_파일이면_멈춘다(self):
        event = self.make_event("OK")
        self.run_command("export_bronze")
        InferenceEvent.objects.filter(pk=event.pk).update(event_id="evt_other_db")

        with self.assertRaises(CommandError):
            self.run_command("export_bronze")

    def test_Beat_시간표의_작업_이름이_실제_작업과_같다(self):
        """이름이 틀리면 Worker 가 unregistered task 로 버려서 집계가 조용히 멈춤"""
        self.assertEqual(settings.CELERY_BEAT_SCHEDULE["lakehouse-run"]["task"], lakehouse_run_task.name)

    def test_두_번_실행해도_건수가_늘지_않는다(self):
        self.make_event("NG", boxes=2)

        self.assertTrue(lakehouse_run())
        self.assertTrue(lakehouse_run())

        self.assertEqual(self.read_daily()["total_count"].sum(), 1)
        self.assertEqual(self.read_defect()["detection_count"].sum(), 2)

    def test_중간에_실패하면_로그를_남기고_잠금을_푼다(self):
        event = self.make_event("OK")
        InferenceEvent.objects.filter(pk=event.pk).update(detection_count=9)   # 실제 박스 수와 다르게

        with self.assertLogs("dashboard.services", "ERROR") as logs:
            with self.assertRaises(CommandError):
                lakehouse_run()
        self.assertIn("FAIL: V12", logs.output[0])

        # 잠금이 풀려 있어서, 고친 뒤 다시 실행하면 성공
        # (Bronze 는 적힌 줄을 고치지 않으므로, 잘못된 원본을 고쳤으면 파일을 비우고 다시 만듦)
        InferenceEvent.objects.filter(pk=event.pk).update(detection_count=0)
        shutil.rmtree(self.lakehouse_dir)
        self.assertTrue(lakehouse_run())

    def test_Gold_숫자가_통계_테이블에_그대로_들어간다(self):
        self.make_event("NG", boxes=2)
        self.make_event("NG", boxes=1)
        self.make_event("OK")
        InspectionMart.objects.all().delete()                       # 검사 직후 갱신 없이도 채워지는지
        InspectionMart.objects.create(date=date(2026, 1, 1), ok_count=5, total_count=5)   # Gold 에 없는 옛 줄

        lakehouse_run()

        mart = InspectionMart.objects.get()                         # 옛 줄은 지워지고 1줄만
        self.assertEqual((mart.date, mart.ok_count, mart.ng_count, mart.total_count), (self.target_date, 1, 2, 3))
        self.assertIsNotNone(mart.updated_at)
        defect = InspectionDefectMart.objects.get()
        self.assertEqual((defect.class_name, defect.detection_count, defect.inspection_count), ("insect", 3, 2))

    def test_검증에_실패하면_통계_테이블은_옛_숫자_그대로(self):
        self.make_event("OK")
        lakehouse_run()
        self.make_event("NG", boxes=1)
        InspectionMart.objects.update(ok_count=1, ng_count=0, total_count=1)

        def fail_validate(name, **kwargs):
            if name == "validate_marts":
                raise CommandError("Data Mart validation failed.")
            return call_command(name, **kwargs)

        with patch("dashboard.services.call_command", side_effect=fail_validate):
            with self.assertRaises(CommandError):
                lakehouse_run()

        self.assertEqual(InspectionMart.objects.get().total_count, 1)
        self.assertFalse(InspectionDefectMart.objects.exists())


class LakehouseRunTests(TransactionTestCase):
    """잠금 · 읽는 시점 고정 확인 (진짜 트랜잭션이 필요해서 TransactionTestCase)"""

    def setUp(self):
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.base_dir = Path(temp_dir.name)
        override = self.settings(BASE_DIR=self.base_dir)
        override.enable()
        self.addCleanup(override.disable)

    def test_이미_실행_중이면_건너뛴다(self):
        other = connections.create_connection("default")   # 다른 Worker 역할
        self.addCleanup(other.close)
        with other.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [LAKEHOUSE_LOCK_KEY])

        self.assertFalse(lakehouse_run())
        self.assertFalse((settings.BASE_DIR / "lakehouse").exists())

    def test_내보내는_동안_시작_시점의_DB만_읽는다(self):
        levels = []

        def check_level(name):
            if name == "export_bronze":
                with connection.cursor() as cursor:
                    cursor.execute("SHOW transaction_isolation")
                    levels.append(cursor.fetchone()[0])

        with (
            patch("dashboard.services.lakehouse_call", side_effect=check_level),
            patch("dashboard.services.mart_build_from_gold"),
        ):
            self.assertTrue(lakehouse_run())
        self.assertEqual(levels, ["repeatable read"])
