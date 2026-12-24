"""
safety 테스트 : S4 쓰러짐 판정 규칙 · 관절 프레임 API · 라인 정지 · 접수 막기 · 재가동

실행 : python manage.py test safety
- 관절 좌표는 진짜 영상 대신 "서 있는 사람" · "누운 사람" 을 손으로 만든 값
- Discord 알림은 실제로 보내지 않고 가짜(mock)로 바꿔서 불렸는지만 확인
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.urls import reverse
from prometheus_client import REGISTRY
from rest_framework.test import APITestCase

from inspections.models import InspectionJob

from . import services
from .fall_rules import FallJudge
from .models import FallEvent, LineState

User = get_user_model()

FPS = 10


def person_standing(hip_y=0.5):
    """서 있는 사람 : 어깨가 엉덩이 바로 위 · 박스가 세로로 김"""
    kpts = [[0.0, 0.0, 0.9] for _ in range(17)]
    kpts[5], kpts[6] = [0.48, hip_y - 0.3, 0.9], [0.52, hip_y - 0.3, 0.9]
    kpts[11], kpts[12] = [0.48, hip_y, 0.9], [0.52, hip_y, 0.9]
    return {"box": [0.4, hip_y - 0.4, 0.6, hip_y + 0.4], "conf": 0.9, "kpts": kpts}


def person_lying(hip_y=0.75):
    """누운 사람 : 엉덩이가 내려감 · 어깨와 엉덩이가 옆으로 나란함 · 박스가 가로로 김"""
    kpts = [[0.0, 0.0, 0.9] for _ in range(17)]
    kpts[5], kpts[6] = [0.30, hip_y - 0.02, 0.9], [0.30, hip_y, 0.9]
    kpts[11], kpts[12] = [0.55, hip_y, 0.9], [0.55, hip_y + 0.02, 0.9]
    return {"box": [0.2, hip_y - 0.1, 0.8, hip_y + 0.1], "conf": 0.9, "kpts": kpts}


def frames_walk(seconds=3):
    return [{"i": i, "t": i / FPS, "person": person_standing()} for i in range(seconds * FPS)]


def frames_fall(stand_sec=1.5, lie_sec=1.5):
    """서 있다가 쓰러져서 누워 있음"""
    stand = int(stand_sec * FPS)
    total = stand + int(lie_sec * FPS)
    return [
        {"i": i, "t": i / FPS, "person": person_standing() if i < stand else person_lying()}
        for i in range(total)
    ]


class FallRulesTests(SimpleTestCase):
    """규칙만 (DB · 서버 없이)"""

    def judge_run(self, frames):
        judge = FallJudge()
        for frame in frames:
            result = judge.add(frame["t"], frame["person"])
            if result and result["fall"]:
                return frame
        return None

    def test_걷기는_쓰러짐_아님(self):
        self.assertIsNone(self.judge_run(frames_walk()))

    def test_쓰러진_뒤_0_5초_유지되면_쓰러짐(self):
        fall_at = self.judge_run(frames_fall())
        self.assertIsNotNone(fall_at)
        self.assertAlmostEqual(fall_at["t"], 1.5 + 0.5, places=5)   # 1.5초에 쓰러짐 + 0.5초 유지

    def test_관절이_안_보이면_판정에서_빠짐(self):
        person = person_standing()
        person["kpts"][11][2] = 0.1          # 왼쪽 엉덩이 확신도 낮음
        self.assertIsNone(FallJudge().add(0, person))
        self.assertIsNone(FallJudge().add(0, None))

    def test_새_영상이_시작되면_앞_영상의_엉덩이_높이를_잊음(self):
        """앞 영상에서 멀리 서 있던 사람 → 새 영상에서 쪼그려 앉은 사람 (C 만 맞음) 은 쓰러짐이 아님"""
        crouching = person_standing(hip_y=0.7)
        crouching["box"] = [0.2, 0.5, 0.8, 0.9]      # 가로가 김
        first = [{"t": i / FPS, "person": person_standing(hip_y=0.35)} for i in range(30)]
        second = [{"t": i / FPS, "person": crouching} for i in range(15)]
        self.assertIsNone(self.judge_run(first + second))

    def test_앞_영상이_쓰러지는_중에_끝나도_새_영상의_쓰러짐을_찾음(self):
        first = frames_fall(stand_sec=5, lie_sec=0.3)     # 0.5초가 되기 전에 끝남
        second = [{"t": i / FPS, "person": person_lying()} for i in range(10)]
        fall_at = self.judge_run(first + second)
        self.assertIsNotNone(fall_at)
        self.assertAlmostEqual(fall_at["t"], 0.5, places=5)


class SafetyApiTestBase(APITestCase):
    def setUp(self):
        services._judges.clear()             # 카메라별 판정 기억은 메모리라 테스트끼리 섞이지 않게
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)
        patcher = patch("safety.services.alert_later")
        self.alert = patcher.start()
        self.addCleanup(patcher.stop)

    def frames_send(self, frames, device="cam-test"):
        """프레임을 순서대로 보냄 → 마지막 응답"""
        self.client.force_authenticate(self.user)
        response = None
        with self.captureOnCommitCallbacks(execute=True):   # on_commit 알림까지 실행
            for frame in frames:
                response = self.client.post(reverse("safety:pose-frame"), {"device": device, "frame": frame}, format="json")
                self.assertEqual(response.status_code, 200)
        return response

    def line_stop_by_fall(self):
        self.frames_send(frames_fall())
        self.assertEqual(services.line_get().status, LineState.Status.STOPPED)


class PoseFrameApiTests(SafetyApiTestBase):
    def test_로그인_안_하면_401(self):
        response = self.client.post(reverse("safety:pose-frame"), {"device": "cam-test", "frame": frames_walk()[0]}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_관절이_17개가_아니면_400(self):
        frame = frames_walk()[0]
        frame["person"]["kpts"] = frame["person"]["kpts"][:16]
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("safety:pose-frame"), {"device": "cam-test", "frame": frame}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_걷기는_라인_가동_유지(self):
        response = self.frames_send(frames_walk())
        self.assertFalse(response.data["fall"])
        self.assertEqual(response.data["line"], "RUNNING")
        self.assertEqual(FallEvent.objects.count(), 0)
        self.alert.assert_not_called()

    def test_쓰러지면_라인_정지_기록_1건_알림(self):
        self.line_stop_by_fall()
        event = FallEvent.objects.get()
        self.assertEqual(event.device.name, "cam-test")
        self.assertEqual(event.device.device_type, "camera")
        self.assertIsNone(event.resumed_at)
        self.alert.assert_called_once()
        self.assertEqual(self.alert.call_args.args[0], "fall")
        self.assertEqual(REGISTRY.get_sample_value("kimchi_line_running", {"line": "line-1"}), 0)

    def test_이미_정지면_또_쓰러져도_기록_안_늘어남(self):
        self.line_stop_by_fall()
        self.frames_send(frames_fall())
        self.assertEqual(FallEvent.objects.count(), 1)
        self.assertEqual(self.alert.call_count, 1)


class LineIntakeTests(SafetyApiTestBase):
    def test_정지_중_검사_접수는_409_작업_안_생김(self):
        self.line_stop_by_fall()
        before = REGISTRY.get_sample_value("kimchi_jobs_rejected_total", {"reason": "line_stopped"}) or 0

        response = self.client.post(reverse("inspections:job-list-create"), {}, format="multipart")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 0)
        after = REGISTRY.get_sample_value("kimchi_jobs_rejected_total", {"reason": "line_stopped"})
        self.assertEqual(after, before + 1)

    def test_가동_중이면_막지_않음(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("inspections:job-list-create"), {}, format="multipart")
        self.assertEqual(response.status_code, 400)   # 이미지가 없어서 400 → 라인 검사는 통과


class LineResumeApiTests(SafetyApiTestBase):
    def test_일반_회원은_재가동_못_함_403(self):
        self.line_stop_by_fall()
        self.client.force_authenticate(self.user)
        response = self.client.post(reverse("safety:line-resume"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(services.line_get().status, LineState.Status.STOPPED)

    def test_관리자_재가동하면_가동_기록에_시각_관리자(self):
        self.line_stop_by_fall()
        self.client.force_authenticate(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("safety:line-resume"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "RUNNING")
        self.assertGreaterEqual(response.data["downtime_ms"], 0)
        event = FallEvent.objects.get()
        self.assertIsNotNone(event.resumed_at)
        self.assertEqual(event.resumed_by, self.admin)
        self.assertEqual(self.alert.call_args.args[0], "resume")
        self.assertEqual(REGISTRY.get_sample_value("kimchi_line_running", {"line": "line-1"}), 1)

    def test_이미_가동_중이면_409(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(reverse("safety:line-resume"))
        self.assertEqual(response.status_code, 409)
