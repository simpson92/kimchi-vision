document.addEventListener("DOMContentLoaded", function () {
    const imageInput = document.getElementById("imageInput");
    const fileBtn = document.getElementById("fileBtn");
    const cameraBtn = document.getElementById("cameraBtn");
    const inferBtn = document.getElementById("inferBtn");
    const inferHintText = document.getElementById("inferHintText");

    const imagePreviewImg = document.getElementById("imagePreviewImg");
    const imagePlaceholderText = document.getElementById("imagePlaceholderText");
    const fileNameText = document.getElementById("fileNameText");
    const resultBox = document.getElementById("resultBox");

    const mainHeadlineText = document.getElementById("mainHeadlineText");

    let isLoggedIn = false;
    let isInferring = false;   // 검사 중이면 true → 사진 바꾸기 · 다시 누르기를 막음

    // 0~1 값을 % 로 표시
    function formatPercent(value) {
        return `${(Number(value || 0) * 100).toFixed(1)}%`;
    }

    // ------------------------------
    // M2 버튼 켜고 끄기
    // - 로그인 했고, 이미지를 불러왔을 때만 사용 가능
    // - 검사 중에는 M5 파일 불러오기도 같이 끔 → 앞 사진의 결과가 새 사진 밑에 뜨지 않게
    // ------------------------------
    function updateInferBtn() {
        const hasImage = imageInput.files.length > 0;
        inferBtn.disabled = isInferring || !(isLoggedIn && hasImage);
        fileBtn.disabled = isInferring;
        cameraBtn.disabled = isInferring || !isLoggedIn;   // 카메라는 이미지를 안 골라도 됨

        if (isInferring) {
            inferHintText.textContent = "검사가 끝나면 다른 이미지를 고를 수 있습니다.";
        } else if (!isLoggedIn) {
            inferHintText.textContent = "로그인 후 AI 추론을 사용할 수 있습니다.";
        } else if (!hasImage) {
            inferHintText.textContent = "파일을 불러오거나 카메라로 촬영해주세요.";
        } else {
            inferHintText.textContent = "";
        }
    }

    // auth.js 에서 로그인 상태가 바뀌면 받음
    function handleAuthChanged(e) {
        isLoggedIn = e.detail.isAuthenticated;
        updateInferBtn();
    }

    document.addEventListener("auth:changed", handleAuthChanged);

    // ------------------------------
    // M5 파일 불러오기 → 숨겨둔 파일 선택창 열기
    // ------------------------------
    function handleFileBtnClick() {
        imageInput.click();
    }

    fileBtn.addEventListener("click", handleFileBtnClick);

    // 미리보기 비우기 (파일 선택을 취소했거나 새로 촬영할 때)
    function clearPreview() {
        imagePreviewImg.style.display = "none";
        imagePlaceholderText.style.display = "block";
        fileNameText.textContent = "";
    }

    // ------------------------------
    // M1 자리에 미리보기
    // ------------------------------
    function handleImageInputChange() {
        const file = imageInput.files[0];

        if (!file) {
            clearPreview();
            updateInferBtn();
            return;
        }

        const reader = new FileReader();
        reader.onload = function (event) {
            imagePreviewImg.src = event.target.result;
            imagePreviewImg.style.display = "block";
            imagePlaceholderText.style.display = "none";
        };
        reader.readAsDataURL(file);

        fileNameText.textContent = file.name;

        // 새 이미지를 불러오면 이전 결과는 지움
        renderMessage("AI 추론 버튼을 눌러주세요.");
        updateInferBtn();
    }

    imageInput.addEventListener("change", handleImageInputChange);

    // ------------------------------
    // 결과 표시
    // 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X)
    // → 파일 이름에 HTML 태그가 들어 있어도 글자 그대로 보임
    // ------------------------------

    // 글자가 든 요소 하나 만들기 (className 이 있으면 붙임)
    function createTextElement(tag, text, className = "") {
        const element = document.createElement(tag);
        element.textContent = text;
        if (className) element.className = className;
        return element;
    }

    // 맨 위 한 줄 : count 가 있으면 그 글자만 빨갛게 (예: "이물 6개를 찾았어요")
    const DEFAULT_HEADLINE = "김치 사진을 검사해 보세요";

    function renderHeadline(before, count = "", after = "") {
        mainHeadlineText.replaceChildren(before, ...(count ? [createTextElement("em", count)] : []), after);
    }

    // 결과 칸에 안내 문구 한 줄만 보이기
    function renderMessage(text, className = "") {
        renderHeadline(isInferring && !className ? "사진을 살펴보고 있어요" : DEFAULT_HEADLINE);
        resultBox.replaceChildren(createTextElement("p", text, `dash-empty ${className}`.trim()));
    }

    // 숫자 한 칸 : 작은 제목 + 큰 숫자
    function createStatElement(label, value) {
        const div = document.createElement("div");
        div.append(createTextElement("p", label), createTextElement("strong", value));
        return div;
    }

    // 검출한 이물 한 줄 : 이름 · 확신도 막대 · %
    function createDetectionRow(detection) {
        const tr = document.createElement("tr");
        const name = createTextElement("th", CLASS_NAME_KO[detection.class_name] || detection.class_name || "-");
        name.scope = "row";

        const bar = document.createElement("span");
        bar.className = "class-bar";
        bar.style.width = formatPercent(detection.confidence);
        const barCell = document.createElement("td");
        barCell.append(bar);

        tr.append(name, barCell, createTextElement("td", formatPercent(detection.confidence)));
        return tr;
    }

    // ------------------------------
    // 결과 그리기 (I3 상세 응답 기준)
    // job.result : 성공한 검사의 결과 (decision · detections · ai_model …)
    // ------------------------------
    function renderJobResult(job) {
        const result = job.result;
        const isDefect = result.decision === "NG";
        // 확신도가 높은 것부터
        const detections = [...(result.detections || [])].sort((a, b) => b.confidence - a.confidence);

        if (isDefect) {
            renderHeadline("이물 ", `${detections.length}개`, "를 찾았어요");
        } else {
            renderHeadline("이물이 나오지 않았어요");
        }

        const badge = createTextElement("p", isDefect ? "불량 · 이물 검출" : "정상", "result-badge");
        badge.dataset.result = isDefect ? "NG" : "OK";

        const stats = document.createElement("div");
        stats.className = "result-stats";
        stats.append(
            createStatElement("검출 수", `${detections.length}개`),
            createStatElement("신뢰도", detections.length ? formatPercent(result.confidence) : "-"),
            createStatElement("처리 시간", `${(job.duration_ms / 1000).toFixed(1)}초`),
        );

        const elements = [badge, stats];

        if (detections.length > 0) {
            const table = document.createElement("table");
            table.className = "class-table detection-table";
            const tbody = document.createElement("tbody");
            tbody.append(...detections.map(createDetectionRow));
            table.append(tbody);

            const scroll = document.createElement("div");       // 이물이 많으면 이 칸 안에서만 스크롤
            scroll.className = "detection-scroll";
            scroll.append(table);
            elements.push(scroll);
        }

        elements.push(createTextElement(
            "p",
            `파일 ${result.file_name} · 모델 ${result.ai_model.name} (${result.ai_model.version})`,
            "result-meta",
        ));

        resultBox.replaceChildren(...elements);
    }

    // ------------------------------
    // 상태 확인 (polling) : I3 GET /inspections/api/jobs/{job_id}/
    // 첫 확인은 0.3초 뒤, 그다음부터 1초마다 물어보고 SUCCESS · FAILED 가 되면 그 job 을 돌려줌
    // 60번 물어봐도 안 끝나면 null (약 1분)
    // ------------------------------
    const POLL_INTERVAL_MS = 1000;
    const POLL_MAX_COUNT = 60;

    function waitMs(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    async function pollJobStatus(jobId) {
        for (let count = 1; count <= POLL_MAX_COUNT; count++) {
            await waitMs(count === 1 ? 300 : POLL_INTERVAL_MS);   // 첫 확인만 빨리 → 결과가 덜 늦게 보임
            const response = await api.get(`/inspections/api/jobs/${jobId}/`);
            const job = response.data;

            if (job.status === "SUCCESS" || job.status === "FAILED") return job;
            renderMessage(job.status === "RUNNING" ? "AI 검사 중입니다..." : "검사 대기 중입니다...");
        }
        return null;
    }

     // ------------------------------
    // M2 AI 추론 (비동기)
    // 접수 POST /inspections/api/jobs/ → 202 + job_id
    // 상태 GET /inspections/api/jobs/{job_id}/ 를 1초마다 → SUCCESS · FAILED 가 되면 표시
    // ------------------------------
    async function handleInferBtnClick() {
        const file = imageInput.files[0];

        if (!file) {
            alert("파일 불러오기로 이미지를 먼저 선택해주세요.");
            return;
        }

        isInferring = true;
        updateInferBtn();
        inferBtn.textContent = "검사 중...";
        renderMessage("검사 요청을 보내는 중입니다...");

        const clickStart = performance.now();
        console.info(`[inspection] event=infer_clicked file_name=${file.name}`);

        try {
            const formData = new FormData();
            formData.append("image", file);

            // 1️⃣ 접수 : 결과를 기다리지 않고 job_id 만 바로 받음 (202)
            const response = await api.post("/inspections/api/jobs/", formData);
            const jobId = response.data.job_id;
            console.info(`[inspection] event=job_queued job_id=${jobId} duration_ms=${Math.round(performance.now() - clickStart)}`);
            renderMessage("검사 대기 중입니다...");

            // 2️⃣ 상태 확인 (polling)
            const job = await pollJobStatus(jobId);

            if (job === null) {
                console.warn(`[inspection] event=poll_timeout job_id=${jobId} duration_ms=${Math.round(performance.now() - clickStart)}`);
                renderMessage("검사가 오래 걸리고 있습니다. 잠시 후 검사 이력에서 확인해주세요.", "error-text");
                return;
            }

            if (job.status === "FAILED") {
                // error_msg 원문에는 내부 주소 · 예외 내용이 있어서 화면에는 고정 문구만
                console.warn(`[inspection] event=job_failed job_id=${jobId} duration_ms=${Math.round(performance.now() - clickStart)}`);
                renderMessage("검사에 실패했습니다. 잠시 후 다시 시도해주세요.", "error-text");
                return;
            }

            // 3️⃣ 성공 → 결과 표시
            renderJobResult(job);
            console.info(`[inspection] event=result_rendered job_id=${jobId} duration_ms=${Math.round(performance.now() - clickStart)}`);
        } catch (error) {
            console.warn(`[inspection] event=response_failed duration_ms=${Math.round(performance.now() - clickStart)}`);
            console.error("AI 추론 실패:", error.response?.data || error);
            renderMessage("추론 실패: " + getErrorMessage(error), "error-text");
        } finally {
            isInferring = false;
            inferBtn.textContent = "AI 추론";
            updateInferBtn();
        }
    }

    inferBtn.addEventListener("click", handleInferBtnClick);

    // ------------------------------
    // 카메라 촬영 → 검사
    // 요청 POST /camera/api/shots/ → 202 + shot_id
    // 상태 GET /camera/api/shots/{shot_id}/ 를 1초마다 → 사진이 도착하면 job_id 가 생김
    // 그다음은 파일 검사와 똑같이 job_id 로 결과를 기다림
    // ------------------------------
    async function pollShotStatus(shotId) {
        for (let count = 1; count <= POLL_MAX_COUNT; count++) {
            await waitMs(POLL_INTERVAL_MS);
            const response = await api.get(`/camera/api/shots/${shotId}/`);
            const shot = response.data;

            if (shot.job_id !== null || shot.status === "FAILED") return shot;
            renderMessage(shot.status === "WAITING" ? "촬영 프로그램을 기다리는 중입니다..." : "카메라로 촬영 중입니다...");
        }
        return null;
    }

    // 찍은 사진을 미리보기 자리에 표시 (이미지는 로그인 확인이 필요해서 api 로 받음)
    async function showJobImage(jobId) {
        try {
            const response = await api.get(`/inspections/api/jobs/${jobId}/image/`, { responseType: "blob" });
            const url = URL.createObjectURL(response.data);
            imagePreviewImg.onload = () => URL.revokeObjectURL(url);
            imagePreviewImg.src = url;
            imagePreviewImg.style.display = "block";
            imagePlaceholderText.style.display = "none";
            fileNameText.textContent = `카메라 촬영 · 검사 번호 ${jobId}`;
        } catch (error) {
            console.error("촬영 사진 표시 실패:", error);   // 사진이 안 보여도 검사 결과는 계속 기다림
        }
    }

    async function handleCameraBtnClick() {
        isInferring = true;
        imageInput.value = "";   // 앞에서 고른 파일이 남아 있으면 AI 추론이 그 파일을 검사하게 되므로 비움
        clearPreview();
        updateInferBtn();
        cameraBtn.textContent = "촬영 중...";
        renderMessage("촬영을 요청하는 중입니다...");

        const clickStart = performance.now();

        try {
            // 1️⃣ 촬영 요청
            const response = await api.post("/camera/api/shots/");
            const shotId = response.data.shot_id;
            console.info(`[camera] event=shot_requested shot_id=${shotId}`);

            // 2️⃣ 사진이 도착할 때까지 확인
            const shot = await pollShotStatus(shotId);

            if (shot === null || shot.job_id === null) {
                console.warn(`[camera] event=shot_failed shot_id=${shotId}`);
                renderMessage(shot?.error_msg || "사진이 도착하지 않았습니다. 다시 시도해주세요.", "error-text");
                return;
            }

            // 3️⃣ 찍은 사진 표시 + 검사 결과 기다리기
            cameraBtn.textContent = "검사 중...";
            renderMessage("검사 대기 중입니다...");
            showJobImage(shot.job_id);
            const job = await pollJobStatus(shot.job_id);

            if (job === null) {
                renderMessage("검사가 오래 걸리고 있습니다. 잠시 후 검사 이력에서 확인해주세요.", "error-text");
                return;
            }
            if (job.status === "FAILED") {
                renderMessage("검사에 실패했습니다. 잠시 후 다시 시도해주세요.", "error-text");
                return;
            }

            renderJobResult(job);
            console.info(`[camera] event=result_rendered shot_id=${shotId} job_id=${shot.job_id} duration_ms=${Math.round(performance.now() - clickStart)}`);
        } catch (error) {
            console.error("카메라 검사 실패:", error.response?.data || error);
            renderMessage("카메라 검사 실패: " + getErrorMessage(error), "error-text");
        } finally {
            isInferring = false;
            cameraBtn.textContent = "카메라 촬영";
            updateInferBtn();
        }
    }

    cameraBtn.addEventListener("click", handleCameraBtnClick);
});