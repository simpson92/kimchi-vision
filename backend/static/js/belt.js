document.addEventListener("DOMContentLoaded", function () {
    // ------------------------------
    // 컨베이어 벨트 상태 (S4 쓰러짐 → 라인 정지)
    // 상태   GET  /safety/api/line/         2초마다 → 라즈베리파이 화면과 같은 값
    // 재가동 POST /safety/api/line/resume/  관리자만
    // ------------------------------
    const beltBox = document.getElementById("beltBox");
    const beltNoteText = document.getElementById("beltNoteText");
    const beltResumeBtn = document.getElementById("beltResumeBtn");

    const LINE_POLL_MS = 2000;

    let isLoggedIn = false;
    let isStaff = false;
    let isResuming = false;
    let requestNo = 0;      // 늦게 도착한 옛 응답을 버리기 위한 번호

    // state : RUNNING(가동) · STOPPED(정지) · UNKNOWN(확인 안 됨)
    function renderBelt(state, note = "") {
        beltBox.dataset.state = state;
        beltNoteText.textContent = note;
        beltResumeBtn.style.display = state === "STOPPED" && isStaff ? "block" : "none";
    }

    async function loadLine() {
        if (!isLoggedIn || isResuming || document.hidden) return;

        const mine = ++requestNo;
        try {
            const response = await api.get("/safety/api/line/", { timeout: 5000 });
            if (mine === requestNo) renderBelt(response.data.status);
        } catch (error) {
            if (mine !== requestNo) return;
            console.error("벨트 상태 확인 실패:", error.response?.data || error);
            renderBelt("UNKNOWN", "확인 안 됨");
        }
    }

    async function handleBeltResumeBtnClick() {
        if (!confirm("현장을 확인했나요? 벨트를 다시 가동합니다.")) return;

        isResuming = true;
        requestNo++;        // 재가동 전에 보낸 상태 확인의 응답은 버림
        beltResumeBtn.disabled = true;

        try {
            await api.post("/safety/api/line/resume/");
        } catch (error) {
            console.error("재가동 실패:", error.response?.data || error);
            alert("재가동 실패: " + getErrorMessage(error));
        } finally {
            isResuming = false;
            beltResumeBtn.disabled = false;
            loadLine();
        }
    }

    // auth.js 에서 로그인 상태가 바뀌면 받음
    function handleAuthChanged(e) {
        isLoggedIn = e.detail.isAuthenticated;
        isStaff = e.detail.isStaff;
        requestNo++;
        if (isLoggedIn) {
            loadLine();
        } else {
            renderBelt("UNKNOWN", "로그인 필요");
        }
    }

    beltResumeBtn.addEventListener("click", handleBeltResumeBtnClick);
    document.addEventListener("auth:changed", handleAuthChanged);
    document.addEventListener("visibilitychange", loadLine);   // 다른 탭에서 돌아오면 바로 확인
    setInterval(loadLine, LINE_POLL_MS);
});
