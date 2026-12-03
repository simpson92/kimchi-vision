from collections import Counter

from inspections.models import InferenceAttempt

from .models import InspectionMart


def build_mart(attempt: InferenceAttempt) -> InspectionMart:
    """
    [마트 만들기] 추론 시도 1건 → 검사 마트 1줄

    - 여러 테이블(추론 시도 · User · Device · AI · 추론 결과 · 상세 결과)의 값을
      한 줄로 펼쳐서 저장합니다.
    - 같은 시도로 다시 부르면 새로 만들지 않고 덮어씁니다. (update_or_create)
    - 실패한 시도는 결과 쪽 컬럼이 전부 NULL 입니다.
    """

    # 추론 결과 (실패한 시도에는 없음)
    result = getattr(attempt, "result", None)

    label_counts = None
    top_label = None
    if result is not None:
        counts = Counter(result.boxes.values_list("label", flat=True))
        label_counts = dict(counts)
        top_label = counts.most_common(1)[0][0] if counts else None  # 박스 0개면 NULL

    mart, _ = InspectionMart.objects.update_or_create(
        attempt=attempt,
        defaults={
            "requested_at": attempt.requested_at,
            "username": attempt.user.username,
            "device_code": attempt.device.code,
            "device_type": attempt.device.type,
            "model_key": attempt.ai_model.model_key,
            "conf_threshold": attempt.ai_model.conf,
            "status": attempt.status,
            "error_message": attempt.error_message,
            "decision": result.decision if result else None,
            "max_confidence": result.confidence if result else None,
            "box_count": result.box_count if result else None,
            "inference_ms": result.inference_ms if result else None,
            "label_counts": label_counts,
            "top_label": top_label,
        },
    )
    return mart