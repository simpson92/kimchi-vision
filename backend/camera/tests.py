"""
camera 테스트 : 촬영 요청 → 가져가기 → 사진 받기 → 검사 접수 · 실패 · 라인 정지

실행 : python manage.py test camera
- 카메라 · Redis 없이 테스트 (검사 등록 .delay 는 가짜로 바꿈)
"""
import io
import shutil
import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from inspections.models import InspectionJob
from safety.models import LineState
from safety.services import line_get

from .models import CameraShot

User = get_user_model()
TEMP_MEDIA = tempfile.mkdtemp()


def make_photo():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), "green").save(buffer, "JPEG")
    buffer.seek(0)
    buffer.name = "shot.jpg"
    return buffer


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class CameraShotApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user("kimchi01", password="pw1234")
        self.other = User.objects.create_user("kimchi02", password="pw1234")
        self.admin = User.objects.create_user("admin01", password="pw1234", is_staff=True)
        self.client.force_authenticate(self.user)
        patcher = patch("inspections.tasks.inspection_run_task.delay")
        self.delay = patcher.start()
        self.addCleanup(patcher.stop)

    def shot_request(self):
        return self.client.post("/camera/api/shots/")

    def shot_claim(self):
        return self.client.post("/camera/api/shots/claim/")

    def photo_send(self, shot_id):
        return self.client.post(f"/camera/api/shots/{shot_id}/photo/", {"image": make_photo()}, format="multipart")

    def test_로그인_안_하면_401(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.shot_request().status_code, 401)
        self.assertEqual(self.shot_claim().status_code, 401)

    def test_요청이_없으면_204(self):
        self.assertEqual(self.shot_claim().status_code, 204)

    def test_버튼부터_검사_접수까지(self):
        res = self.shot_request()
        self.assertEqual(res.status_code, 202)
        shot_id = res.data["shot_id"]

        self.client.force_authenticate(self.admin)   # 촬영 프로그램은 관리자 계정
        self.assertEqual(self.shot_claim().data["shot_id"], shot_id)
        self.assertEqual(self.shot_claim().status_code, 204)   # 같은 요청을 두 번 찍지 않음
        res = self.photo_send(shot_id)
        self.assertEqual(res.status_code, 202)

        job = InspectionJob.objects.get(pk=res.data["job_id"])
        self.assertEqual(job.user, self.user)        # 버튼을 누른 사람의 검사로 남음
        self.delay.assert_called_once()

        self.client.force_authenticate(self.user)
        res = self.client.get(f"/camera/api/shots/{shot_id}/")
        self.assertEqual((res.data["status"], res.data["job_id"]), ("DONE", job.pk))

    def test_같은_사진을_두_번_보내도_검사는_1번(self):
        shot_id = self.shot_request().data["shot_id"]
        self.shot_claim()
        self.photo_send(shot_id)
        self.assertEqual(self.photo_send(shot_id).status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 1)

    def test_남의_요청은_안_보이고_가져갈_수도_없음(self):
        shot_id = self.shot_request().data["shot_id"]
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/camera/api/shots/{shot_id}/").status_code, 404)
        self.assertEqual(self.shot_claim().status_code, 204)

    def test_촬영_프로그램이_꺼져_있으면_실패로_바뀜(self):
        shot_id = self.shot_request().data["shot_id"]
        CameraShot.objects.filter(pk=shot_id).update(requested_at=timezone.now() - timedelta(seconds=20))
        res = self.client.get(f"/camera/api/shots/{shot_id}/")
        self.assertEqual(res.data["status"], "FAILED")
        self.assertIn("촬영 프로그램", res.data["error_msg"])
        self.assertEqual(self.shot_claim().status_code, 204)   # 지난 요청은 찍지 않음

    def test_촬영_실패를_알리면_FAILED(self):
        shot_id = self.shot_request().data["shot_id"]
        self.shot_claim()
        self.assertEqual(self.client.post(f"/camera/api/shots/{shot_id}/fail/").status_code, 204)
        self.assertEqual(self.client.get(f"/camera/api/shots/{shot_id}/").data["status"], "FAILED")
        self.assertEqual(self.photo_send(shot_id).status_code, 409)

    def test_라인_정지_중이면_촬영도_접수도_안_함(self):
        shot_id = self.shot_request().data["shot_id"]
        self.shot_claim()
        line_get()
        LineState.objects.update(status=LineState.Status.STOPPED)
        self.assertEqual(self.shot_request().status_code, 409)
        self.assertEqual(self.photo_send(shot_id).status_code, 409)
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_이미지가_아니면_400(self):
        shot_id = self.shot_request().data["shot_id"]
        self.shot_claim()
        res = self.client.post(f"/camera/api/shots/{shot_id}/photo/", {"image": io.BytesIO(b"x")}, format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(InspectionJob.objects.count(), 0)
