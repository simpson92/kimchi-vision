// ------------------------------
// [SCR-03 대시보드] dashboard.js
// 관리자 확인(A4) → S1 · S2 · S3 호출 → 카드 · 그래프 표시
// 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X)
// ------------------------------
document.addEventListener("DOMContentLoaded", function () {
    const dashUserNameText = document.getElementById("dashUserNameText");
    const dashLogoutBtn = document.getElementById("dashLogoutBtn");

    const periodSelect = document.getElementById("periodSelect");
    const dateFromInput = document.getElementById("dateFromInput");
    const dateToInput = document.getElementById("dateToInput");
    const searchBtn = document.getElementById("searchBtn");
    const periodText = document.getElementById("periodText");
    const dashMessageText = document.getElementById("dashMessageText");

    const jobCountCard = document.getElementById("jobCountCard");
    const defectRateCard = document.getElementById("defectRateCard");
    const failureRateCard = document.getElementById("failureRateCard");
    const detectionCountCard = document.getElementById("detectionCountCard");

    const dailyChart = document.getElementById("dailyChart");
    const dailyEmptyText = document.getElementById("dailyEmptyText");
    const classChart = document.getElementById("classChart");
    const classEmptyText = document.getElementById("classEmptyText");

    // 다시 조회할 때 이전 그래프를 지우기 위해 보관
    let dailyChartObj = null;
    let classChartObj = null;

    // 관리자가 아니면 알림 후 메인으로
    // (요청 3개가 동시에 실패해도 알림은 1번만)
    let isLeaving = false;
    function goToMain(message) {
        if (isLeaving) return;
        isLeaving = true;
        alert(message);
        location.href = "/";
    }

    // ------------------------------
    // 화면 열릴 때 관리자 확인
    // GET /accounts/api/me/ (A4)
    // ------------------------------
    async function loadAdminCheck() {
        try {
            const response = await api.get("/accounts/api/me/");
            const me = response.data;

            if (!me.is_authenticated) {
                goToMain("로그인 후 이용할 수 있습니다.");
                return;
            }
            if (!me.is_staff) {
                goToMain("관리자만 사용할 수 있습니다.");
                return;
            }

            dashUserNameText.textContent = me.username;
            loadDashboard();
        } catch (error) {
            console.error("관리자 확인 실패:", error.response?.data || error);
            goToMain("로그인 상태를 확인할 수 없습니다.");
        }
    }

    // ------------------------------
    // 날짜 → "YYYY-MM-DD" (브라우저 기준 날짜)
    // ------------------------------
    function formatDateText(date) {
        const y = date.getFullYear();
        const m = String(date.getMonth() + 1).padStart(2, "0");
        const d = String(date.getDate()).padStart(2, "0");
        return `${y}-${m}-${d}`;
    }

    // ------------------------------
    // D1 기간 → 쿼리 값 (null 이면 요청 중단)
    // 7일: 아무것도 안 보냄 (서버 기본값)
    // ------------------------------
    function getPeriodParams() {
        const period = periodSelect.value;

        if (period === "30") {
            const today = new Date();
            const from = new Date();
            from.setDate(today.getDate() - 29);
            return { date_from: formatDateText(from), date_to: formatDateText(today) };
        }

        if (period === "custom") {
            if (!dateFromInput.value || !dateToInput.value) {
                alert("시작 날짜와 끝 날짜를 모두 선택해주세요.");
                return null;
            }
            return { date_from: dateFromInput.value, date_to: dateToInput.value };
        }

        return {};
    }

    // 비율: null 이면 "N/A"
    function formatRate(value) {
        return value === null || value === undefined ? "N/A" : value + "%";
    }

    // ------------------------------
    // D2 숫자 카드 (S1)
    // ------------------------------
    function renderSummary(data) {
        periodText.textContent = `${data.date_from} ~ ${data.date_to}`;
        jobCountCard.textContent = data.job_count + "건";
        defectRateCard.textContent = formatRate(data.defect_rate);
        failureRateCard.textContent = formatRate(data.failure_rate);
        detectionCountCard.textContent = data.detection_count + "개";
    }

    // ------------------------------
    // D3 일별 OK / NG 누적 막대 (S2)
    // ------------------------------
    function renderDailyChart(data) {
        const days = data.days;
        const total = days.reduce((sum, day) => sum + day.total_count, 0);

        if (dailyChartObj) {
            dailyChartObj.destroy();
            dailyChartObj = null;
        }

        if (total === 0) {
            dailyChart.style.display = "none";
            dailyEmptyText.style.display = "block";
            return;
        }

        dailyChart.style.display = "block";
        dailyEmptyText.style.display = "none";

        dailyChartObj = new Chart(dailyChart, {
            type: "bar",
            data: {
                labels: days.map((day) => day.date.slice(5)),
                datasets: [
                    { label: "OK", data: days.map((day) => day.ok_count), backgroundColor: "#16a34a" },
                    { label: "NG", data: days.map((day) => day.ng_count), backgroundColor: "#dc2626" },
                ],
            },
            options: {
                scales: {
                    x: { stacked: true },
                    y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } },
                },
            },
        });
    }

    // ------------------------------
    // D4 클래스별 검출 수 가로 막대 (S3)
    // ------------------------------
    function renderClassChart(data) {
        const classes = data.classes;

        if (classChartObj) {
            classChartObj.destroy();
            classChartObj = null;
        }

        if (classes.length === 0) {
            classChart.style.display = "none";
            classEmptyText.style.display = "block";
            return;
        }

        classChart.style.display = "block";
        classEmptyText.style.display = "none";

        classChartObj = new Chart(classChart, {
            type: "bar",
            data: {
                labels: classes.map((c) => c.class_name),
                datasets: [
                    { label: "검출 수 (이물 개수)", data: classes.map((c) => c.detection_count), backgroundColor: "#2563eb" },
                ],
            },
            options: {
                indexAxis: "y",
                scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
            },
        });
    }

    // ------------------------------
    // D1 조회: S1 · S2 · S3 한꺼번에 호출
    // ------------------------------
    async function loadDashboard() {
        const params = getPeriodParams();
        if (params === null) return;

        searchBtn.disabled = true;
        dashMessageText.textContent = "불러오는 중...";

        try {
            const [summary, daily, classes] = await Promise.all([
                api.get("/dashboard/api/summary/", { params }),
                api.get("/dashboard/api/daily/", { params }),
                api.get("/dashboard/api/classes/", { params }),
            ]);

            renderSummary(summary.data);
            renderDailyChart(daily.data);
            renderClassChart(classes.data);
            dashMessageText.textContent = "";
        } catch (error) {
            console.error("대시보드 조회 실패:", error.response?.data || error);

            if (error.response?.status === 403) {
                goToMain("관리자만 사용할 수 있습니다.");
                return;
            }
            dashMessageText.textContent = "조회 실패: " + getErrorMessage(error);
        } finally {
            searchBtn.disabled = false;
        }
    }

    // D1 기간 선택: "직접 입력" 일 때만 날짜칸 보이기
    function handlePeriodSelectChange() {
        const isCustom = periodSelect.value === "custom";
        dateFromInput.style.display = isCustom ? "inline-block" : "none";
        dateToInput.style.display = isCustom ? "inline-block" : "none";
    }

    periodSelect.addEventListener("change", handlePeriodSelectChange);

    searchBtn.addEventListener("click", loadDashboard);

    // ------------------------------
    // 로그아웃 (A3) → 메인으로
    // ------------------------------
    async function handleDashLogoutBtnClick() {
        await fetchAuthLogout();
        location.href = "/";
    }

    dashLogoutBtn.addEventListener("click", handleDashLogoutBtnClick);

    // 토큰 만료 (api.js 가 보냄)
    function handleAuthExpired() {
        goToMain("로그인이 만료되었습니다. 다시 로그인해주세요.");
    }

    document.addEventListener("auth:expired", handleAuthExpired);

    // 상단 바에 세션 남은 시간 표시
    startSessionTimer(document.getElementById("dashSessionTimerText"));

    loadAdminCheck();
});
