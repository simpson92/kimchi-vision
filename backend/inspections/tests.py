"""
inspections 테스트 : 모델 제약조건 · 삭제 규칙 · 추론 API(저장 흐름)

실행 : python manage.py test inspections
- AI 서버는 켜지 않습니다. ai_server_predict 를 가짜(mock)로 바꿔서 원하는 결과를 돌려주게 합니다.
- 업로드 이미지는 임시 폴더에 저장했다가 테스트가 끝나면 지웁니다. (진짜 media/ 를 더럽히지 않음)
"""

import io
from datetime import timedelta
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from prometheus_client import REGISTRY
from rest_framework.test import APITestCase

from ai_gateway.services import AIResponseError, AIServerError
from dashboard.models import InspectionMart, LakehouseRaw

from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob
from .services import inspection_run_queued

User = get_user_model()
TEMP_MEDIA = tempfile.mkdtemp()

# 가짜 AI 결과 (실제 AI 서버 응답 모양과 같음)
MODEL_INFO = {"name": "kimchi-yolo11", "version": "exp001", "weights_path": "w.pt", "imgsz": 1280, "conf_threshold": 0.25}
DEFECT_RESULT = {
    "is_defect": True,
    "detections": [
        {"class_id": 3, "label": "insect", "confidence": 0.91, "bbox": [10.0, 20.0, 50.0, 60.0]},
        {"class_id": 0, "label": "leaf", "confidence": 0.55, "bbox": [70.0, 80.0, 90.0, 99.0]},
    ],
    "confidence": 0.91,
    "model_name": "kimchi-yolo11-exp001",
    "model": MODEL_INFO,
    "inference_ms": 35.2,
}
CLEAN_RESULT = {**DEFECT_RESULT, "is_defect": False, "detections": [], "confidence": 0.0}


def make_image(name="kimchi.jpg"):
    """메모리에서 작은 JPEG 이미지 파일 만들기"""
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), "green").save(buffer, "JPEG")
    buffer.seek(0)
    buffer.name = name
    return buffer


# ─────────────────────────────────────────────
# 1. 모델 : DB 가 잘못된 값을 막는지
# ─────────────────────────────────────────────

class ModelConstraintTests(TestCase):
    def setUp(self):
        self.model = AIModel.objects.create(**{**MODEL_INFO, "conf_threshold": 0.25})
        self.job = InspectionJob.objects.create(img_path="uploads/a.jpg")

    def make_event(self, **kwargs):
        data = {"job": self.job, "ai_model": self.model, "decision": "OK", "file_name": "a.jpg", "detection_count": 0}
        return InferenceEvent.objects.create(**{**data, **kwargs})

    def test_같은_이름이라도_버전이_다르면_저장(self):
        AIModel.objects.create(**{**MODEL_INFO, "version": "exp002"})
        self.assertEqual(AIModel.objects.count(), 2)

    def test_같은_이름_같은_버전은_막힘(self):
        with self.assertRaises(IntegrityError):
            AIModel.objects.create(**MODEL_INFO)

    def test_확신도_기준점은_0에서_1(self):
        with self.assertRaises(IntegrityError):
            AIModel.objects.create(**{**MODEL_INFO, "version": "bad", "conf_threshold": 1.5})

    def test_요청_상태는_정해진_값만(self):
        with self.assertRaises(IntegrityError):
            InspectionJob.objects.create(img_path="x.jpg", status="DONE")

    def test_새_요청은_PENDING_으로_시작(self):
        self.assertEqual(self.job.status, InspectionJob.Status.PENDING)

    def test_요청_1건에_결과는_1건만(self):
        self.make_event()
        with self.assertRaises(IntegrityError):
            self.make_event()

    def test_판정은_OK_NG_UNKNOWN_만(self):
        with self.assertRaises(IntegrityError):
            self.make_event(decision="MAYBE")

    def test_event_id_는_자동으로_만들어짐(self):
        event = self.make_event()
        self.assertTrue(event.event_id.startswith("evt_"))


