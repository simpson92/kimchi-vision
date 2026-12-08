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
        showMessage("AI 추론 버튼을 눌러주세요.");
        updateInferButton();
    });

    // ------------------------------
    // 결과 표시
    // 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X)
    // → 파일 이름에 HTML 태그가 들어 있어도 글자 그대로 보임
    // ------------------------------

    // <p> 한 줄 만들기 (className 이 있으면 붙임)
    function makeLine(text, className = "") {
        const p = document.createElement("p");
        p.textContent = text;
        if (className) p.className = className;
        return p;
    }

    // <p><strong>라벨</strong> 값</p>
    function makeLabelLine(label, value) {
        const p = document.createElement("p");
        const strong = document.createElement("strong");
        strong.textContent = label;
        p.append(strong, " " + value);
        return p;
    }

    // 결과 칸에 안내 문구 한 줄만 보이기
    function showMessage(text, className = "muted") {
        resultBox.replaceChildren(makeLine(text, className));
    }

    function renderResult(data) {
        const detections = data.detections || [];

        const badge = document.createElement("span");
        badge.className = data.is_defect ? "badge badge-ng" : "badge badge-ok";
        badge.textContent = data.is_defect ? "이물 검출" : "정상";
        const badgeLine = document.createElement("p");
        badgeLine.append(badge);

        const lines = [
            badgeLine,
            makeLabelLine("신뢰도:", toPercent(data.confidence)),
            makeLabelLine("검출 수:", `${detections.length}개`),
        ];

        if (detections.length > 0) {
            const list = document.createElement("ul");
            list.className = "detection-list";
            for (const d of detections) {
                const li = document.createElement("li");
                li.textContent = `${d.label || "-"} (${toPercent(d.confidence)})`;
                list.append(li);
            }
            lines.push(list);
        }

        lines.push(
            makeLine(`파일: ${data.file_name} (${data.width} × ${data.height})`, "muted"),
            makeLine(`모델: ${data.model_name} · 분석 시간 ${data.inference_ms} ms`, "muted"),
        );

        resultBox.replaceChildren(...lines);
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
        showMessage("AI 추론 중입니다...");

        try {
            const formData = new FormData();
            formData.append("image", file);

            // FormData 를 보내면 axios 가 multipart/form-data
            // 추론만 20초 : Django 가 AI 서버를 15초 기다리므로(settings.AI_SERVER_TIMEOUT) 그보다 길게
            const response = await api.post("/inspections/api/inference/", formData, { timeout: 20000 });

            renderResult(response.data);
        } catch (error) {
            console.error("AI 추론 실패:", error.response?.data || error);
            showMessage("추론 실패: " + getErrorMessage(error), "error-text");
        } finally {
            inferBtn.textContent = "AI 추론";
            updateInferButton();
        }
    });
});