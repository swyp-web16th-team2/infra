import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request

HEALTH_URL = 'https://api.moit.seoul.kr/health'


def check_health():
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=8) as response:
            data = json.load(response)
            if (response.status == 200 and isinstance(data, dict) and
                    all(data.get(key) == value for key, value in
                        {'status': 'ok', 'db': 'up', 'redis': 'up'}.items())):
                return True
    except (OSError, ValueError, http.client.HTTPException):
        pass
    return False


def notify(webhook, message):
    request = urllib.request.Request(
        webhook,
        data=json.dumps({'content': message}).encode(),
        headers={'Content-Type': 'application/json', 'User-Agent': 'SWYP-Health-Monitor/1.0'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return 200 <= response.status < 300
    except (OSError, ValueError):
        return False


def main():
    healthy = False
    for attempt in range(3):
        if check_health():
            healthy = True
            break
        if attempt < 2:
            time.sleep(10)

    test_notification = os.environ.get('TEST_NOTIFICATION') == 'true'
    if healthy and not test_notification:
        print('Health check passed.')
        return 0

    webhook = os.environ.get('DISCORD_HEALTH_WEBHOOK', '')
    message = ('🧪 [SWYP 테스트 알림] 실제 장애가 아닙니다. 외부 헬스 체크와 Discord 알림 연결이 정상입니다.' if healthy else
               '[SWYP] 장애 감지: 외부 헬스 체크가 3회 연속 실패했습니다. API, DB, Redis 상태를 확인해 주세요. https://api.moit.seoul.kr/health')
    if not webhook or not notify(webhook, message):
        print('Discord notification failed.', file=sys.stderr)
        return 1
    print('Discord notification sent.')
    return 0 if healthy else 1


if __name__ == '__main__':
    sys.exit(main())