class ModelDeleteRuleTests(TestCase):
    """on_delete 규칙 : 회원 SET_NULL / 모델 · 장치 PROTECT / 요청 → 결과 CASCADE"""

    def setUp(self):
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.model = AIModel.objects.create(**MODEL_INFO)
        self.device = Device.objects.create(name="web-upload", device_type="upload")
        self.job = InspectionJob.objects.create(user=self.user, ai_model=self.model, img_path="a.jpg")
        self.event = InferenceEvent.objects.create(
            job=self.job, ai_model=self.model, device=self.device,
            decision="NG", file_name="a.jpg", detection_count=1,
        )
        DetectionResult.objects.create(
            inference=self.event, class_id=3, class_name="insect", x1=1, y1=2, x2=3, y2=4, confidence=0.9
        )

    def test_회원이_탈퇴해도_검사_기록은_남는다(self):
        self.user.delete()
        self.job.refresh_from_db()
        self.assertIsNone(self.job.user)

    def test_쓴_기록이_있는_AI_모델은_삭제_불가(self):
        with self.assertRaises(ProtectedError):
            self.model.delete()

    def test_쓴_기록이_있는_장치는_삭제_불가(self):
        with self.assertRaises(ProtectedError):
            self.device.delete()

    def test_요청을_지우면_결과와_박스도_같이_지워진다(self):
        self.job.delete()
        self.assertEqual(InferenceEvent.objects.count(), 0)
        self.assertEqual(DetectionResult.objects.count(), 0)


# ─────────────────────────────────────────────
# 2. 추론 API : 결과가 DB 에 제대로 저장되는지
# ─────────────────────────────────────────────

