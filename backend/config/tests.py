from django.test import TestCase


class HealthApiTests(TestCase):
    """GET /health/ : 서버 상태 확인"""

    def test_로그인_없이_200(self):
        response = self.client.get("/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
