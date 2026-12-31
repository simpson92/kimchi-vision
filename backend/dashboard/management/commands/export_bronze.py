import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers.json import DjangoJSONEncoder

from inspections.models import (
    InspectionJob,
    InferenceEvent,
    DetectionResult,
)
from dashboard.models import LakehouseRaw

# 더 이상 상태가 바뀌지 않는 검사 (대기 · 실행 중인 검사는 끝난 뒤에 추가)
FINISHED = [InspectionJob.Status.SUCCESS, InspectionJob.Status.FAILED]


def bronze_load(file_path):
    """
    [Bronze 파일 읽기] {id: 줄 내용}
    - 쓰는 도중 꺼져서 마지막 줄이 잘렸으면 그 줄만 잘라 냄 (다음 추가 때 다시 들어감)
    """
    if not file_path.exists():
        return {}

    data = file_path.read_bytes()
    if data and not data.endswith(b"\n"):
        data = data[:data.rfind(b"\n") + 1]
        file_path.write_bytes(data)

    rows = (json.loads(line) for line in data.decode("utf-8").split("\n") if line)
    return {row["id"]: row for row in rows}


class Command(BaseCommand):
    help = "Append new PostgreSQL records to Bronze JSONL files"

    def handle(self, *args, **options):
        """
        새 기록만 파일 뒤에 추가 (이미 적힌 줄은 고치거나 지우지 않음)
        - "마지막 번호보다 큰 것"이 아니라 "파일에 없는 번호"를 고름
          → 검사 2건이 동시에 돌 때 늦게 끝난 작은 번호를 놓치지 않음
        """
        bronze_dir = settings.BASE_DIR / "lakehouse" / "bronze"
        bronze_dir.mkdir(parents=True, exist_ok=True)

        datasets = {
            "inspection_jobs": InspectionJob.objects.filter(status__in=FINISHED),
            "inference_events": InferenceEvent.objects.all(),
            "detection_results": DetectionResult.objects.all(),
            "lakehouse_raw": LakehouseRaw.objects.all(),
        }

        saved = {
            name: bronze_load(bronze_dir / f"{name}.jsonl")
            for name in datasets
        }
        self.check_same_db(saved["inference_events"])

        for name, queryset in datasets.items():
            # 끝나기 전에 적힌 검사(옛 방식으로 만든 파일)는 끝난 내용으로 한 번 더 추가 → Silver 가 마지막 줄을 씀
            done_ids = {
                pk for pk, row in saved[name].items()
                if name != "inspection_jobs" or row["status"] in FINISHED
            }
            lines = [
                json.dumps(row, cls=DjangoJSONEncoder, ensure_ascii=False) + "\n"
                for row in queryset.order_by("pk").values().iterator()
                if row["id"] not in done_ids
            ]

            with (bronze_dir / f"{name}.jsonl").open("a", encoding="utf-8") as file:
                file.write("".join(lines))

            self.stdout.write(
                self.style.SUCCESS(
                    f"{name}: {len(lines)} records added"
                )
            )

        self.stdout.write(
            self.style.SUCCESS("Bronze export completed.")
        )

    def check_same_db(self, events):
        """DB 를 새로 만들면 번호가 1부터 다시 시작해 옛 파일과 섞임 → 겹치지 않는 event_id 로 확인하고 멈춤"""
        if not events:
            return

        last_id = max(events)
        if not InferenceEvent.objects.filter(pk=last_id, event_id=events[last_id]["event_id"]).exists():
            raise CommandError(
                "Bronze 파일이 지금 DB 의 기록이 아닙니다. "
                "lakehouse 폴더의 이름을 바꿔 보관한 뒤 다시 실행하세요."
            )