@override_settings(
    MEDIA_ROOT=TEMP_MEDIA,
    AI_MODEL_KEY="kimchi-yolo11-exp001",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
)
class InspectionRunApiTests(APITestCase):
    """
    [I1] 검사 접수 (비동기)
    - Redis · Worker 없이 테스트 : .delay() 를 "바로 실행"으로 바꿔 끼움
      → 요청 1번에 접수(202) + Worker 처리까지 끝나서 DB 결과를 바로 확인할 수 있음
    """

    url = "/inspections/api/jobs/"

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)   # 테스트용 업로드 이미지 정리

    def setUp(self):
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.client.force_authenticate(self.user)   # 로그인한 상태로 요청

        patcher = patch(
            "inspections.tasks.inspection_run_task.delay",
            side_effect=lambda job_id, file_name: inspection_run_queued(job_id, file_name),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def post_image(self, name="kimchi.jpg"):
        return self.client.post(self.url, {"image": make_image(name)}, format="multipart")

    def test_로그인_안_하면_401_이고_아무것도_저장_안_됨(self):
        self.client.force_authenticate(None)
        res = self.post_image()
        self.assertEqual(res.status_code, 401)
        self.assertEqual(InspectionJob.objects.count(), 0)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_AI_응답이면_FAILED_로_남음(self, mock_post):
        from ai_gateway.tests import AI_RESPONSE, make_fake_response
        from copy import deepcopy

        cases = [
            ("confidence", 1.5, "검출 신뢰도"),
            ("bbox", [50, 20, 10, 60], "Bounding Box"),
            ("model_name", "wrong-model", "모델 식별자"),
        ]

        for field, value, expected_error in cases:
            with self.subTest(field=field):
                data = deepcopy(AI_RESPONSE)

                if field == "model_name":
                    data[field] = value
                else:
                    data["detections"][0][field] = value

                mock_post.return_value = make_fake_response(data)

                with self.assertLogs("inspections.services", level="ERROR"):
                    res = self.post_image()

                self.assertEqual(res.status_code, 202)

                job = InspectionJob.objects.get(pk=res.data["job_id"])

                self.assertEqual(job.status, InspectionJob.Status.FAILED)
                self.assertIn(expected_error, job.error_msg)
                self.assertIsNone(job.ai_model)

                self.assertEqual(InferenceEvent.objects.count(), 0)
                self.assertEqual(DetectionResult.objects.count(), 0)
                self.assertEqual(LakehouseRaw.objects.count(), 0)
                self.assertEqual(InspectionMart.objects.count(), 0)
                self.assertEqual(AIModel.objects.count(), 0)
    @patch("inspections.services.ai_server_predict", return_value=DEFECT_RESULT)
    def test_접수하면_202_이고_Worker_가_NG_로_전부_저장(self, mock_ai):
        res = self.post_image("김치 사진.jpg")

        # 접수 응답 : 번호 + PENDING 만 (결과는 I3 로 확인)
        self.assertEqual(res.status_code, 202)
        self.assertEqual(res.data["status"], "PENDING")

        # 요청 → 성공 (Worker 가 RUNNING 을 거쳐 SUCCESS 로)
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.SUCCESS)
        self.assertEqual(job.user, self.user)
        self.assertIsNotNone(job.started_at)
        self.assertIsNotNone(job.duration_ms)
        self.assertTrue(job.img_path.startswith("uploads/"))

        # 결과 → 판정 · 원래 파일명 · 박스 수 · 최고 확신도
        event = job.event
        self.assertEqual(event.decision, "NG")
        self.assertEqual(event.file_name, "김치 사진.jpg")
        self.assertEqual(event.detection_count, 2)
        self.assertEqual(event.confidence, 0.91)
        self.assertEqual(event.rule_version, "v1")
        self.assertEqual(event.device.name, "web-upload")

        # 박스 2개 → class_id / class_name 까지
        boxes = sorted(event.detections.values_list("class_id", "class_name"))
        self.assertEqual(boxes, [(0, "leaf"), (3, "insect")])

        # 원본 → 이미지 위치 · 해시 · AI 응답 그대로
        raw = event.raw
        self.assertEqual(len(raw.file_sha256), 64)
        self.assertEqual(raw.raw_payload["model_name"], "kimchi-yolo11-exp001")

        # AI 모델은 AI 서버가 알려준 name + version 으로 자동 등록
        self.assertEqual(job.ai_model.version, "exp001")
        self.assertEqual(job.ai_model.imgsz, 1280)

        # 오늘 마트가 바로 갱신됨
        mart = InspectionMart.objects.get(date=event.recorded_at.astimezone().date())
        self.assertEqual((mart.ng_count, mart.total_count), (1, 1))

    @patch("inspections.services.ai_server_predict", return_value=CLEAN_RESULT)
    def test_이물이_없으면_OK_이고_확신도는_NULL(self, mock_ai):
        res = self.post_image()

        event = InspectionJob.objects.get(pk=res.data["job_id"]).event
        self.assertEqual(event.decision, "OK")
        self.assertEqual(event.detection_count, 0)
        self.assertIsNone(event.confidence)

    @patch("inspections.services.ai_server_predict", return_value=DEFECT_RESULT)
    def test_여러_번_검사해도_장치와_모델은_1줄씩(self, mock_ai):
        self.post_image()
        self.post_image()
        self.assertEqual(InspectionJob.objects.count(), 2)
        self.assertEqual(Device.objects.count(), 1)
        self.assertEqual(AIModel.objects.count(), 1)

    @patch("inspections.services.ai_server_predict", side_effect=AIServerError("connection refused"))
    def test_AI_서버_실패하면_접수는_202_이고_요청은_FAILED_로_남음(self, mock_ai):
        res = self.post_image()

        self.assertEqual(res.status_code, 202)
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertIn("connection refused", job.error_msg)
        self.assertIsNone(job.ai_model)                       # 어떤 모델인지 모르니 NULL
        self.assertEqual(InferenceEvent.objects.count(), 0)   # 실패한 요청에는 결과 없음

    @patch("inspections.services.ai_server_predict", side_effect=AIResponseError("허용되지 않은 검출 클래스입니다: cat"))
    def test_AI_응답이_잘못되면_연결_실패와_구분해서_FAILED_로_남음(self, mock_ai):
        with self.assertLogs("inspections.services", level="ERROR"):
            res = self.post_image()

        self.assertEqual(res.status_code, 202)
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_msg.startswith("AI 응답 오류"))   # "AI 서버 오류"(연결 실패)와 다르게 기록
        self.assertEqual(InferenceEvent.objects.count(), 0)

    @patch("dashboard.services.LakehouseRaw.objects.create", side_effect=RuntimeError("디스크 가득"))
    @patch("inspections.services.ai_server_predict", return_value=DEFECT_RESULT)
    def test_저장_중_실패하면_결과는_전부_취소되고_요청만_FAILED(self, mock_ai, mock_raw):
        # assertLogs : 에러 로그가 남는지 확인 + 테스트 화면에 긴 에러가 찍히지 않게 받아냄
        with self.assertLogs("inspections.services", level="ERROR"):
            res = self.post_image()

        self.assertEqual(res.status_code, 202)
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        # 트랜잭션 덕분에 반쪽짜리 기록(결과만 있고 원본 없음)이 남지 않음
        self.assertEqual(InferenceEvent.objects.count(), 0)
        self.assertEqual(DetectionResult.objects.count(), 0)
        self.assertEqual(LakehouseRaw.objects.count(), 0)

    def test_Redis_에_못_넣으면_503_이고_요청은_FAILED_로_남음(self):
        with patch("inspections.tasks.inspection_run_task.delay", side_effect=ConnectionError("Error 111")):
            with self.assertLogs("inspections.services", level="ERROR"):
                res = self.post_image()

        self.assertEqual(res.status_code, 503)
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.FAILED)
        self.assertTrue(job.error_msg.startswith("작업 등록 실패"))

    @patch("inspections.services.ai_server_predict", return_value=DEFECT_RESULT)
    def test_같은_작업이_두_번_와도_한_번만_실행(self, mock_ai):
        res = self.post_image()
        job_id = res.data["job_id"]

        # 이미 SUCCESS 인 job 이 또 들어옴 → 건너뜀 (AI 를 다시 부르지 않음)
        with self.assertLogs("inspections.services", level="WARNING"):
            inspection_run_queued(job_id, "kimchi.jpg")

        self.assertEqual(mock_ai.call_count, 1)
        self.assertEqual(InferenceEvent.objects.count(), 1)

    def test_이미지가_아니면_400_이고_아무것도_저장_안_됨(self):
        fake = io.BytesIO(b"this is not an image")
        fake.name = "bad.jpg"
        res = self.client.post(self.url, {"image": fake}, format="multipart")

        self.assertEqual(res.status_code, 400)
        self.assertEqual(InspectionJob.objects.count(), 0)

    # ── 모니터링 지표 (12-4 기획서 v3 · P2 · P4) ──

    @patch("inspections.services.ai_server_predict", return_value=DEFECT_RESULT)
    def test_성공하면_접수_완료_대기_전체시간이_1씩_늘어남(self, mock_ai):
        before = metrics_snapshot("success")
        self.post_image()
        after = metrics_snapshot("success")

        self.assertEqual([a - b for a, b in zip(after, before)], [1, 1, 1, 1])

    @patch("inspections.services.ai_server_predict", side_effect=AIServerError("connection refused"))
    def test_AI_실패해도_failed_로_완료_기록(self, mock_ai):
        before = metrics_snapshot("failed")
        self.post_image()
        after = metrics_snapshot("failed")

        self.assertEqual([a - b for a, b in zip(after, before)], [1, 1, 1, 1])


