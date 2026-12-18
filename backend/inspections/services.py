import hashlib
import logging
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from ai_gateway.services import AIResponseError, AIServerError, ai_server_predict
from dashboard.services import mart_build_for, lakehouse_raw_create

from .metrics import JOB_QUEUE_WAIT, JOB_TOTAL, JOBS_CREATED, JOBS_FINISHED
from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob

logger = logging.getLogger(__name__)

# 웹에서 올린 이미지는 모두 이 장치 1대에서 온 것으로 기록합니다.
WEB_UPLOAD_DEVICE_NAME = "web-upload"

# 판정 규칙 버전 : 아래 inspection_decide() 의 규칙을 바꾸면 이 값도 올립니다. (v1 → v2)
RULE_VERSION = "v1"


class InspectionError(Exception):
    """
    [검사 실패]
    - 실패해도 InspectionJob 은 FAILED 로 DB 에 남아 있습니다. (job 으로 확인 가능)
    - status_code : view 가 그대로 HTTP 응답 코드로 사용
    """

    def __init__(self, job, message, status_code):
        super().__init__(message)
        self.job = job
        self.message = message
        self.status_code = status_code


# ─────────────────────────────────────────────
# 작은 도우미 함수들
# ─────────────────────────────────────────────

def upload_create(image_file):
    """
    [업로드 이미지 저장]
    - media/uploads/연/월/일/랜덤이름.jpg 로 저장 (원래 파일명은 InferenceEvent.file_name 에 따로 기록)
    - 랜덤 이름을 쓰는 이유 : 한글 · 공백 · 같은 이름 파일이 섞여도 덮어쓰지 않게
    - 저장하면서 SHA-256 지문도 계산 (LakehouseRaw.file_sha256)
    """
    image_file.seek(0)
    sha256 = hashlib.sha256(image_file.read()).hexdigest()

    ext = Path(image_file.name).suffix.lower() or ".jpg"
    today = timezone.localdate()
    name = f"uploads/{today:%Y/%m/%d}/{uuid.uuid4().hex}{ext}"

    image_file.seek(0)
    saved_path = default_storage.save(name, image_file)   # 실제로 저장된 경로 (겹치면 Django 가 이름을 바꿔줌)
    return saved_path, sha256


def device_get_web_upload():
    """웹 업로드 장치를 가져오고, 없으면 처음 한 번 만들어 둠"""
    device, _ = Device.objects.get_or_create(
        name=WEB_UPLOAD_DEVICE_NAME,
        defaults={"device_type": Device.DeviceType.UPLOAD},
    )
    return device

class ModelCompatibilityError(Exception):
    """AI 모델 설정 불일치."""
    pass


def ai_model_check_config(name, version, imgsz, conf_threshold):
    """모델 정보와 환경변수 설정의 일치 여부를 검사한다."""
    model_key = f"{name}-{version}"

    if model_key != settings.AI_MODEL_KEY:
        raise ModelCompatibilityError("AI 모델 식별자가 일치하지 않습니다.")

    if imgsz != settings.AI_MODEL_IMGSZ:
        raise ModelCompatibilityError("AI 모델 입력 크기가 일치하지 않습니다.")

    if conf_threshold != settings.AI_MODEL_CONF:
        raise ModelCompatibilityError("AI 모델 신뢰도 설정이 일치하지 않습니다.")


def ai_model_check_registered():
    """현재 실행 모델이 DB에 등록되어 있다면 호환성을 검사한다."""
    name, version = settings.AI_MODEL_KEY.rsplit("-", 1)

    ai_model = AIModel.objects.filter(
        name=name,
        version=version,
    ).first()

    if ai_model is None:
        return

    if not ai_model.is_active:
        raise ModelCompatibilityError("사용 중지된 AI 모델입니다.")

    ai_model_check_config(
        ai_model.name,
        ai_model.version,
        ai_model.imgsz,
        ai_model.conf_threshold,
    )


def ai_model_get_or_create(model_info):
    """AI 모델 설정을 검증하고 기존 모델을 조회하거나 신규 등록한다."""
    # AI 서버 응답이 현재 실행 설정과 일치하는지 검증한다.
    ai_model_check_config(
        model_info["name"],
        model_info["version"],
        model_info["imgsz"],
        model_info["conf_threshold"],
    )

    ai_model, _ = AIModel.objects.get_or_create(
        name=model_info["name"],
        version=model_info["version"],
        defaults={
            "weights_path": model_info["weights_path"],
            "imgsz": model_info["imgsz"],
            "conf_threshold": model_info["conf_threshold"],
        },
    )

    if not ai_model.is_active:
        raise ModelCompatibilityError("사용 중지된 AI 모델입니다.")

    # get_or_create는 기존 레코드의 defaults를 갱신하지 않으므로
    # 실제 DB에 등록된 모델 설정도 별도로 검증한다.
    ai_model_check_config(
        ai_model.name,
        ai_model.version,
        ai_model.imgsz,
        ai_model.conf_threshold,
    )

    return ai_model


