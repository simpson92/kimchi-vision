import pandas as pd


def load_operational_data(silver_dir):
    jobs = pd.read_parquet(
        silver_dir / "inspection_jobs.parquet"
    )

    events = pd.read_parquet(
        silver_dir / "inference_events.parquet"
    )

    detections = pd.read_parquet(
        silver_dir / "detection_results.parquet"
    )

    # 1. 성공한 검사 기록 선택
    jobs = jobs.loc[
        jobs["status"] == "SUCCESS"
    ]

    # 2. 해당 검사의 Event 선택
    events = events.loc[
        events["job_id"].isin(jobs["id"])
    ].copy()

    # 3. 해당 Event의 Detection 선택
    detections = detections.loc[
        detections["inference_id"].isin(events["id"])
    ].copy()

    return events, detections