def metrics_snapshot(outcome):
    """[모니터링] (접수 수, 완료 수, 대기시간 기록 수, 전체시간 기록 수) — 테스트끼리 숫자가 이어지므로 전후 차이로 확인"""
    names = [
        ("kimchi_jobs_created_total", {"device": "web-upload"}),
        ("kimchi_jobs_finished_total", {"outcome": outcome}),
        ("kimchi_job_queue_wait_seconds_count", {}),
        ("kimchi_job_total_seconds_count", {}),
    ]
    return [REGISTRY.get_sample_value(name, labels) or 0 for name, labels in names]


class ZeroMetricsTests(TestCase):
    """[모니터링] 실패가 한 번도 없어도 실패 지표가 0 으로 있어야 실패율이 No data 가 아니라 0% 로 보임"""

    def test_실패_지표가_처음부터_있음(self):
        import ai_gateway.services  # noqa: F401  AI 호출 실패 지표 정의 불러오기

        for name, labels in [
            ("kimchi_jobs_finished_total", {"outcome": "success"}),
            ("kimchi_jobs_finished_total", {"outcome": "failed"}),
            ("kimchi_ai_call_errors_total", {"reason": "timeout"}),
            ("kimchi_ai_call_errors_total", {"reason": "connection"}),
            ("kimchi_ai_call_errors_total", {"reason": "http"}),
        ]:
            self.assertIsNotNone(REGISTRY.get_sample_value(name, labels), (name, labels))


class PipelineMetricsTests(TestCase):
    """[모니터링 P3] GET /pipeline-metrics : 로그인 없이 Redis 큐 길이 · DB 상태별 작업 수"""

    @patch("inspections.pipeline_metrics.redis.Redis.from_url")
    def test_큐_길이와_상태별_작업_수(self, mock_redis):
        mock_redis.return_value.llen.return_value = 3
        InspectionJob.objects.create(img_path="uploads/a.jpg")
        InspectionJob.objects.create(img_path="uploads/b.jpg", status=InspectionJob.Status.FAILED)

        response = self.client.get("/pipeline-metrics")

        body = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertIn("kimchi_queue_length 3.0", body)
        self.assertIn('kimchi_db_jobs{status="PENDING"} 1.0', body)
        self.assertIn('kimchi_db_jobs{status="FAILED"} 1.0', body)
        self.assertIn('kimchi_db_jobs{status="SUCCESS"} 0.0', body)


