def run_inference(image_path):
    detections = [
        {
            "class_name": "insect",
            "confidence": 0.91,
            "box": [120, 80, 180, 140],
        },
    ]

    return {
        "has_foreign_object": len(detections) > 0,
        "detections": detections,
    }