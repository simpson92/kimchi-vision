"""
ai_gateway 테스트 : FastAPI 서버 호출 통로

실행 : python manage.py test ai_gateway
- 진짜 AI 서버를 켜지 않고, requests.post 를 "가짜(mock)" 로 바꿔서 테스트합니다.
"""

import io
from copy import deepcopy
from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, override_settings
from prometheus_client import REGISTRY

from .services import AIResponseError, AIServerError, ai_server_predict

# 실제 AI 서버(/predict) 가 돌려주는 모양 (검출만, OK/NG 판정은 Django 가 함)
AI_RESPONSE = {
    "detections": [{"class_id": 3, "label": "insect", "confidence": 0.91, "bbox": [10.0, 20.0, 50.0, 60.0]}],
    "model_name": "kimchi-yolo11-exp001",
    "model": {"name": "kimchi-yolo11", "version": "exp001", "weights_path": "w.pt", "imgsz": 1280, "conf_threshold": 0.25},
    "inference_ms": 35.2,
    "file_name": "image.jpg",
    "width": 64,
    "height": 48,
}


def make_fake_response(json_data):
    """requests.post 가 돌려줄 가짜 응답 객체"""
    res = MagicMock()
    res.json.return_value = json_data
    res.raise_for_status.return_value = None
    return res


@override_settings(
    AI_MODEL_KEY="kimchi-yolo11-exp001",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
)
class AiServerPredictTests(SimpleTestCase):   # DB 를 안 쓰는 테스트는 SimpleTestCase (더 빠름)
    def setUp(self):
        self.original = b"original-image-bytes"
        self.image = io.BytesIO(self.original)
        self.image.read()   # serializer 가 이미 한 번 읽은 상태처럼

    @patch("ai_gateway.services.requests.post")
    def test_정상_응답이면_필요한_값만_돌려줌(self, mock_post):
        mock_post.return_value = make_fake_response(AI_RESPONSE)

        result = ai_server_predict(self.image)

        self.assertEqual(result["model"]["version"], "exp001")
        self.assertEqual(result["detections"][0]["class_id"], 3)
        self.assertNotIn("file_name", result)   # 파일 이름 · 크기는 DRF 가 원본 기준으로 채움
        # 이미지는 multipart 의 "image" 필드로 /predict 에 보냄
        url = mock_post.call_args.args[0]
        self.assertTrue(url.endswith("/predict"))
        self.assertIn("image", mock_post.call_args.kwargs["files"])

    @patch("ai_gateway.services.requests.post")
    def test_원본_바이트를_다시_압축하지_않고_처음부터_보냄(self, mock_post):
        mock_post.return_value = make_fake_response(AI_RESPONSE)

        ai_server_predict(self.image)

        sent = mock_post.call_args.kwargs["files"]["image"][1]
        self.assertEqual(sent.read(), self.original)

    @patch("ai_gateway.services.requests.post")
    def test_이물이_있으면_Django_가_NG_판정_과_최고_신뢰도를_정함(self, mock_post):
        mock_post.return_value = make_fake_response(AI_RESPONSE)

        result = ai_server_predict(self.image)

        self.assertEqual((result["is_defect"], result["confidence"]), (True, 0.91))

    @override_settings(NOT_DEFECT_CLASSES={"insect"})
    @patch("ai_gateway.services.requests.post")
    def test_이물로_보지_않는_클래스만_있으면_OK(self, mock_post):
        mock_post.return_value = make_fake_response(AI_RESPONSE)

        result = ai_server_predict(self.image)

        self.assertEqual((result["is_defect"], result["confidence"]), (False, 0.0))

    @patch("ai_gateway.services.requests.post", side_effect=requests.ConnectionError("서버 꺼짐"))
    def test_AI_서버가_꺼져_있으면_AIServerError(self, mock_post):
        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    def test_실패_원인별로_숫자가_늘어남(self):
        """[모니터링 P5] timeout · connection 을 따로 셈"""
        for error, reason in [(requests.ReadTimeout("15초"), "timeout"), (requests.ConnectionError("꺼짐"), "connection")]:
            before = REGISTRY.get_sample_value("kimchi_ai_call_errors_total", {"reason": reason}) or 0
            with patch("ai_gateway.services.requests.post", side_effect=error):
                with self.assertRaises(AIServerError):
                    ai_server_predict(self.image)
            after = REGISTRY.get_sample_value("kimchi_ai_call_errors_total", {"reason": reason})
            self.assertEqual(after - before, 1)

    @patch("ai_gateway.services.requests.post")
    def test_예전_AI_서버_응답이면_재시작_안내(self, mock_post):
        old = {k: v for k, v in AI_RESPONSE.items() if k != "model"}   # model 정보가 없는 예전 응답
        mock_post.return_value = make_fake_response(old)

        with self.assertRaisesMessage(AIServerError, "재시작"):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post", side_effect=requests.ConnectionError("refused"))
    def test_연결_실패는_응답_오류와_구분(self, mock_post):
        with self.assertRaises(AIServerError) as ctx:
            ai_server_predict(self.image)
        self.assertNotIsInstance(ctx.exception, AIResponseError)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_응답은_AIResponseError(self, mock_post):
        mock_post.return_value = make_fake_response([])

        with self.assertRaises(AIResponseError):
            ai_server_predict(self.image)