class JobListApiTests(APITestCase):
    """[I2] 검사 이력 목록 : 본인 것만 · 기간 · 필터 · 관리자 전용 쿼리 · 20개씩"""

    url = "/inspections/api/jobs/"

    def setUp(self):
        self.me = User.objects.create_user("kimchi01", password="pw1234")
        self.other = User.objects.create_user("kimchi02", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)
        self.model = AIModel.objects.create(**MODEL_INFO)
        self.device = Device.objects.create(name="web-upload", device_type="upload")

    def make_job(self, user, decision="OK", days_ago=0, failed=False):
        job = InspectionJob.objects.create(
            user=user,
            img_path="a.jpg",
            requested_at=timezone.now() - timedelta(days=days_ago),
            status=InspectionJob.Status.FAILED if failed else InspectionJob.Status.SUCCESS,
        )
        if not failed:
            InferenceEvent.objects.create(
                job=job, ai_model=self.model, device=self.device,
                decision=decision, file_name="a.jpg", detection_count=0,
            )
        return job

    def login(self, user):
        self.client.force_authenticate(user)

    def test_로그인_안_하면_403(self):
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 401)

    def test_내_기록만_최신순으로_나옴(self):
        old = self.make_job(self.me, days_ago=1)
        new = self.make_job(self.me)
        self.make_job(self.other)
        self.login(self.me)

        res = self.client.get(self.url)

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 2)
        self.assertEqual([r["job_id"] for r in res.data["results"]], [new.id, old.id])

    def test_실패한_검사도_나오고_결과_값은_null(self):
        self.make_job(self.me, failed=True)
        self.login(self.me)

        row = self.client.get(self.url).data["results"][0]

        self.assertEqual(row["status"], "FAILED")
        self.assertIsNone(row["decision"])
        self.assertIsNone(row["file_name"])

    def test_기본은_최근_7일(self):
        self.make_job(self.me, days_ago=6)
        self.make_job(self.me, days_ago=8)
        self.login(self.me)

        res = self.client.get(self.url)

        self.assertEqual(res.data["count"], 1)

    def test_판정으로_거르면_실패_기록은_빠짐(self):
        self.make_job(self.me, decision="NG")
        self.make_job(self.me, decision="OK")
        self.make_job(self.me, failed=True)
        self.login(self.me)

        res = self.client.get(self.url, {"decision": "NG"})

        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["decision"], "NG")

    def test_일반_사용자가_scope_나_user_를_보내면_403(self):
        self.login(self.me)
        self.assertEqual(self.client.get(self.url, {"scope": "all"}).status_code, 403)
        self.assertEqual(self.client.get(self.url, {"user": "kimchi02"}).status_code, 403)

    def test_관리자는_scope_all_로_전체_user_로_특정_회원(self):
        self.make_job(self.me)
        self.make_job(self.other)
        self.login(self.admin)

        self.assertEqual(self.client.get(self.url, {"scope": "all"}).data["count"], 2)
        res = self.client.get(self.url, {"user": "kimchi02"})
        self.assertEqual(res.data["count"], 1)
        self.assertEqual(res.data["results"][0]["username"], "kimchi02")

    def test_날짜_형식이_틀리거나_순서가_거꾸로면_400(self):
        self.login(self.me)
        self.assertEqual(self.client.get(self.url, {"date_from": "2026/12/01"}).status_code, 400)
        res = self.client.get(self.url, {"date_from": "2026-12-04", "date_to": "2026-12-01"})
        self.assertEqual(res.status_code, 400)

    def test_20개씩_나뉨(self):
        for _ in range(21):
            self.make_job(self.me)
        self.login(self.me)

        res = self.client.get(self.url)

        self.assertEqual(res.data["count"], 21)
        self.assertEqual(len(res.data["results"]), 20)
        self.assertIsNotNone(res.data["next"])


# ─────────────────────────────────────────────
# I3. 검사 상세 API
# ─────────────────────────────────────────────

