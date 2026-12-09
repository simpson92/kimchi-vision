"""
accounts 테스트 : 회원가입 · 로그인 · 로그아웃 · 로그인 상태 확인

실행 : python manage.py test accounts
- 테스트는 진짜 DB 가 아니라 "테스트용 빈 DB" 를 잠깐 만들어서 돌리고 지웁니다.
"""

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

User = get_user_model()


class AuthSignupApiTests(APITestCase):
    url = "/accounts/api/signup/"

    def test_회원가입_성공_비밀번호는_해시로_저장(self):
        res = self.client.post(self.url, {"username": "kimchi01", "password": "pw1234"}, format="json")

        self.assertEqual(res.status_code, 201)
        self.assertNotIn("password", res.data)                     # 응답에 비밀번호가 없어야 함
        user = User.objects.get(username="kimchi01")
        self.assertNotEqual(user.password, "pw1234")                # 평문 저장 X
        self.assertTrue(user.check_password("pw1234"))              # 해시로 저장 O

    def test_아이디_중복이면_400(self):
        User.objects.create_user("kimchi01", password="pw1234")
        res = self.client.post(self.url, {"username": "kimchi01", "password": "other99"}, format="json")

        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data)

    def test_비밀번호_4자_미만이면_400(self):
        res = self.client.post(self.url, {"username": "kimchi02", "password": "123"}, format="json")

        self.assertEqual(res.status_code, 400)
        self.assertFalse(User.objects.filter(username="kimchi02").exists())


class AuthLoginApiTests(APITestCase):
    def setUp(self):
        # 각 테스트 전에 회원 1명을 만들어 둠
        User.objects.create_user("kimchi01", password="pw1234")

    def test_로그인_성공하면_me_가_로그인_상태(self):
        res = self.client.post("/accounts/api/login/", {"username": "kimchi01", "password": "pw1234"}, format="json")
        self.assertEqual(res.status_code, 200)

        me = self.client.get("/accounts/api/me/")
        self.assertTrue(me.data["is_authenticated"])
        self.assertEqual(me.data["username"], "kimchi01")
        self.assertFalse(me.data["is_staff"])

    def test_비밀번호_틀리면_400(self):
        res = self.client.post("/accounts/api/login/", {"username": "kimchi01", "password": "wrong"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_로그아웃하면_me_가_비로그인_상태(self):
        self.client.post("/accounts/api/login/", {"username": "kimchi01", "password": "pw1234"}, format="json")
        res = self.client.post("/accounts/api/logout/")
        self.assertEqual(res.status_code, 200)

        me = self.client.get("/accounts/api/me/")
        self.assertFalse(me.data["is_authenticated"])

    def test_로그인_안_하고_로그아웃하면_403(self):
        res = self.client.post("/accounts/api/logout/")
        self.assertEqual(res.status_code, 401)

    def test_관리자면_me_의_is_staff_가_True(self):
        User.objects.create_user(username="admin01", password="pw1234", is_staff=True)
        self.client.post("/accounts/api/login/", {"username": "admin01", "password": "pw1234"}, format="json")

        me = self.client.get("/accounts/api/me/")
        self.assertTrue(me.data["is_staff"])



class AuthTokenApiTests(APITestCase):
    def setUp(self):
        User.objects.create_user("kimchi01", password="pw1234")

    def make_tokens(self):
        res = self.client.post("/accounts/api/token/", {"username": "kimchi01", "password": "pw1234"}, format="json")
        return res.data["access"], res.data["refresh"]

    def test_토큰_발급_성공하면_access_와_refresh(self):
        res = self.client.post("/accounts/api/token/", {"username": "kimchi01", "password": "pw1234"}, format="json")

        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)
        self.assertIn("refresh", res.data)

    def test_토큰_발급_비밀번호_틀리면_401(self):
        res = self.client.post("/accounts/api/token/", {"username": "kimchi01", "password": "wrong"}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_access_로_me_가_로그인_상태(self):
        access, _ = self.make_tokens()
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + access)

        me = self.client.get("/accounts/api/me/")
        self.assertTrue(me.data["is_authenticated"])
        self.assertEqual(me.data["username"], "kimchi01")

    def test_잘못된_access_면_401(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer abc")

        me = self.client.get("/accounts/api/me/")
        self.assertEqual(me.status_code, 401)

    def test_refresh_로_새_access_발급(self):
        _, refresh = self.make_tokens()

        res = self.client.post("/accounts/api/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data)

    def test_로그아웃하면_refresh_재사용_불가(self):
        access, refresh = self.make_tokens()
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + access)

        res = self.client.post("/accounts/api/logout/", {"refresh": refresh}, format="json")
        self.assertEqual(res.status_code, 200)

        self.client.credentials()
        again = self.client.post("/accounts/api/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(again.status_code, 401)

    def test_로그아웃에_잘못된_refresh_가_와도_200(self):
        access, _ = self.make_tokens()
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + access)

        res = self.client.post("/accounts/api/logout/", {"refresh": "abc"}, format="json")
        self.assertEqual(res.status_code, 200)