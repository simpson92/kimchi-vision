"""
dashboard 테스트 : 일별 마트 집계 · 마트 제약조건

실행 : python manage.py test dashboard
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.db import IntegrityError
from django.test import TestCase

from inspections.models import AIModel, InferenceEvent, InspectionJob

from .models import InspectionMart
from .services import build_daily_mart

KST = ZoneInfo("Asia/Seoul")


class DailyMartTests(TestCase):
    def setUp(self):
        self.model = AIModel.objects.create(
            name="kimchi-yolo11", version="exp001", weights_path="w.pt", imgsz=1280, conf_threshold=0.25
        )

    def add_event(self, decision, when):
        """추론 결과 1건 만들기 (마트의 원본)"""
        job = InspectionJob.objects.create(img_path="uploads/x.jpg", status="SUCCESS")
        return InferenceEvent.objects.create(
            job=job, ai_model=self.model, decision=decision,
            file_name="x.jpg", detection_count=0, recorded_at=when,
        )

    def test_한국_날짜_기준으로_판정별_건수를_센다(self):
        self.add_event("NG", datetime(2026, 12, 4, 14, 0, tzinfo=KST))
        self.add_event("OK", datetime(2026, 12, 4, 15, 0, tzinfo=KST))
        # 한국 08:30 = UTC 전날 23:30 → 그래도 12/04 로 세어야 함
        self.add_event("UNKNOWN", datetime(2026, 12, 4, 8, 30, tzinfo=KST))
        # 다른 날짜는 섞이면 안 됨
        self.add_event("OK", datetime(2026, 12, 3, 23, 59, tzinfo=KST))

        mart = build_daily_mart(date(2026, 12, 4))

        self.assertEqual(
            (mart.ok_count, mart.ng_count, mart.unknown_count, mart.total_count),
            (1, 1, 1, 3),
        )

    def test_다시_실행하면_새로_만들지_않고_덮어쓴다(self):
        self.add_event("OK", datetime(2026, 12, 4, 10, 0, tzinfo=KST))
        build_daily_mart(date(2026, 12, 4))
        self.add_event("NG", datetime(2026, 12, 4, 11, 0, tzinfo=KST))
        mart = build_daily_mart(date(2026, 12, 4))

        self.assertEqual(InspectionMart.objects.filter(date=date(2026, 12, 4)).count(), 1)
        self.assertEqual(mart.total_count, 2)

    def test_결과가_없는_날은_0건(self):
        mart = build_daily_mart(date(2026, 1, 1))
        self.assertEqual(mart.total_count, 0)

    def test_합계가_안_맞으면_DB가_막는다(self):
        with self.assertRaises(IntegrityError):
            InspectionMart.objects.create(date=date(2026, 1, 2), ok_count=1, ng_count=1, unknown_count=1, total_count=5)
