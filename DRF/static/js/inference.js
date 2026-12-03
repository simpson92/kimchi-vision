document.addEventListener("DOMContentLoaded", function () {
    const imageInput = document.getElementById("imageInput");
    const fileBtn = document.getElementById("fileBtn");
    const inferBtn = document.getElementById("inferBtn");
    const inferHint = document.getElementById("inferHint");

    const imagePreview = document.getElementById("imagePreview");
    const imagePlaceholder = document.getElementById("imagePlaceholder");
    const fileName = document.getElementById("fileName");
    const resultBox = document.getElementById("resultBox");

    let isLoggedIn = false;

    // 0~1 값을 % 로 표시
    function toPercent(value) {
        return `${(Number(value || 0) * 100).toFixed(1)}%`;
    }

    // ------------------------------
    // ② 버튼 켜고 끄기
    // - 로그인 했고, 이미지를 불러왔을 때만 사용 가능
    // ------------------------------
    function updateInferButton() {
        const hasImage = imageInput.files.length > 0;
        inferBtn.disabled = !(isLoggedIn && hasImage);

        if (!isLoggedIn) {
            inferHint.textContent = "로그인 후 AI 추론을 사용할 수 있습니다.";
        } else if (!hasImage) {
            inferHint.textContent = "파일 불러오기로 이미지를 먼저 선택해주세요.";
        } else {
            inferHint.textContent = "";
        }
    }

    // auth.js 에서 로그인 상태가 바뀌면 받음
    document.addEventListener("auth:changed", function (e) {
        isLoggedIn = e.detail.isAuthenticated;
        updateInferButton();
    });

    // ------------------------------
    // ⑤ 파일 불러오기 → 숨겨둔 파일 선택창 열기
    // ------------------------------
    fileBtn.addEventListener("click", function () {
        imageInput.click();
    });

    // ------------------------------
    // ① 자리에 미리보기
    // ------------------------------
    imageInput.addEventListener("change", function () {
        const file = imageInput.files[0];

        if (!file) {
            imagePreview.style.display = "none";
            imagePlaceholder.style.display = "block";
            fileName.textContent = "";
            updateInferButton();
            return;
        }

        const reader = new FileReader();
        reader.onload = function (event) {
            imagePreview.src = event.target.result;
            imagePreview.style.display = "block";
            imagePlaceholder.style.display = "none";
        };
        reader.readAsDataURL(file);

        fileName.textContent = file.name;

        // 새 이미지를 불러오면 이전 결과는 지움
        resultBox.innerHTML = `<p class="muted">AI 추론 버튼을 눌러주세요.</p>`;
        updateInferButton();
    });

    // ------------------------------
    // 결과 표시
    // ------------------------------
    function renderResult(data) {
        const detections = data.detections || [];

        const badge = data.is_defect
            ? `<span class="badge badge-ng">이물 검출</span>`
            : `<span class="badge badge-ok">정상</span>`;

        const detectionItems = detections
            .map((d) => `<li>${d.label || "-"} (${toPercent(d.confidence)})</li>`)
            .join("");

        resultBox.innerHTML = `
            <p>${badge}</p>
            <p><strong>신뢰도:</strong> ${toPercent(data.confidence)}</p>
            <p><strong>검출 수:</strong> ${detections.length}개</p>
            ${detectionItems ? `<ul class="detection-list">${detectionItems}</ul>` : ""}
            <p class="muted">파일: ${data.file_name} (${data.width} × ${data.height})</p>
            <p class="muted">모델: ${data.model_name} · 분석 시간 ${data.inference_ms} ms</p>
        `;
    }

    // ------------------------------
    // ② AI 추론
    // POST /inspections/api/inference/
    // ------------------------------
    inferBtn.addEventListener("click", async function () {
        const file = imageInput.files[0];

        if (!file) {
            alert("파일 불러오기로 이미지를 먼저 선택해주세요.");
            return;
        }

        inferBtn.disabled = true;
        inferBtn.textContent = "추론 중...";
        resultBox.innerHTML = `<p class="muted">AI 추론 중입니다...</p>`;

        try {
            const formData = new FormData();
            formData.append("image", file);

            // FormData 를 보내면 axios 가 multipart/form-data
            const response = await api.post("/inspections/api/inference/", formData);

            renderResult(response.data);
        } catch (error) {
            console.error("AI 추론 실패:", error.response?.data || error);
            resultBox.innerHTML = `<p class="error-text">추론 실패: ${getErrorMessage(error)}</p>`;
        } finally {
            inferBtn.textContent = "AI 추론";
            updateInferButton();
        }
    });
});