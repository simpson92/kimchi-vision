"""
[S4 알림] Discord 웹훅으로 쓰러짐 · 재가동 알림 (12-6)
- 웹훅 주소는 .env 의 DISCORD_WEBHOOK_URL 에만 (비밀번호와 같음 → 코드 · 깃 · 로그에 남기지 않음)
- 주소가 없으면 보내지 않고 로그만 (테스트 · CI 에서도 그대로 돌아감)
- Celery 가 아니라 Django 안의 별도 스레드로 보냄
  → Worker 가 검사 작업으로 밀려 있어도 알림은 바로 나감, 정지 처리는 알림을 기다리지 않음
"""
import logging
import threading
import time

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def discord_send(kind, content):
    """Discord 에 메시지 1개 (실패해도 예외를 올리지 않고 로그만)"""
    url = settings.DISCORD_WEBHOOK_URL
    if not url:
        logger.info("event=alert_skipped kind=%s reason=no_webhook", kind)
        return

    start = time.monotonic()
    try:
        response = requests.post(url, json={"content": content}, timeout=5)
        response.raise_for_status()
    except requests.RequestException as error:
        logger.warning("event=alert_failed kind=%s error=%s", kind, type(error).__name__)
        return
    logger.info("event=alert_sent kind=%s duration_ms=%s", kind, int((time.monotonic() - start) * 1000))


def alert_later(kind, content):
    """응답을 기다리지 않고 뒤에서 보냄"""
    threading.Thread(target=discord_send, args=(kind, content), daemon=True).start()
