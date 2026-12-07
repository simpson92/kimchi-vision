// ------------------------------
// [P3 대시보드] dashboard.js
// 관리자 확인(A4) → S1 · S2 · S3 호출 → 카드 · 그래프 표시
// 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X)
// ------------------------------
document.addEventListener("DOMContentLoaded", function () {
    const dashUserName = document.getElementById("dashUserName");
    const dashLogoutBtn = document.getElementById("dashLogoutBtn");

    const periodSelect = document.getElementById("periodSelect");
    const dateFrom = document.getElementById("dateFrom");
    const dateTo = document.getElementById("dateTo");
    const searchBtn = document.getElementById("searchBtn");
    const periodText = document.getElementById("periodText");
    const dashMessage = document.getElementById("dashMessage");

    const cardJobCount = document.getElementById("cardJobCount");
    const cardDefectRate = document.getElementById("cardDefectRate");
    const cardFailureRate = document.getElementById("cardFailureRate");
    const cardDetectionCount = document.getElementById("cardDetectionCount");

    const dailyCanvas = document.getElementById("dailyChart");
    const dailyEmpty = document.getElementById("dailyEmpty");
    const classCanvas = document.getElementById("classChart");
    const classEmpty = document.getElementById("classEmpty");

    // 다시 조회할 때 이전 그래프를 지우기 위해 보관
    let dailyChartObj = null;
    let classChartObj = null;

    // 관리자가 아니면 알림 후 메인으로
    // (요청 3개가 동시에 실패해도 알림은 1번만)
    let leaving = false;
    function goMain(message) {
        if (leaving) return;
        leaving = true;
        alert(message);
        location.href = "/";
    }

    // ------------------------------
    // 화면 열릴 때 관리자 확인
    // GET /accounts/api/me/ (A4)
    // ------------------------------
    async function checkAdmin() {
        try {
            const response = await api.get("/accounts/api/me/");
            const me = response.data;

            if (!me.is_authenticated) {
                goMain("로그인 후 이용할 수 있습니다.");
                return;
            }
            if (!me.is_staff) {
                goMain("관리자만 사용할 수 있습니다.");
                return;
            }

            dashUserName.textContent = me.username;
            loadDashboard();
        } catch (error) {
            console.error("관리자 확인 실패:", error.response?.data || error);
            goMain("로그인 상태를 확인할 수 없습니다.");
        }
    }

    // ------------------------------
    // 날짜 → "YYYY-MM-DD" (브라우저 기준 날짜)
    // ------------------------------
    function toDateText(date) {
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
            return { date_from: toDateText(from), date_to: toDateText(today) };
        }

        if (period === "custom") {
            if (!dateFrom.value || !dateTo.value) {
                alert("시작 날짜와 끝 날짜를 모두 선택해주세요.");
                return null;
            }
            return { date_from: dateFrom.value, date_to: dateTo.value };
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
        cardJobCount.textContent = data.job_count + "건";
        cardDefectRate.textContent = formatRate(data.defect_rate);
        cardFailureRate.textContent = formatRate(data.failure_rate);
        cardDetectionCount.textContent = data.detection_count + "개";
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
            dailyCanvas.style.display = "none";
            dailyEmpty.style.display = "block";
            return;
        }

        dailyCanvas.style.display = "block";
        dailyEmpty.style.display = "none";

        dailyChartObj = new Chart(dailyCanvas, {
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
            classCanvas.style.display = "none";
            classEmpty.style.display = "block";
            return;
        }

        classCanvas.style.display = "block";
        classEmpty.style.display = "none";

        classChartObj = new Chart(classCanvas, {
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
        dashMessage.textContent = "불러오는 중...";

        try {
            const [summary, daily, classes] = await Promise.all([
                api.get("/dashboard/api/summary/", { params }),
                api.get("/dashboard/api/daily/", { params }),
                api.get("/dashboard/api/classes/", { params }),
            ]);

            renderSummary(summary.data);
            renderDailyChart(daily.data);
            renderClassChart(classes.data);
            dashMessage.textContent = "";
        } catch (error) {
            console.error("대시보드 조회 실패:", error.response?.data || error);

            if (error.response?.status === 403) {
                goMain("관리자만 사용할 수 있습니다.");
                return;
            }
            dashMessage.textContent = "조회 실패: " + getErrorMessage(error);
        } finally {
            searchBtn.disabled = false;
        }
    }

    // D1 기간 선택: "직접 입력" 일 때만 날짜칸 보이기
    periodSelect.addEventListener("change", function () {
        const isCustom = periodSelect.value === "custom";
        dateFrom.style.display = isCustom ? "inline-block" : "none";
        dateTo.style.display = isCustom ? "inline-block" : "none";
    });

    searchBtn.addEventListener("click", loadDashboard);

    // ------------------------------
    // 로그아웃 (A3) → 메인으로
    // ------------------------------
    dashLogoutBtn.addEventListener("click", async function () {
        try {
            await api.post("/accounts/api/logout/", { refresh: getRefreshToken() });
        } catch (error) {
            console.error("로그아웃 실패:", error.response?.data || error);
        }
        clearTokens();
        location.href = "/";
    });

    // 토큰 만료 (api.js 가 보냄)
    document.addEventListener("auth:expired", function () {
        goMain("로그인이 만료되었습니다. 다시 로그인해주세요.");
    });

    checkAdmin();
});