class JobDetailApiTests(APITestCase):
    """GET /inspections/api/jobs/{job_id}/ — 권한(본인 · 남 · 관리자 · 비로그인) + 응답 모양"""

    def setUp(self):
        # 테스트용 임시 DB 에 사용자 3명 (나 · 남 · 관리자)
        self.me = User.objects.create_user(username="me", password="pw1234")
        self.other = User.objects.create_user(username="other", password="pw1234")
        self.admin = User.objects.create_user(username="boss", password="pw1234", is_staff=True)
        model = AIModel.objects.create(**MODEL_INFO)

        # 성공한 검사 1개 (박스 2개)
        self.job = InspectionJob.objects.create(
            user=self.me, ai_model=model, img_path="uploads/x.jpg", status="SUCCESS", duration_ms=120
        )
        event = InferenceEvent.objects.create(
            job=self.job, ai_model=model, decision="NG", file_name="a.jpg", detection_count=2, confidence=0.91
        )
        DetectionResult.objects.create(inference=event, class_id=3, class_name="insect",
                                       x1=10, y1=20, x2=50, y2=60, confidence=0.91)
        DetectionResult.objects.create(inference=event, class_id=0, class_name="leaf",
                                       x1=70, y1=80, x2=90, y2=99, confidence=0.55)

        # 실패한 검사 1개 (결과 없음)
        self.failed = InspectionJob.objects.create(
            user=self.me, ai_model=model, img_path="uploads/y.jpg", status="FAILED", error_msg="AI 서버 오류"
        )

    def url(self, job):
        return f"/inspections/api/jobs/{job.pk}/"

    def test_로그인_안하면_403(self):
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 401)

    def test_본인은_결과와_박스를_본다(self):
        self.client.force_login(self.me)          # 로그인한 것으로 처리 (비밀번호 과정 생략)
        res = self.client.get(self.url(self.job))

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["image_url"], f"/inspections/api/jobs/{self.job.pk}/image/")
        self.assertEqual(res.data["result"]["decision"], "NG")
        self.assertEqual(res.data["result"]["ai_model"], {"name": "kimchi-yolo11", "version": "exp001"})
        self.assertEqual(len(res.data["result"]["detections"]), 2)
        self.assertIn([10.0, 20.0, 50.0, 60.0], [d["bbox"] for d in res.data["result"]["detections"]])

    def test_실패한_검사는_result_가_null(self):
        self.client.force_login(self.me)
        res = self.client.get(self.url(self.failed))
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.data["result"])
        self.assertEqual(res.data["error_msg"], "AI 서버 오류")

    def test_남의_기록과_없는_번호는_똑같이_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 404)
        self.assertEqual(self.client.get("/inspections/api/jobs/99999/").status_code, 404)

    def test_관리자는_남의_기록도_본다(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 200)



# ─────────────────────────────────────────────
# I5. 검사 기록 숨김 API
# ─────────────────────────────────────────────

class JobHideApiTests(APITestCase):
    """DELETE /inspections/api/jobs/{job_id}/ — 실제로 지우지 않고 숨김"""

    def setUp(self):
        self.me = User.objects.create_user(username="me", password="pw1234")
        self.other = User.objects.create_user(username="other", password="pw1234")
        self.admin = User.objects.create_user(username="boss", password="pw1234", is_staff=True)
        self.model = AIModel.objects.create(**MODEL_INFO)
        self.job = self.make_job(self.me, "SUCCESS")

    def make_job(self, user, job_status):
        return InspectionJob.objects.create(
            user=user, ai_model=self.model, img_path="uploads/x.jpg", status=job_status
        )

    def url(self, job):
        return f"/inspections/api/jobs/{job.pk}/"

    def test_새_요청은_숨김이_아님(self):
        self.assertFalse(self.job.is_hidden)             # default=False 확인

    def test_로그인_안하면_403(self):
        self.assertEqual(self.client.delete(self.url(self.job)).status_code, 401)

    def test_본인이_숨기면_204_이고_DB_에는_남는다(self):
        self.client.force_login(self.me)
        res = self.client.delete(self.url(self.job))

        self.assertEqual(res.status_code, 204)
        self.job.refresh_from_db()                       # DB 에서 다시 읽기
        self.assertTrue(self.job.is_hidden)              # 지워지지 않고 숨김만
        self.assertEqual(InspectionJob.objects.count(), 1)

    def test_숨긴_기록은_내_목록과_상세에서_사라지고_관리자는_본다(self):
        self.client.force_login(self.me)
        self.client.delete(self.url(self.job))

        self.assertEqual(self.client.get("/inspections/api/jobs/").data["count"], 0)    # 목록 (I2)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 404)          # 상세 (I3)
        self.assertEqual(self.client.delete(self.url(self.job)).status_code, 404)       # 두 번 숨기기

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 200)
        self.assertEqual(self.client.get("/inspections/api/jobs/", {"scope": "all"}).data["count"], 1)

    def test_남의_기록은_일반_사용자_404_관리자_403(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.delete(self.url(self.job)).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.delete(self.url(self.job)).status_code, 403)
        self.job.refresh_from_db()
        self.assertFalse(self.job.is_hidden)             # 둘 다 실패 → 그대로

    def test_진행_중인_검사는_409(self):
        pending = self.make_job(self.me, "PENDING")
        self.client.force_login(self.me)
        self.assertEqual(self.client.delete(self.url(pending)).status_code, 409)



