"""
ai_gateway 테스트 : FastAPI 서버 호출 통로

실행 : python manage.py test ai_gateway
- 진짜 AI 서버를 켜지 않고, requests.post 를 "가짜(mock)" 로 바꿔서 테스트합니다.
"""

from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase
from PIL import Image

from .services import AIServerError, ai_server_predict

# 실제 AI 서버(/predict) 가 돌려주는 모양
AI_RESPONSE = {
    "is_defect": True,
    "detections": [{"class_id": 3, "label": "insect", "confidence": 0.91, "bbox": [10.0, 20.0, 50.0, 60.0]}],
    "confidence": 0.91,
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


class AiServerPredictTests(SimpleTestCase):   # DB 를 안 쓰는 테스트는 SimpleTestCase (더 빠름)
    def setUp(self):
        self.image = Image.new("RGB", (64, 48), "green")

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

    @patch("ai_gateway.services.requests.post", side_effect=requests.ConnectionError("서버 꺼짐"))
    def test_AI_서버가_꺼져_있으면_AIServerError(self, mock_post):
        with self.assertRaises(AIServerError):
            ai_server_predict(self.image)

    @patch("ai_gateway.services.requests.post")
    def test_예전_AI_서버_응답이면_재시작_안내(self, mock_post):
        old = {k: v for k, v in AI_RESPONSE.items() if k != "model"}   # model 정보가 없는 예전 응답
        mock_post.return_value = make_fake_response(old)

        with self.assertRaisesMessage(AIServerError, "재시작"):
            ai_server_predict(self.image)
