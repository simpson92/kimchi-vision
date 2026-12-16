import os
from pathlib import Path


# ------------------------------------------------------------
# 경로
# ai_service/app/config.py 기준으로 위로 올라가서 AI 폴더의 모델을 찾습니다.
# a_z/
# ├── ai_service/app/config.py  ← 여기
# └── AI/detection-model/models/final/final_best.pt
# ------------------------------------------------------------
AI_DIR = Path(__file__).resolve().parent.parent      # a_z/ai_service
REPO_DIR = AI_DIR.parent                             # a_z

DEFAULT_MODEL_PATH = (
    REPO_DIR / "AI" / "detection-model" / "models" / "bundle" / "bundle02_B_best.pt"
)

# 환경변수 MODEL_PATH 가 있으면 그 경로를 사용 (나중에 k8s 배포할 때 편함)
MODEL_PATH = Path(
    os.getenv("AI_MODEL_PATH", os.getenv("MODEL_PATH", DEFAULT_MODEL_PATH))
)

# 모델 이름 · 버전 (DRF 의 AIModel 테이블에 name + version 으로 기록됩니다)
# 새로 학습한 모델로 바꾸면 MODEL_VERSION 만 바꾸면 DB 에 새 버전이 자동 등록됩니다.
MODEL_NAME = os.getenv("AI_MODEL_KEY", "kimchi-yolo11-bundle02_B")
MODEL_BASE_NAME, MODEL_VERSION = MODEL_NAME.rsplit("-", 1)

# DB 에 기록할 가중치 경로 : 저장소 안이면 저장소 기준 상대경로, 밖이면 절대경로
try:
    WEIGHTS_PATH_LABEL = MODEL_PATH.resolve().relative_to(REPO_DIR).as_posix()
except ValueError:
    WEIGHTS_PATH_LABEL = str(MODEL_PATH)

# ------------------------------------------------------------
# 추론 설정 (detection-model README 의 Final Model 기준)
# ------------------------------------------------------------
ROI_CFG_PATH = Path(os.getenv("ROI_CFG_PATH", AI_DIR / "configs" / "roi.yaml"))
IMGSZ = int(os.getenv("AI_MODEL_IMGSZ", "1280"))
CONF = float(os.getenv("AI_MODEL_CONF", "0.25"))

# 검출되어도 "이물"로 판정하지 않을 클래스
# 팀 기준이 정해지면 여기에 추가합니다. 예) {"green_onion_pepper"}
NOT_DEFECT_CLASSES: set[str] = set()

# 업로드 최대 용량 (DRF 와 같은 10MB)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024