# ─────────────────────────────────────────────
# I4. 검사 이미지 API
# ─────────────────────────────────────────────

@override_settings(MEDIA_ROOT=TEMP_MEDIA)       # 진짜 media/ 대신 임시 폴더에 저장
class JobImageApiTests(APITestCase):
    """GET /inspections/api/jobs/{job_id}/image/ — 권한은 I3 와 같고, 응답은 이미지 파일"""

    def setUp(self):
        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage

        self.me = User.objects.create_user(username="me", password="pw1234")
        self.other = User.objects.create_user(username="other", password="pw1234")
        self.admin = User.objects.create_user(username="boss", password="pw1234", is_staff=True)

        # 임시 media 폴더에 진짜 JPEG 1장 저장 → 그 경로를 기록에 넣음
        path = default_storage.save("uploads/test/kimchi.jpg", ContentFile(make_image().read()))
        self.job = InspectionJob.objects.create(user=self.me, img_path=path, status="SUCCESS")

    def url(self, job):
        return f"/inspections/api/jobs/{job.pk}/image/"

    def test_로그인_안하면_403(self):
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 401)

    def test_본인은_이미지_파일을_받는다(self):
        self.client.force_login(self.me)
        res = self.client.get(self.url(self.job))

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "image/jpeg")
        body = b"".join(res.streaming_content)             # FileResponse 는 나눠서 보냄 → 이어 붙이기
        self.assertTrue(body.startswith(b"\xff\xd8"))       # JPEG 파일은 항상 FF D8 로 시작

    def test_남의_기록은_404_관리자는_200(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 200)

    def test_숨긴_기록은_본인에게_404(self):
        self.job.is_hidden = True
        self.job.save()
        self.client.force_login(self.me)
        self.assertEqual(self.client.get(self.url(self.job)).status_code, 404)

    def test_파일이_없으면_404(self):
        missing = InspectionJob.objects.create(user=self.me, img_path="uploads/없는파일.jpg", status="FAILED")
        self.client.force_login(self.me)
        self.assertEqual(self.client.get(self.url(missing)).status_code, 404)


# ─────────────────────────────────────────────
# 화면 : 주소 · 템플릿 이름이 바뀌면 바로 알 수 있게
# - 화면 view 는 HTML 틀만 줌 (로그인 확인 · 데이터는 JS 가 API 로)
# ─────────────────────────────────────────────

class MainPageTests(TestCase):
    def test_메인_화면은_로그인_없이_200(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "inspections/main.html")
        self.assertIn("csrftoken", res.cookies)   # api.js 가 POST 때 쓰는 CSRF 쿠키


class HistoryPageTests(TestCase):
    def test_이력_화면은_로그인_없이_200(self):
        res = self.client.get("/history/")
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "inspections/history.html")
        self.assertIn("csrftoken", res.cookies)

