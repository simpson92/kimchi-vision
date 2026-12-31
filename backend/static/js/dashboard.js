// ------------------------------
// [SCR-03 대시보드] dashboard.js
// 관리자 확인(A4) → S1 · S2 · S3 호출 → 카드 · 그래프 표시 → 5초마다 자동 갱신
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

    const martUpdatedText = document.getElementById("martUpdatedText");
    const totalChangeText = document.getElementById("totalChangeText");

    const totalCountCard = document.getElementById("totalCountCard");
    const okCountCard = document.getElementById("okCountCard");
    const ngCountCard = document.getElementById("ngCountCard");
    const defectRateCard = document.getElementById("defectRateCard");
    const failureRateCard = document.getElementById("failureRateCard");
    const detectionCountCard = document.getElementById("detectionCountCard");

    const dailyChart = document.getElementById("dailyChart");
    const dailyEmptyText = document.getElementById("dailyEmptyText");
    const classChart = document.getElementById("classChart");
    const classEmptyText = document.getElementById("classEmptyText");

    // 집계가 10초마다 돌아서, 화면은 5초마다 확인 → 검사 뒤 보통 20초 안에 반영
    const DASHBOARD_POLL_MS = 5000;

    // 한 번 만든 그래프는 지우지 않고 데이터만 바꿈 (자동 갱신 때 깜빡이지 않게)
    let dailyChartObj = null;
    let classChartObj = null;

    let lastParams = null;      // 마지막으로 조회에 성공한 기간 → 자동 갱신은 이 기간을 다시 씀
    let lastTotal = null;       // 직전 전체 검사량 (31건 → 32건 표시용)
    let requestNo = 0;          // 늦게 도착한 옛 응답을 버리기 위한 번호
    let isLoading = false;      // 앞 요청이 끝나기 전에는 자동 갱신을 보내지 않음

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
        totalCountCard.textContent = data.total_count + "건";
        okCountCard.textContent = data.ok_count + "건";
        ngCountCard.textContent = data.ng_count + "건";
        defectRateCard.textContent = formatRate(data.defect_rate);
        failureRateCard.textContent = formatRate(data.failure_rate);
        detectionCountCard.textContent = data.detection_count + "개";
        martUpdatedText.textContent = data.mart_updated_at
            ? new Date(data.mart_updated_at).toLocaleString("ko-KR")
            : "아직 없음";
    }

    // 자동 갱신 중 전체 검사량이 달라지면 "31건 → 32건" (다음에 또 바뀔 때까지 남겨 둠)
    function renderTotalChange(total, isAuto) {
        if (!isAuto) {
            totalChangeText.textContent = "";       // 직접 조회하면 기간이 달라질 수 있어서 비교하지 않음
        } else if (total !== lastTotal) {
            totalChangeText.textContent = `검사량 ${lastTotal}건 → ${total}건`;
        }
        lastTotal = total;
    }

    // ------------------------------
    // D3 일별 OK / NG 누적 막대 (S2)
    // ------------------------------
    function renderDailyChart(data) {
        const days = data.days;
        const total = days.reduce((sum, day) => sum + day.total_count, 0);

        if (total === 0) {
            dailyChart.style.display = "none";
            dailyEmptyText.style.display = "block";
            return;
        }

        dailyChart.style.display = "block";
        dailyEmptyText.style.display = "none";

        const labels = days.map((day) => day.date.slice(5));
        const okCounts = days.map((day) => day.ok_count);
        const ngCounts = days.map((day) => day.ng_count);

        if (dailyChartObj) {
            dailyChartObj.data.labels = labels;
            dailyChartObj.data.datasets[0].data = okCounts;
            dailyChartObj.data.datasets[1].data = ngCounts;
            dailyChartObj.update("none");       // 움직이는 효과 없이 숫자만 바꿈
            return;
        }

        dailyChartObj = new Chart(dailyChart, {
            type: "bar",
            data: {
                labels: labels,
                datasets: [
                    { label: "OK", data: okCounts, backgroundColor: "#16a34a" },
                    { label: "NG", data: ngCounts, backgroundColor: "#dc2626" },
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

        if (classes.length === 0) {
            classChart.style.display = "none";
            classEmptyText.style.display = "block";
            return;
        }

        classChart.style.display = "block";
        classEmptyText.style.display = "none";

        const labels = classes.map((c) => c.class_name);
        const counts = classes.map((c) => c.detection_count);

        if (classChartObj) {
            classChartObj.data.labels = labels;
            classChartObj.data.datasets[0].data = counts;
            classChartObj.update("none");
            return;
        }

        classChartObj = new Chart(classChart, {
            type: "bar",
            data: {
                labels: labels,
                datasets: [
                    { label: "검출 수 (이물 개수)", data: counts, backgroundColor: "#2563eb" },
                ],
            },
            options: {
                indexAxis: "y",
                scales: { x: { beginAtZero: true, ticks: { precision: 0 } } },
            },
        });
    }

    // ------------------------------
    // S1 · S2 · S3 한꺼번에 호출 → 화면 그리기
    // isAuto : 5초 자동 갱신이면 true ("불러오는 중..." 과 버튼 잠금을 건너뜀)
    // ------------------------------
    async function loadStats(params, isAuto) {
        const mine = ++requestNo;
        isLoading = true;

        if (!isAuto) {
            searchBtn.disabled = true;
            dashMessageText.textContent = "불러오는 중...";
        }

        try {
            const [summary, daily, classes] = await Promise.all([
                api.get("/dashboard/api/summary/", { params }),
                api.get("/dashboard/api/daily/", { params }),
                api.get("/dashboard/api/classes/", { params }),
            ]);
            if (mine !== requestNo) return;     // 그 사이 다른 기간을 조회했으면 버림

            renderSummary(summary.data);
            renderTotalChange(summary.data.total_count, isAuto);
            renderDailyChart(daily.data);
            renderClassChart(classes.data);
            lastParams = params;
            dashMessageText.textContent = "";
        } catch (error) {
            if (mine !== requestNo) return;
            console.error("대시보드 조회 실패:", error.response?.data || error);

            if (error.response?.status === 403) {
                goToMain("관리자만 사용할 수 있습니다.");
                return;
            }
            dashMessageText.textContent = (isAuto ? "자동 갱신 실패: " : "조회 실패: ") + getErrorMessage(error);
        } finally {
            if (mine === requestNo) {
                isLoading = false;
                searchBtn.disabled = false;
            }
        }
    }

    // D1 조회 버튼
    function loadDashboard() {
        const params = getPeriodParams();
        if (params === null) return;
        loadStats(params, false);
    }

    // 자동 갱신 : 조회에 성공한 적이 없거나, 앞 요청이 진행 중이거나, 탭이 안 보이면 쉼
    function refreshDashboard() {
        if (lastParams === null || isLoading || isLeaving || document.hidden) return;
        loadStats(lastParams, true);
    }

    // D1 기간 선택: "직접 입력" 일 때만 날짜칸 보이기
    function handlePeriodSelectChange() {
        const isCustom = periodSelect.value === "custom";
        dateFromInput.style.display = isCustom ? "inline-block" : "none";
        dateToInput.style.display = isCustom ? "inline-block" : "none";
    }

    periodSelect.addEventListener("change", handlePeriodSelectChange);

    searchBtn.addEventListener("click", loadDashboard);

    document.addEventListener("visibilitychange", refreshDashboard);   // 다른 탭에서 돌아오면 바로 갱신
    setInterval(refreshDashboard, DASHBOARD_POLL_MS);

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