@override_settings(
    AI_MODEL_KEY="kimchi-yolo11-exp001",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
)
class AiResponseValidationTests(SimpleTestCase):
    def setUp(self):
        self.image = io.BytesIO(b"original-image-bytes")
        self.data = deepcopy(AI_RESPONSE)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_응답_구조_차단(self, mock_post):
        mock_post.return_value = make_fake_response([])

        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_검출_목록_차단(self, mock_post):
        self.data["detections"] = {}
        mock_post.return_value = make_fake_response(self.data)

        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_허용되지_않은_클래스_차단(self, mock_post):
        self.data["detections"][0]["label"] = "unknown_class"
        mock_post.return_value = make_fake_response(self.data)

        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_신뢰도_차단(self, mock_post):
        for value in [-0.1, 1.1, float("nan"), float("inf"), True, "0.9"]:
            with self.subTest(value=value):
                self.data["detections"][0]["confidence"] = value
                mock_post.return_value = make_fake_response(self.data)

                with self.assertRaises(AIServerError):
                    ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_BBox_차단(self, mock_post):
        for bbox in [
            [10, 20, 30],
            [-1, 20, 50, 60],
            [50, 20, 10, 60],
            [10, 60, 50, 20],
            [10, 20, 10, 60],
            [10, 20, float("inf"), 60],
            [10, 20, "50", 60],
        ]:
            with self.subTest(bbox=bbox):
                self.data["detections"][0]["bbox"] = bbox
                mock_post.return_value = make_fake_response(self.data)

                with self.assertRaises(AIServerError):
                    ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_잘못된_추론_시간_차단(self, mock_post):
        for value in [-1, float("nan"), float("inf"), "35.2"]:
            with self.subTest(value=value):
                self.data["inference_ms"] = value
                mock_post.return_value = make_fake_response(self.data)

                with self.assertRaises(AIServerError):
                    ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_모델_식별자_불일치_차단(self, mock_post):
        self.data["model_name"] = "wrong-model"
        mock_post.return_value = make_fake_response(self.data)

        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_모델_버전_불일치_차단(self, mock_post):
        self.data["model"]["version"] = "wrong"
        mock_post.return_value = make_fake_response(self.data)

        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_검출_결과가_없으면_OK(self, mock_post):
        self.data["detections"] = []
        mock_post.return_value = make_fake_response(self.data)

        result = ai_server_predict(self.image)

        self.assertFalse(result["is_defect"])
        self.assertEqual(result["confidence"], 0.0)


@override_settings(
    AI_USE_MOCK=True,
    AI_MOCK_MODEL_KEY="kimchi-mock-v1",
    AI_MODEL_KEY="kimchi-mock-v1",
    AI_MODEL_IMGSZ=1280,
    AI_MODEL_CONF=0.25,
    NOT_DEFECT_CLASSES=set(),
)
class MockPredictTests(SimpleTestCase):

    @patch("ai_gateway.services.requests.post")
    def test_Mock_모드에서는_AI_서버를_호출하지_않음(self, mock_post):
        image = io.BytesIO(b"test-image")

        result = ai_server_predict(image)

        mock_post.assert_not_called()
        self.assertEqual(result["model_name"], "kimchi-mock-v1")
        self.assertEqual(result["model"]["name"], "kimchi-mock")
        self.assertEqual(result["model"]["version"], "v1")
        self.assertEqual(result["inference_ms"], 0.0)
        self.assertTrue(result["is_defect"])
        self.assertEqual(result["confidence"], 0.93)
        self.assertEqual(len(result["detections"]), 1)

    @override_settings(NOT_DEFECT_CLASSES={"insect"})
    @patch("ai_gateway.services.requests.post")
    def test_Mock_모드에서도_기존_판정_규칙을_적용함(self, mock_post):
        image = io.BytesIO(b"test-image")

        result = ai_server_predict(image)

        mock_post.assert_not_called()
        self.assertFalse(result["is_defect"])
        self.assertEqual(result["confidence"], 0.0)