@override_settings(
    AI_MODEL_KEY="kimchi-yolo11-exp001",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
)
class ModelCompatibilityTests(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            "model_test", password="pw1234"
        )
        self.client.force_authenticate(self.user)

    def test_입력크기_불일치_차단(self):
        AIModel.objects.create(
            **{**MODEL_INFO, "imgsz": 640}
        )

        res = self.client.post(
            "/inspections/api/jobs/",
            {"image": make_image()},
            format="multipart",
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_신뢰도_불일치_차단(self):
        AIModel.objects.create(
            **{**MODEL_INFO, "conf_threshold": 0.5}
        )

        res = self.client.post(
            "/inspections/api/jobs/",
            {"image": make_image()},
            format="multipart",
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_비활성_모델_차단(self):
        AIModel.objects.create(
            **{**MODEL_INFO, "is_active": False}
        )

        res = self.client.post(
            "/inspections/api/jobs/",
            {"image": make_image()},
            format="multipart",
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_AI_응답_모델_불일치_차단(self):
        from .services import (
            ModelCompatibilityError,
            ai_model_get_or_create,
        )

        with self.assertRaises(ModelCompatibilityError):
            ai_model_get_or_create(
                {**MODEL_INFO, "version": "wrong"}
            )

        self.assertEqual(AIModel.objects.count(), 0)

# ─────────────────────────────────────────────
# 관리자 화면 : 검사 기록은 보기만 (추가 · 수정 · 삭제 불가), 장치 · AI 모델은 수정 가능
# ─────────────────────────────────────────────

class AdminReadOnlyTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser(username="admin", password="pw1234"))

    def test_검사_기록은_관리자_화면에서_추가할_수_없다(self):
        for model in ["inspections/inspectionjob", "inspections/inferenceevent", "dashboard/lakehouseraw", "dashboard/inspectionmart"]:
            with self.subTest(model=model):
                self.assertEqual(self.client.get(f"/admin/{model}/add/").status_code, 403)

    def test_검사_기록_목록은_볼_수_있다(self):
        self.assertEqual(self.client.get("/admin/inspections/inspectionjob/").status_code, 200)

    def test_장치는_관리자_화면에서_추가할_수_있다(self):
        self.assertEqual(self.client.get("/admin/inspections/device/add/").status_code, 200)


@override_settings(
    AI_USE_MOCK=True,
    AI_MOCK_MODEL_KEY="kimchi-mock-v1",
    AI_MODEL_KEY="kimchi-mock-v1",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
    NOT_DEFECT_CLASSES=set(),
)
class MockInspectionTests(APITestCase):

    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, ignore_errors=True)

        media_settings = override_settings(MEDIA_ROOT=self.temp_media)
        media_settings.enable()
        self.addCleanup(media_settings.disable)

        self.user = User.objects.create_user(
            "mock_user", password="pw1234"
        )
        self.client.force_authenticate(self.user)

        patcher = patch(
            "inspections.tasks.inspection_run_task.delay",
            side_effect=lambda job_id, file_name:
                inspection_run_queued(job_id, file_name),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch("ai_gateway.services.requests.post")
    def test_Mock_모델로_검사_결과를_저장함(self, mock_post):
        res = self.client.post(
            "/inspections/api/jobs/",
            {"image": make_image()},
            format="multipart",
        )

        # 검사 접수 및 AI 서버 미호출 확인
        self.assertEqual(res.status_code, 202)
        mock_post.assert_not_called()

        # 검사 작업 성공 확인
        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.status, InspectionJob.Status.SUCCESS)

        # Mock 모델 등록 확인
        self.assertEqual(job.ai_model.name, "kimchi-mock")
        self.assertEqual(job.ai_model.version, "v1")
        self.assertEqual(job.ai_model.weights_path, "mock://no-weights")

        # 검사 결과 및 검출 정보 확인
        event = job.event
        self.assertEqual(event.decision, "NG")
        self.assertEqual(event.detection_count, 1)
        self.assertEqual(event.confidence, 0.93)

        detection = event.detections.get()
        self.assertEqual(detection.class_name, "insect")
        self.assertEqual(detection.class_id, 3)

        # Lakehouse Raw 저장 확인
        raw = event.raw
        self.assertEqual(len(raw.file_sha256), 64)
        self.assertEqual(
            raw.raw_payload["model_name"], "kimchi-mock-v1"
        )

        # Mart 갱신 확인
        mart = InspectionMart.objects.get(
            date=event.recorded_at.astimezone().date()
        )
        self.assertEqual(mart.ng_count, 1)
        self.assertEqual(mart.total_count, 1)


class MetricsEndpointTests(TestCase):
    """[모니터링] Prometheus 가 로그인 없이 /metrics 를 가져갈 수 있는지"""

    def test_로그인_없이_metrics_조회(self):
        self.client.get("/")   # 요청 1번 → HTTP 지표가 생김

        response = self.client.get("/metrics")

        self.assertEqual(response.status_code, 200)
        self.assertIn("django_http_requests_total_by_method_total", response.content.decode())
