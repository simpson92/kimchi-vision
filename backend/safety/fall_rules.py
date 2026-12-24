"""
[S4 쓰러짐 판정 규칙] 관절 좌표 → 쓰러짐인지 (새로 학습 X, 규칙만)
- 좌표는 0~1 로 나눈 값, y 는 아래로 갈수록 커짐 (화면 맨 위 0 · 맨 아래 1)
- 프레임마다 3가지를 봄
  A 엉덩이 급락 : 최근 2초 중 가장 높았던 엉덩이보다 화면 높이의 15% 이상 내려감
  B 몸통 기울기 : 어깨 가운데 → 엉덩이 가운데 선이 세로에서 60° 이상 눕혀짐
  C 사람 박스   : 가로가 세로보다 김
- 3개 중 2개 이상이면 "쓰러짐 같은 프레임" → 그 상태가 0.5초 이어지면 쓰러짐
- Django 와 상관없는 순수 파이썬 → scripts/s4_rules_check.py 에서도 그대로 씀
"""
import math
from collections import deque

KPT_CONF = 0.3       # 관절 확신도가 이보다 낮으면 그 프레임은 판정에서 뺌
L_SHOULDER, R_SHOULDER, L_HIP, R_HIP = 5, 6, 11, 12   # COCO 관절 번호

WINDOW_SEC = 2.0     # A 기준 높이를 찾는 구간
HOLD_SEC = 0.5       # 쓰러짐 같은 상태가 이만큼 이어져야 확정
DROP = 0.15          # A 엉덩이가 내려간 정도 (화면 높이 비율)
ANGLE = 60           # B 몸통 기울기 (도)
RATIO = 1.0          # C 박스 가로 / 세로
NEED = 2             # 3개 중 몇 개가 맞아야 하는지


def frame_features(person):
    """사람 1명 → 엉덩이 높이 · 몸통 기울기 · 박스 비율 (관절이 안 보이면 None)"""
    if not person:
        return None

    kpts = person["kpts"]
    joints = [kpts[i] for i in (L_SHOULDER, R_SHOULDER, L_HIP, R_HIP)]
    if any(c < KPT_CONF for _, _, c in joints):
        return None

    shoulder_x = (kpts[L_SHOULDER][0] + kpts[R_SHOULDER][0]) / 2
    shoulder_y = (kpts[L_SHOULDER][1] + kpts[R_SHOULDER][1]) / 2
    hip_x = (kpts[L_HIP][0] + kpts[R_HIP][0]) / 2
    hip_y = (kpts[L_HIP][1] + kpts[R_HIP][1]) / 2
    angle = math.degrees(math.atan2(abs(hip_x - shoulder_x), abs(hip_y - shoulder_y)))

    x1, y1, x2, y2 = person["box"]
    ratio = (x2 - x1) / max(y2 - y1, 1e-6)
    return {"hip_y": hip_y, "angle": angle, "ratio": ratio}


class FallJudge:
    """
    카메라 1대의 최근 프레임을 기억하면서 프레임이 올 때마다 판정
    - t : 영상 안의 시간(초) → 보내는 속도와 상관없이 같은 결과
    - t 가 앞 프레임보다 작아지면 새 영상이 시작된 것 → 앞 영상의 기억을 지우고 처음부터 봄
    - arrived_at : 프레임이 도착한 실제 시각 (정지까지 걸린 시간 계산용, 없어도 됨)
    """

    def __init__(self):
        self.reset()

    def reset(self):
        """기억을 모두 지우고 처음 상태로"""
        self.last_t = None           # 바로 앞 프레임의 영상 시간
        self.hips = deque()          # (t, hip_y) 최근 WINDOW_SEC 초
        self.run_start_t = None      # 쓰러짐 같은 프레임이 시작된 영상 시간
        self.run_start_at = None     # 그 프레임이 도착한 실제 시각

    def add(self, t, person, arrived_at=None):
        """프레임 1장 → {"score", "fall", "run_start_at"} (관절이 안 보이면 None)"""
        if self.last_t is not None and t < self.last_t:
            self.reset()
        self.last_t = t

        feat = frame_features(person)
        if feat is None:
            return None

        self.hips.append((t, feat["hip_y"]))
        while t - self.hips[0][0] > WINDOW_SEC:
            self.hips.popleft()
        top = min(y for _, y in self.hips)

        hits = [
            feat["hip_y"] - top > DROP,
            feat["angle"] > ANGLE,
            feat["ratio"] > RATIO,
        ]
        score = sum(hits) / 3

        if sum(hits) >= NEED:
            if self.run_start_t is None:
                self.run_start_t, self.run_start_at = t, arrived_at
        else:
            self.run_start_t = self.run_start_at = None

        fall = self.run_start_t is not None and t - self.run_start_t >= HOLD_SEC
        return {"score": score, "fall": fall, "run_start_at": self.run_start_at}