def inspection_decide(result):
    """
    [판정 규칙 v1]
    - 이물(is_defect)이 하나라도 있으면 NG, 없으면 OK
    - UNKNOWN 은 아직 규칙이 없습니다. (팀에서 기준이 정해지면 여기에 추가하고 RULE_VERSION 을 v2 로)
    """
    return InferenceEvent.Decision.NG if result["is_defect"] else InferenceEvent.Decision.OK


def to_elapsed_ms(start):
    return int((time.perf_counter() - start) * 1000)


def job_mark_failed(job, message, start):
    """요청을 실패로 기록 (어디서 실패했는지 error_msg 에 남김)"""
    job.status = InspectionJob.Status.FAILED
    job.error_msg = message
    job.duration_ms = to_elapsed_ms(start)
    job.save(update_fields=["status", "error_msg", "duration_ms"])


# ─────────────────────────────────────────────
# 검사 1회 전체 흐름
# ─────────────────────────────────────────────



def inspection_run_ai(job, image_file, file_name, sha256, start):
    """
    [AI 호출 + 결과 저장] 이미 만들어진 Job 하나를 끝까지 처리

    - Worker(inspection_run_queued) 가 호출
    - image_file : 업로드 파일 또는 저장된 파일 (둘 다 seek · read 가능)
    - start : 처리 시간(duration_ms) 계산 기준

    2. AI 서버 호출 .......................... 실패하면 FAILED (+ error_msg) 로 남기고 InspectionError
    3. 결과 저장 (한 번에, 트랜잭션) ......... Event · Detection · Raw 를 만들고 Job 을 SUCCESS 로
    4. 오늘 마트 갱신

    반환 : (event, result)
    """
    # 2️⃣ AI 서버 호출 (DB 트랜잭션 밖에서! 오래 걸리는 외부 호출 동안 DB 를 잡고 있지 않기 위해)
    ai_start = time.perf_counter()
    logger.info("event=ai_request_start job_id=%s", job.pk)
    try:
        result = ai_server_predict(image_file, job_id=job.pk)
    except AIResponseError as error:
        logger.error(
            "event=ai_response_invalid job_id=%s duration_ms=%s error=%s",
            job.pk, to_elapsed_ms(ai_start), error,
        )
        job_mark_failed(job, f"AI 응답 오류: {error}", start)
        raise InspectionError(job, "AI 서버 응답이 올바르지 않습니다. 관리자에게 문의해주세요.", 502) from error
    except AIServerError as error:
        logger.error(
            "event=ai_request_failed job_id=%s duration_ms=%s error=%s",
            job.pk, to_elapsed_ms(ai_start), error,
        )
        job_mark_failed(job, f"AI 서버 오류: {error}", start)
        raise InspectionError(job, "AI 서버에 연결할 수 없습니다. 잠시 후 다시 시도해주세요.", 503) from error

    logger.info(
        "event=ai_response job_id=%s duration_ms=%s inference_ms=%s detections=%s",
        job.pk, to_elapsed_ms(ai_start), result["inference_ms"], len(result["detections"]),
    )

    # 3️⃣ 결과 저장 : 하나라도 실패하면 전부 취소(rollback) → 반쪽짜리 기록이 남지 않음
    db_start = time.perf_counter()
    try:
        with transaction.atomic():
            ai_model = ai_model_get_or_create(result["model"])
            device = device_get_web_upload()

            detections = result["detections"]
            event = InferenceEvent.objects.create(
                job=job,
                ai_model=ai_model,
                device=device,
                decision=inspection_decide(result),
                file_name=file_name[:255],
                detection_count=len(detections),
                # 박스가 없으면 "최고 확신도"가 없으므로 NULL (AI 서버는 0.0 을 줌)
                confidence=result["confidence"] if result["is_defect"] else None,
                rule_version=RULE_VERSION,
            )

            # 박스 여러 개를 쿼리 1번으로 저장 (bulk_create)
            DetectionResult.objects.bulk_create([
                DetectionResult(
                    inference=event,
                    class_id=d["class_id"],
                    class_name=d["label"],
                    x1=d["bbox"][0], y1=d["bbox"][1], x2=d["bbox"][2], y2=d["bbox"][3],
                    confidence=d["confidence"],
                )
                for d in detections
            ])

            # 원본 보관은 dashboard 앱의 일이라 dashboard 의 함수에 맡김
            lakehouse_raw_create(
                event=event,
                device=device,
                object_uri=job.img_path,
                file_sha256=sha256,
                payload=result,
            )

            job.ai_model = ai_model
            job.status = InspectionJob.Status.SUCCESS
            job.duration_ms = to_elapsed_ms(start)
            job.save(update_fields=["ai_model", "status", "duration_ms"])
    except Exception as error:
        # 트랜잭션 안의 저장은 모두 취소됨 → Job 만 FAILED 로 남김
        logger.exception("검사 결과 저장 실패 (job=%s)", job.pk)
        job_mark_failed(job, f"결과 저장 오류: {error}", start)
        raise InspectionError(job, "검사 결과를 저장하지 못했습니다.", 500) from error

    logger.info(
        "event=db_saved job_id=%s duration_ms=%s event_id=%s detections=%s",
        job.pk, to_elapsed_ms(db_start), event.event_id, len(detections),
    )

    # 4️⃣ 오늘 마트 갱신 (실패해도 검사 자체는 성공이므로 로그만 남김)
    try:
        mart_build_for(event.recorded_at)
    except Exception:
        logger.exception("마트 갱신 실패 (event=%s)", event.event_id)

    logger.info(
        "event=job_done job_id=%s status=%s duration_ms=%s",
        job.pk, job.status, to_elapsed_ms(start),
    )
    return event, result


