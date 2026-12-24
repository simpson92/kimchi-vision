"""
dashboard 테스트 : 일별 마트 집계 · 마트 제약조건

실행 : python manage.py test dashboard
"""

import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from inspections.models import AIModel, DetectionResult, InferenceEvent, InspectionJob

from .models import InspectionMart
from .services import mart_build_daily

KST = ZoneInfo("Asia/Seoul")


class MartBuildDailyTests(TestCase):
    def setUp(self):
        self.model = AIModel.objects.create(
            name="kimchi-yolo11", version="exp001", weights_path="w.pt", imgsz=1280, conf_threshold=0.25
        )

    def make_event(self, decision, when):
        """추론 결과 1건 만들기 (마트의 원본)"""
        job = InspectionJob.objects.create(img_path="uploads/x.jpg", status="SUCCESS")
        return InferenceEvent.objects.create(
            job=job, ai_model=self.model, decision=decision,
            file_name="x.jpg", detection_count=0, recorded_at=when,
        )

    def test_한국_날짜_기준으로_판정별_건수를_센다(self):
        self.make_event("NG", datetime(2026, 12, 4, 14, 0, tzinfo=KST))
        self.make_event("OK", datetime(2026, 12, 4, 15, 0, tzinfo=KST))
        # 한국 08:30 = UTC 전날 23:30 → 그래도 12/04 로 세어야 함
        self.make_event("UNKNOWN", datetime(2026, 12, 4, 8, 30, tzinfo=KST))
        # 다른 날짜는 섞이면 안 됨
        self.make_event("OK", datetime(2026, 12, 3, 23, 59, tzinfo=KST))

        mart = mart_build_daily(date(2026, 12, 4))

        self.assertEqual(
            (mart.ok_count, mart.ng_count, mart.unknown_count, mart.total_count),
            (1, 1, 1, 3),
        )

    def test_다시_실행하면_새로_만들지_않고_덮어쓴다(self):
        self.make_event("OK", datetime(2026, 12, 4, 10, 0, tzinfo=KST))
        mart_build_daily(date(2026, 12, 4))
        self.make_event("NG", datetime(2026, 12, 4, 11, 0, tzinfo=KST))
        mart = mart_build_daily(date(2026, 12, 4))

        self.assertEqual(InspectionMart.objects.filter(date=date(2026, 12, 4)).count(), 1)
        self.assertEqual(mart.total_count, 2)

    def test_결과가_없는_날은_0건(self):
        mart = mart_build_daily(date(2026, 1, 1))
        self.assertEqual(mart.total_count, 0)

    def test_합계가_안_맞으면_DB가_막는다(self):
        with self.assertRaises(IntegrityError):
            InspectionMart.objects.create(date=date(2026, 1, 2), ok_count=1, ng_count=1, unknown_count=1, total_count=5)


class MartBuildConcurrentTests(TransactionTestCase):
    """검사 2건이 동시에 끝나는 상황 (진짜 commit 이 필요해서 TransactionTestCase)"""

    def test_다른_Worker_가_저장_중이면_기다렸다가_최신_건수로_센다(self):
        day = date(2026, 12, 4)
        model = AIModel.objects.create(
            name="kimchi-yolo11", version="bundle02_B", weights_path="w.pt", imgsz=1280, conf_threshold=0.25
        )
        mart_build_daily(day)

        def build_in_thread():
            try:
                mart_build_daily(day)
            finally:
                connection.close()

        worker = threading.Thread(target=build_in_thread)
        with transaction.atomic():
            InspectionMart.objects.select_for_update().get(date=day)     # 다른 Worker 가 잡고 있는 상태
            worker.start()
            time.sleep(0.5)                                              # worker 가 잠금 앞에서 기다릴 시간
            job = InspectionJob.objects.create(img_path="uploads/x.jpg", status="SUCCESS")
            InferenceEvent.objects.create(
                job=job, ai_model=model, decision="OK",
                file_name="x.jpg", detection_count=0, recorded_at=datetime(2026, 12, 4, 10, 0, tzinfo=KST),
            )
        worker.join(timeout=10)

        self.assertFalse(worker.is_alive())
        self.assertEqual(InspectionMart.objects.get(date=day).total_count, 1)


