import json

from django.conf import settings
from django.core.management.base import BaseCommand
from django.core.serializers.json import DjangoJSONEncoder

from inspections.models import (
    InspectionJob,
    InferenceEvent,
    DetectionResult,
)
from dashboard.models import LakehouseRaw


class Command(BaseCommand):
    help = "Export PostgreSQL data to Bronze JSONL files"

    def handle(self, *args, **options):
        bronze_dir = settings.BASE_DIR / "lakehouse" / "bronze"
        bronze_dir.mkdir(parents=True, exist_ok=True)

        datasets = {
            "inspection_jobs": InspectionJob,
            "inference_events": InferenceEvent,
            "detection_results": DetectionResult,
            "lakehouse_raw": LakehouseRaw,
        }

        for name, model in datasets.items():
            file_path = bronze_dir / f"{name}.jsonl"
            queryset = model.objects.order_by("pk").values()

            count = 0

            with file_path.open("w", encoding="utf-8") as file:
                for row in queryset.iterator():
                    file.write(
                        json.dumps(
                            row,
                            cls=DjangoJSONEncoder,
                            ensure_ascii=False,
                        ) + "\n"
                    )
                    count += 1

            self.stdout.write(
                self.style.SUCCESS(
                    f"{name}: {count} records exported"
                )
            )

        self.stdout.write(
            self.style.SUCCESS("Bronze export completed.")
        )