# ─────────────────────────────────────────────
# 비동기 검사 접수 (STEP 5)
# ─────────────────────────────────────────────

def inspection_queue(user, image_file):
    """
    [검사 접수] 이미지 저장 + Job(PENDING) 기록 + Redis 에 작업 등록까지만 하고 바로 돌아감

    1. 이미지 저장 + Job 기록 .... PENDING (INSERT 1번 → 끝나면 이미 DB 에 커밋됨)
    2. Redis 에 job_id 만 등록 ..... 커밋 뒤에 등록해야 Worker 가 Job 을 못 찾는 일이 없음
       실패하면 Job 을 FAILED("작업 등록 실패") 로 남기고 InspectionError(503)

    반환 : job
    """
    from .tasks import inspection_run_task   # tasks.py 가 services 를 import 하므로 여기서 불러옴 (순환 import 방지)

    start = time.perf_counter()

    ai_model_check_registered()

    img_path, _ = upload_create(image_file)
    job = InspectionJob.objects.create(user=user, img_path=img_path)
    JOBS_CREATED.labels(device=WEB_UPLOAD_DEVICE_NAME).inc()   # P2 : 지금은 웹 업로드 1대 (카메라는 라즈베리파이 수업 뒤)
    logger.info("event=job_created job_id=%s img_path=%s", job.pk, img_path)

    try:
        inspection_run_task.delay(job.pk, image_file.name[:255])   # Redis 에는 번호 + 원래 파일명만 보냄
    except Exception as error:
        logger.error(
            "event=task_queue_failed job_id=%s duration_ms=%s error=%s",
            job.pk, to_elapsed_ms(start), error,
        )
        job_mark_failed(job, f"작업 등록 실패: {error}", start)
        raise InspectionError(job, "검사 요청을 접수하지 못했습니다. 잠시 후 다시 시도해주세요.", 503) from error

    logger.info("event=task_queued job_id=%s duration_ms=%s", job.pk, to_elapsed_ms(start))
    return job


def inspection_run_queued(job_id, file_name):
    """
    [검사 실행 · Worker] Redis 에서 꺼낸 job_id 하나를 끝까지 처리

    1. PENDING → RUNNING + started_at ...... 조건부 UPDATE 1번 (PENDING 이 아니면 건너뜀 → 중복 실행 방지)
    2. 저장된 이미지 열기 + SHA-256 계산 .... 접수 때 저장한 media/uploads/... 파일
    3. AI 호출 · 결과 저장 · 마트 ........... inspection_run_ai (동기와 같은 함수)
       실패하면 Job 은 FAILED 로 남음 (Worker 는 죽지 않고 다음 작업으로)
    """
    start = time.perf_counter()

    # 1️⃣ "PENDING 인 것만" RUNNING 으로 바꿈 → 바뀐 줄이 0개면 이미 누가 처리했거나 없는 job
    updated = InspectionJob.objects.filter(
        pk=job_id, status=InspectionJob.Status.PENDING,
    ).update(status=InspectionJob.Status.RUNNING, started_at=timezone.now())
    if updated == 0:
        logger.warning("event=task_skipped job_id=%s reason=not_pending", job_id)
        return

    job = InspectionJob.objects.get(pk=job_id)
    queue_wait_ms = int((job.started_at - job.requested_at).total_seconds() * 1000)
    JOB_QUEUE_WAIT.observe(queue_wait_ms / 1000)   # P4
    logger.info("event=task_started job_id=%s queue_wait_ms=%s", job.pk, queue_wait_ms)

    # 2️⃣ ~ 3️⃣ 저장된 이미지로 AI 처리
    try:
        with default_storage.open(job.img_path, "rb") as image_file:
            sha256 = hashlib.sha256(image_file.read()).hexdigest()
            inspection_run_ai(job, image_file, file_name, sha256, start)
    except InspectionError:
        return   # AI 오류 · 저장 오류는 inspection_run_ai 가 이미 FAILED 로 기록함
    except Exception as error:
        # 파일이 없어졌거나 예상 못 한 오류 → RUNNING 에 멈춰 있지 않게 FAILED 로
        logger.exception("event=task_failed job_id=%s", job.pk)
        job_mark_failed(job, f"작업 실행 오류: {error}", start)
    finally:
        # P4 : 성공 · 실패 모두 기록 (job.status 는 위에서 SUCCESS 또는 FAILED 로 바뀌어 있음)
        JOBS_FINISHED.labels(outcome=job.status.lower()).inc()
        JOB_TOTAL.observe((timezone.now() - job.requested_at).total_seconds())
