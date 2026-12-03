const imageInput = document.getElementById("image-input");
const fileName = document.getElementById("file-name");
const uploadButton = document.getElementById("upload-button");
const placeholder = document.getElementById("placeholder");
const preview = document.getElementById("preview");
const inferenceButton = document.getElementById("inference-button");
const result = document.getElementById("result");

let inspectionId = null;

function showResult(message, type) {
    result.textContent = message;
    result.className = "result " + type;
}

imageInput.addEventListener("change", () => {
    const file = imageInput.files[0];
    fileName.textContent = file ? file.name : "선택된 파일 없음";
});

uploadButton.addEventListener("click", async () => {
    const file = imageInput.files[0];
    if (!file) {
        alert("사진을 먼저 선택하세요.");
        return;
    }

    const formData = new FormData();
    formData.append("image", file);

    try {
        const response = await api.post("/kimchi/api/inspections/", formData);
        const data = response.data;

        inspectionId = data.id;
        preview.src = data.image;
        preview.style.display = "block";
        placeholder.style.display = "none";
        inferenceButton.disabled = false;
        result.className = "result";
    } catch (error) {
        showResult("업로드 실패: " + JSON.stringify(error.response?.data || {}), "found");
    }
});

inferenceButton.addEventListener("click", async () => {
    showResult("검사 중...", "info");

    try {
        const response = await api.post(`/kimchi/api/inspections/${inspectionId}/inference/`);
        const data = response.data;

        if (data.has_foreign_object) {
            const names = data.detections.map((d) => `${d.class_name} (${Math.round(d.confidence * 100)}%)`);
            showResult("이물질 발견: " + names.join(", "), "found");
        } else {
            showResult("이물질 없음", "clean");
        }
    } catch (error) {
        showResult("추론 실패: " + (error.response?.data?.detail || "오류"), "found");
    }
});