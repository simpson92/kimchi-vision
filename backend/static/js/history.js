// ------------------------------
// [SCR-02 내 검사 이력] history.js
// 로그인 확인(A4) → H1 필터 · H2 표 · H3 페이지 (I2) → H4 상세 (I3) · H5 이미지 + 박스 (I4) · H6 삭제 (I5)
// 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X, XSS 방지)
// ------------------------------
document.addEventListener("DOMContentLoaded", function () {
    const histUserNameText = document.getElementById("histUserNameText");
    const histLogoutBtn = document.getElementById("histLogoutBtn");

    const dateFromInput = document.getElementById("dateFromInput");
    const dateToInput = document.getElementById("dateToInput");
    const decisionSelect = document.getElementById("decisionSelect");
    const statusSelect = document.getElementById("statusSelect");
    const searchBtn = document.getElementById("searchBtn");
    const histMessageText = document.getElementById("histMessageText");

    const historyTableBody = document.getElementById("historyTableBody");
    const historyEmptyBox = document.getElementById("historyEmptyBox");
    const prevPageBtn = document.getElementById("prevPageBtn");
    const nextPageBtn = document.getElementById("nextPageBtn");
    const pageText = document.getElementById("pageText");

    const detailBox = document.getElementById("detailBox");
    const detailTitleText = document.getElementById("detailTitleText");
    const detailCloseBtn = document.getElementById("detailCloseBtn");
    const detailCanvas = document.getElementById("detailCanvas");
    const detailImageText = document.getElementById("detailImageText");
    const detailInfoBox = document.getElementById("detailInfoBox");
    const deleteBtn = document.getElementById("deleteBtn");

    const PAGE_SIZE = 20;          // 서버 JobPagination.page_size 와 같은 값
    let currentPage = 1;
    let currentJob = null;         // 지금 상세에 열려 있는 기록 (삭제할 때 사용)
    let currentImageUrl = null;    // blob 임시 주소 (다 쓰면 해제해서 메모리 정리)

    // ------------------------------
    // 작은 도우미 함수들
    // ------------------------------

    // 날짜 → "YYYY-MM-DD" (브라우저 기준 날짜)
    function formatDateText(date) {
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, "0");
        const d = String(date.getDate()).padStart(2, "0");
        return `${y}-${m}-${d}`;
    }

    // "2026-12-04T11:02:31.123+09:00" → "12-04 11:02"
    // 서버가 이미 한국시간(+09:00)으로 주므로 글자만 잘라 씀
    function formatShortTime(isoText) {
        return isoText ? isoText.slice(5, 16).replace("T", " ") : "-";
    }

    // "2026-12-04T11:02:31.123+09:00" → "2026-12-04 11:02:31"
    function formatLongTime(isoText) {
        return isoText ? isoText.slice(0, 19).replace("T", " ") : "-";
    }

    // 0.9123 → "91%" (값이 없으면 "-")
    function formatPercent(value) {
        return value === null || value === undefined ? "-" : Math.round(value * 100) + "%";
    }

    function formatMs(value) {
        return value === null || value === undefined ? "-" : value + "ms";
    }

    // 실패 이유 원문 → 화면용 고정 문구 (원문은 DB · Django admin 에서 확인)
    // 원문 앞부분은 inspections/services.py 의 job_mark_failed 호출과 같음
    function getFailReasonText(errorMsg) {
        if (errorMsg.startsWith("AI 서버 오류")) return "AI 서버에 연결할 수 없어 검사하지 못했습니다.";
        if (errorMsg.startsWith("결과 저장 오류")) return "검사 결과를 저장하지 못했습니다.";
        if (errorMsg.startsWith("작업 등록 실패")) return "검사 요청을 접수하지 못했습니다.";
        if (errorMsg.startsWith("작업 실행 오류")) return "검사 중 오류가 발생했습니다.";
        return "검사에 실패했습니다.";
    }

    const STATUS_TEXT = { SUCCESS: "성공", FAILED: "⚠ 실패", PENDING: "⏳ 대기 중", RUNNING: "⏳ 진행 중" };
    const DECISION_TEXT = { OK: "🟢 OK", NG: "🔴 NG", UNKNOWN: "판정불가" };

    // 표 칸 하나 만들기
    function createCell(text) {
        const td = document.createElement("td");
        td.textContent = text;
        return td;
    }

    // "라벨 값" 한 줄 (상세 정보용)
    function createLabelLineElement(label, value) {
        const p = document.createElement("p");
        const strong = document.createElement("strong");
        strong.textContent = label;
        p.append(strong, " " + value);
        return p;
    }

    // ------------------------------
    // 화면 열릴 때 로그인 확인
    // GET /accounts/api/me/ (A4)
    // ------------------------------
    async function loadAuthCheck() {
        try {
            const response = await api.get("/accounts/api/me/");
            const me = response.data;

            if (!me.is_authenticated) {
                alert("로그인 후 이용할 수 있습니다.");
                location.href = "/";
                return;
            }

            histUserNameText.textContent = me.username;
            // 공통 상단 메뉴 [대시보드] : 관리자에게만
            if (me.is_staff) {
                document.getElementById("histDashboardLink").style.display = "inline-flex";
            }
            loadHistory(1);
        } catch (error) {
            console.error("로그인 확인 실패:", error.response?.data || error);
            alert("로그인 상태를 확인할 수 없습니다.");
            location.href = "/";
        }
    }

    // ------------------------------
    // H1 필터 → 쿼리 값 (null 이면 요청 중단)
    // ------------------------------
    function getFilterParams() {
        if (!dateFromInput.value || !dateToInput.value) {
            alert("시작 날짜와 끝 날짜를 모두 선택해주세요.");
            return null;
        }

        const params = { date_from: dateFromInput.value, date_to: dateToInput.value };
        // "전체"(빈 값)는 아예 안 보냄 → 서버가 거르지 않음
        if (decisionSelect.value) params.decision = decisionSelect.value;
        if (statusSelect.value) params.status = statusSelect.value;
        return params;
    }

    // ------------------------------
    // H2 이력 표 · H3 페이지 (I2)
    // GET /inspections/api/jobs/?date_from=…&date_to=…&decision=…&status=…&page=…
    // ------------------------------
    async function loadHistory(page) {
        const params = getFilterParams();
        if (!params) return;
        params.page = page;

        histMessageText.textContent = "불러오는 중…";

        try {
            const response = await api.get("/inspections/api/jobs/", { params });
            const data = response.data;   // { count, next, previous, results }

            currentPage = page;
            renderHistoryTable(data.results);
            renderPager(data);
            histMessageText.textContent = `총 ${data.count}건`;
        } catch (error) {
            console.error("이력 조회 실패:", error.response?.data || error);
            histMessageText.textContent = "이력 조회 실패: " + getErrorMessage(error);
        }
    }

    function renderHistoryTable(jobs) {
        historyTableBody.replaceChildren();
        historyEmptyBox.style.display = jobs.length === 0 ? "block" : "none";

        for (const job of jobs) {
            const tr = document.createElement("tr");
            tr.className = "history-row";

            const decisionCell = createCell(DECISION_TEXT[job.decision] || "-");

            tr.append(
                createCell(formatShortTime(job.requested_at)),
                createCell(job.file_name || "-"),          // 실패한 기록은 파일명이 없음 → "-"
                createCell(STATUS_TEXT[job.status] || job.status),
                decisionCell,
                createCell(job.detection_count ?? "-"),
                createCell(formatPercent(job.confidence)),
                createCell(formatMs(job.duration_ms)),
            );

            // 🗑 버튼 칸 : 행 클릭(상세 열기)과 겹치지 않게 stopPropagation
            const deleteCell = document.createElement("td");
            const rowDeleteBtn = document.createElement("button");
            rowDeleteBtn.type = "button";
            rowDeleteBtn.className = "btn btn-small icon-btn";
            rowDeleteBtn.textContent = "🗑";
            rowDeleteBtn.title = "기록 삭제";
            rowDeleteBtn.disabled = job.status === "PENDING" || job.status === "RUNNING";   // 대기 · 진행 중은 삭제 불가
            rowDeleteBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                deleteJob(job.job_id);
            });
            deleteCell.append(rowDeleteBtn);
            tr.append(deleteCell);

            // H4 행 누르기 → 상세
            tr.addEventListener("click", function () {
                loadDetail(job.job_id);
            });

            historyTableBody.append(tr);
        }
    }

    function renderPager(data) {
        const totalPages = Math.max(1, Math.ceil(data.count / PAGE_SIZE));
        pageText.textContent = `${currentPage} / ${totalPages}`;
        prevPageBtn.disabled = !data.previous;   // 서버가 이전 페이지 주소를 줄 때만
        nextPageBtn.disabled = !data.next;
    }

    // ------------------------------
    // H4 상세 (I3)
    // GET /inspections/api/jobs/{job_id}/
    // ------------------------------
    async function loadDetail(jobId) {
        try {
            const response = await api.get(`/inspections/api/jobs/${jobId}/`);
            currentJob = response.data;
            renderDetail(currentJob);
            loadDetailImage(currentJob);
        } catch (error) {
            console.error("상세 조회 실패:", error.response?.data || error);
            alert("상세 조회 실패: " + getErrorMessage(error));
        }
    }

    function renderDetail(job) {
        const result = job.result;   // 실패 · 진행 중이면 null
        detailTitleText.textContent = `검사 상세 #${job.job_id}`;

        const lines = [];

        if (result) {
            const badge = document.createElement("span");
            badge.className = result.decision === "NG" ? "badge badge-ng" : "badge badge-ok";
            badge.textContent = result.decision === "NG" ? "이물 검출 (NG)" : `${DECISION_TEXT[result.decision] || result.decision}`;
            const badgeLine = document.createElement("p");
            badgeLine.append(badge);
            lines.push(badgeLine);
        } else {
            lines.push(createLabelLineElement("상태", STATUS_TEXT[job.status] || job.status));
        }

        lines.push(createLabelLineElement("요청", formatLongTime(job.requested_at)));

        if (result) {
            lines.push(
                createLabelLineElement("파일", result.file_name),
                createLabelLineElement("모델", `${result.ai_model.name} (${result.ai_model.version})`),
                createLabelLineElement("규칙", `${result.rule_version} · 처리 ${formatMs(job.duration_ms)}`),
            );

            const detectionText = result.detections.length > 0
                ? result.detections.map((d) => `${d.class_name} ${formatPercent(d.confidence)}`).join(" · ")
                : "없음";
            lines.push(createLabelLineElement("검출", detectionText));
        } else if (job.error_msg) {
            // 실패한 기록은 실패 이유 표시
            // error_msg 원문에는 내부 서버 주소 · 예외 내용이 들어 있어서 화면에는 고정 문구만 보임
            lines.push(createLabelLineElement("실패 이유", getFailReasonText(job.error_msg)));
        }

        detailInfoBox.replaceChildren(...lines);
        deleteBtn.disabled = job.status === "PENDING" || job.status === "RUNNING";
        detailBox.style.display = "block";
        detailBox.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    // ------------------------------
    // H5 상세 이미지 + 검출 박스 (I4)
    // <img src> 에는 토큰(Authorization 헤더)을 붙일 수 없음
    // → api(axios)로 이미지를 blob 으로 받아서 임시 주소를 만든 뒤 canvas 에 그림
    // ------------------------------
    async function loadDetailImage(job) {
        const ctx = detailCanvas.getContext("2d");
        ctx.clearRect(0, 0, detailCanvas.width, detailCanvas.height);
        detailCanvas.style.display = "none";
        detailImageText.textContent = "이미지 불러오는 중…";

        try {
            const response = await api.get(job.image_url, { responseType: "blob" });

            if (currentImageUrl) URL.revokeObjectURL(currentImageUrl);   // 이전 임시 주소 정리
            currentImageUrl = URL.createObjectURL(response.data);

            const img = new Image();
            img.onload = function () {
                drawImageWithBoxes(img, job.result ? job.result.detections : null);   // 실패 · 진행 중이면 null
            };
            img.src = currentImageUrl;
        } catch (error) {
            console.error("이미지 불러오기 실패:", error.response?.status || error);
            detailImageText.textContent = "이미지를 불러올 수 없습니다.";
        }
    }

    // canvas 크기를 원본 이미지 크기로 맞추고 → 이미지 → 박스 순서로 그림
    // bbox 는 원본 픽셀 기준 [x1, y1, x2, y2] 이라서 그대로 그리면 위치가 맞음
    // (화면에서 작게 보이는 건 CSS 가 canvas 전체를 줄여서 보여 주기 때문)
    function drawImageWithBoxes(img, detections) {
        detailCanvas.width = img.naturalWidth;
        detailCanvas.height = img.naturalHeight;

        const ctx = detailCanvas.getContext("2d");
        ctx.drawImage(img, 0, 0);

        // 이미지가 클수록 선 · 글자도 굵게 (4848px 사진에서도 보이도록)
        const scale = Math.max(1, img.naturalWidth / 800);
        ctx.lineWidth = 3 * scale;
        ctx.font = `bold ${14 * scale}px sans-serif`;

        for (const d of detections || []) {
            const [x1, y1, x2, y2] = d.bbox;
            const label = `${d.class_name} ${formatPercent(d.confidence)}`;

            // 박스
            ctx.strokeStyle = "#dc2626";
            ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

            // 라벨 배경 + 글자 (fillText 는 글자로만 그려서 HTML 로 해석되지 않음)
            const textWidth = ctx.measureText(label).width;
            const textHeight = 18 * scale;
            const labelY = Math.max(0, y1 - textHeight);
            ctx.fillStyle = "#dc2626";
            ctx.fillRect(x1, labelY, textWidth + 8 * scale, textHeight);
            ctx.fillStyle = "#ffffff";
            ctx.fillText(label, x1 + 4 * scale, labelY + 14 * scale);
        }

        detailCanvas.style.display = "block";
        // 결과가 없는(실패한) 검사를 "이물 없음"으로 보이지 않게 구분
        if (detections === null) {
            detailImageText.textContent = "검사가 실패해서 검출 결과가 없습니다.";
        } else {
            detailImageText.textContent = detections.length === 0 ? "검출된 이물이 없습니다." : "";
        }
    }

    function closeDetail() {
        detailBox.style.display = "none";
        currentJob = null;
        if (currentImageUrl) {
            URL.revokeObjectURL(currentImageUrl);
            currentImageUrl = null;
        }
    }

    // ------------------------------
    // H6 기록 삭제 (I5) — 실제로는 숨김 (is_hidden = True)
    // DELETE /inspections/api/jobs/{job_id}/
    // ------------------------------
    async function deleteJob(jobId) {
        if (!confirm("이 검사 기록과 이미지를 삭제합니다. 되돌릴 수 없습니다.")) return;

        try {
            await api.delete(`/inspections/api/jobs/${jobId}/`);   // 성공 : 204 (본문 없음)
            if (currentJob && currentJob.job_id === jobId) closeDetail();
            loadHistory(currentPage);
        } catch (error) {
            // 409 진행 중 · 403 남의 기록 · 404 없음 → 서버 메시지 그대로
            console.error("삭제 실패:", error.response?.data || error);
            alert("삭제 실패: " + getErrorMessage(error));
        }
    }

    // ------------------------------
    // 이벤트 연결
    // ------------------------------
    function handleSearchBtnClick() {
        closeDetail();
        loadHistory(1);   // 조건이 바뀌면 1페이지부터
    }

    searchBtn.addEventListener("click", handleSearchBtnClick);
    prevPageBtn.addEventListener("click", function () { loadHistory(currentPage - 1); });
    nextPageBtn.addEventListener("click", function () { loadHistory(currentPage + 1); });
    detailCloseBtn.addEventListener("click", closeDetail);
    deleteBtn.addEventListener("click", function () {
        if (currentJob) deleteJob(currentJob.job_id);
    });

    async function handleHistLogoutBtnClick() {
        await fetchAuthLogout();
        location.href = "/";
    }
    histLogoutBtn.addEventListener("click", handleHistLogoutBtnClick);

    // 토큰 만료 (api.js 가 보냄)
    document.addEventListener("auth:expired", function () {
        alert("로그인이 만료되었습니다. 다시 로그인해주세요.");
        location.href = "/";
    });

    // ------------------------------
    // 시작 : 기간 기본값 최근 7일 (서버 기본값과 같음) → 로그인 확인 → 목록
    // ------------------------------
    const today = new Date();
    const weekAgo = new Date();
    weekAgo.setDate(today.getDate() - 6);   // 오늘 포함 7일
    dateFromInput.value = formatDateText(weekAgo);
    dateToInput.value = formatDateText(today);

    startSessionTimer(document.getElementById("histSessionTimerText"));
    loadAuthCheck();
});