class StatsSummaryApiTests(APITestCase):
    """[S1] 요약 숫자 카드 : 관리자만 · 숫자 계산 · 빈 기간 · 날짜 오류"""

    url = "/dashboard/api/summary/"

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)
        self.model = AIModel.objects.create(
            name="kimchi-yolo11", version="exp001", weights_path="w.pt", imgsz=1280, conf_threshold=0.25
        )

    def make_job(self, decision=None, boxes=0, duration_ms=100):
        if decision is None:
            return InspectionJob.objects.create(img_path="x.jpg", status="FAILED")
        job = InspectionJob.objects.create(img_path="x.jpg", status="SUCCESS", duration_ms=duration_ms)
        event = InferenceEvent.objects.create(
            job=job, ai_model=self.model, decision=decision, file_name="x.jpg", detection_count=boxes,
        )
        for _ in range(boxes):
            DetectionResult.objects.create(
                inference=event, class_id=3, class_name="insect", x1=1, y1=2, x2=3, y2=4, confidence=0.9
            )
        return job

    def test_로그인_안_하거나_일반_사용자면_403(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_숫자_계산(self):
        self.make_job("OK", duration_ms=100)
        self.make_job("NG", boxes=2, duration_ms=300)
        self.make_job(None)
        mart_build_daily(timezone.localdate())
        self.client.force_authenticate(self.admin)

        data = self.client.get(self.url).data

        self.assertEqual(data["job_count"], 3)
        self.assertEqual(data["success_count"], 2)
        self.assertEqual(data["failed_count"], 1)
        self.assertEqual(data["ok_count"], 1)
        self.assertEqual(data["ng_count"], 1)
        self.assertEqual(data["defect_rate"], 50.0)
        self.assertEqual(data["failure_rate"], 33.33)
        self.assertEqual(data["detection_count"], 2)
        self.assertEqual(data["avg_duration_ms"], 200.0)

    def test_검사가_없으면_0_이고_비율은_null(self):
        self.client.force_authenticate(self.admin)

        data = self.client.get(self.url).data

        self.assertEqual(data["job_count"], 0)
        self.assertIsNone(data["defect_rate"])
        self.assertIsNone(data["failure_rate"])
        self.assertIsNone(data["avg_duration_ms"])

    def test_기본_기간은_최근_7일(self):
        self.client.force_authenticate(self.admin)
        today = timezone.localdate()

        data = self.client.get(self.url).data

        self.assertEqual(data["date_to"], today)
        self.assertEqual(data["date_from"], today - timedelta(days=6))

    def test_날짜가_틀리면_400(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(self.url, {"date_from": "2026/12/01"}).status_code, 400)
        res = self.client.get(self.url, {"date_from": "2026-12-04", "date_to": "2026-12-01"})
        self.assertEqual(res.status_code, 400)


class StatsDailyApiTests(APITestCase):
    """[S2] 일별 OK / NG : 관리자만 · 빈 날은 0 · 날짜 순서"""

    url = "/dashboard/api/daily/"

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)

    def test_로그인_안_하거나_일반_사용자면_403(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_검사가_없는_날도_0으로_채워서_날짜순(self):
        InspectionMart.objects.create(date=date(2026, 12, 2), ok_count=3, ng_count=1, unknown_count=0, total_count=4)
        self.client.force_authenticate(self.admin)

        res = self.client.get(self.url, {"date_from": "2026-12-01", "date_to": "2026-12-03"})

        self.assertEqual(res.status_code, 200)
        days = res.data["days"]
        self.assertEqual([d["date"] for d in days], [date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)])
        self.assertEqual(days[0]["total_count"], 0)
        self.assertEqual(days[1]["ok_count"], 3)
        self.assertEqual(days[1]["ng_count"], 1)
        self.assertEqual(days[2]["total_count"], 0)

    def test_기본은_최근_7일_7줄(self):
        self.client.force_authenticate(self.admin)

        res = self.client.get(self.url)

        self.assertEqual(len(res.data["days"]), 7)
        self.assertEqual(res.data["days"][-1]["date"], timezone.localdate())

    def test_날짜가_틀리면_400(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(self.url, {"date_from": "2026-12-04", "date_to": "2026-12-01"})
        self.assertEqual(res.status_code, 400)


class StatsClassesApiTests(APITestCase):
    """[S3] 클래스별 검출 수 : 관리자만 · 검출 수 / 검사 수 · 많은 순서 · 기간 밖 제외"""

    url = "/dashboard/api/classes/"

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)
        self.model = AIModel.objects.create(
            name="kimchi-yolo11", version="exp001", weights_path="w.pt", imgsz=1280, conf_threshold=0.25
        )

    def make_event(self, boxes, when=None):
        """boxes : [(class_id, class_name), ...] 이물 1개당 1개"""
        job = InspectionJob.objects.create(img_path="x.jpg", status="SUCCESS")
        event = InferenceEvent.objects.create(
            job=job, ai_model=self.model, decision="NG", file_name="x.jpg",
            detection_count=len(boxes), recorded_at=when or timezone.now(),
        )
        for class_id, class_name in boxes:
            DetectionResult.objects.create(
                inference=event, class_id=class_id, class_name=class_name,
                x1=1, y1=2, x2=3, y2=4, confidence=0.9,
            )

    def test_로그인_안_하거나_일반_사용자면_403(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_검출_수와_검사_수_많은_순서(self):
        self.make_event([(3, "insect")] * 3)
        self.make_event([(3, "insect"), (0, "leaf_paper")])
        self.make_event([(0, "leaf_paper")])
        self.client.force_authenticate(self.admin)

        res = self.client.get(self.url)

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["classes"], [
            {"class_id": 3, "class_name": "insect", "detection_count": 4, "inspection_count": 2},
            {"class_id": 0, "class_name": "leaf_paper", "detection_count": 2, "inspection_count": 2},
        ])

    def test_기간_밖_검출은_빠진다(self):
        self.make_event([(3, "insect")], when=datetime(2026, 11, 1, 12, 0, tzinfo=KST))
        self.client.force_authenticate(self.admin)

        res = self.client.get(self.url, {"date_from": "2026-12-01", "date_to": "2026-12-03"})

        self.assertEqual(res.data["classes"], [])

    def test_날짜가_틀리면_400(self):
        self.client.force_authenticate(self.admin)
        res = self.client.get(self.url, {"date_from": "2026-12-04", "date_to": "2026-12-01"})
        self.assertEqual(res.status_code, 400)


class DashboardPageTests(TestCase):
    """화면 view 는 HTML 틀만 줌 — 관리자 확인은 dashboard.js 와 S1~S3 의 IsAdminUser 가 함"""

    def test_대시보드_화면은_로그인_없이_200(self):
        res = self.client.get("/dashboard/")
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "dashboard/dashboard.html")
        self.assertIn("csrftoken", res.cookies)
