// ------------------------------
// [SCR-03 대시보드] dashboard.js
// 관리자 확인(A4) → S1 · S2 · S3 호출 → 요약 문장 · 카드 · 그래프 표시 → 5초마다 자동 갱신
// 최근 검사(I2) · 라인 상태(L2) 는 따로 호출 → 실패해도 카드 · 그래프는 그대로 보임
// 서버 값은 모두 textContent 로 넣습니다 (innerHTML 사용 X)
// ------------------------------
document.addEventListener("DOMContentLoaded", function () {
    const dashUserNameText = document.getElementById("dashUserNameText");
    const dashLogoutBtn = document.getElementById("dashLogoutBtn");

    const periodBox = document.getElementById("periodBox");
    const dateFromInput = document.getElementById("dateFromInput");
    const dateToInput = document.getElementById("dateToInput");
    const searchBtn = document.getElementById("searchBtn");
    const periodText = document.getElementById("periodText");
    const dashMessageText = document.getElementById("dashMessageText");

    const martUpdatedText = document.getElementById("martUpdatedText");
    const totalChangeText = document.getElementById("totalChangeText");
    const liveBox = document.getElementById("liveBox");
    const liveStateText = document.getElementById("liveStateText");
    const headlineText = document.getElementById("headlineText");

    const totalLabelText = document.getElementById("totalLabelText");
    const totalCountCard = document.getElementById("totalCountCard");
    const okCountCard = document.getElementById("okCountCard");
    const ngCountCard = document.getElementById("ngCountCard");
    const defectRateCard = document.getElementById("defectRateCard");
    const failureRateCard = document.getElementById("failureRateCard");
    const detectionCountCard = document.getElementById("detectionCountCard");

    const avgDurationCard = document.getElementById("avgDurationCard");

    // 카드 아래 작은 설명
    const unknownCountText = document.getElementById("unknownCountText");
    const defectRateText = document.getElementById("defectRateText");
    const detectionAvgText = document.getElementById("detectionAvgText");
    const failedCountText = document.getElementById("failedCountText");

    const lineBox = document.getElementById("lineBox");
    const lineStateText = document.getElementById("lineStateText");
    const recentTableBody = document.getElementById("recentTableBody");
    const recentEmptyText = document.getElementById("recentEmptyText");

    const dailyChart = document.getElementById("dailyChart");
    const dailyNoteText = document.getElementById("dailyNoteText");
    const dailyEmptyText = document.getElementById("dailyEmptyText");
    const classTable = document.getElementById("classTable");
    const classTableBody = document.getElementById("classTableBody");
    const modelTestText = document.getElementById("modelTestText");
    const classEmptyText = document.getElementById("classEmptyText");

    // 집계가 10초마다 돌아서, 화면은 5초마다 확인 → 검사 뒤 보통 20초 안에 반영
    const DASHBOARD_POLL_MS = 5000;

    // 집계는 10초마다 도는데 30초 넘게 새 집계가 없으면 "멈춤"으로 표시 (Beat · Worker 확인 신호)
    const MART_STALE_MS = 30000;

    const RECENT_COUNT = 10;     // 최근 검사 표에 보여 줄 줄 수

    // AI 시험 성적 : 정답을 아는 시험 사진으로 채점한 놓침 · 오검출 (매일 하는 검사에는 정답이 없어서 셀 수 없음)
    // 원본 : AI/detection-model/reports/final_class_check.csv (gt = 정답 수, fn = 놓침, tp + fp = AI 가 찾았다고 한 수, fp = 오검출)
    // ⚠ 지금 쓰는 bundle02_B 가 아니라 이전 모델 exp001 의 값 → 새 시험 결과가 나오면 label 과 숫자를 함께 바꿀 것
    const MODEL_TEST = {
        label: "AI 시험 (이전 모델 exp001)",
        classes: {
            leaf_paper: { gt: 143, fn: 33, pred: 196, fp: 86 },
            plastic_stone_metal: { gt: 147, fn: 39, pred: 117, fp: 9 },
            branch: { gt: 122, fn: 51, pred: 111, fp: 40 },
            insect: { gt: 24, fn: 2, pred: 39, fp: 17 },
            disease_browning: { gt: 21, fn: 18, pred: 17, fp: 14 },
            green_onion_pepper: { gt: 20, fn: 8, pred: 14, fp: 2 },
        },
    };
    modelTestText.textContent = MODEL_TEST.label;

    // 그래프 색 : 색을 구분하기 어려운 사람도 나뉘어 보이는 파랑 · 빨강 (style.css 의 --dash-ok · --dash-ng 와 같음)
    const CHART_OK = "#3182f6";
    const CHART_NG = "#e5384a";
    const CHART_TEXT = "#191f28";
    const CHART_MUTED = "#6b7684";
    const CHART_GRID = "#eef0f3";

    Chart.defaults.font.family = getComputedStyle(dailyChart).fontFamily;
    Chart.defaults.color = CHART_MUTED;

    // 막대 위에 숫자를 적는 Chart.js 플러그인 (0 은 적지 않음)
    const barValuePlugin = {
        id: "barValue",
        afterDatasetsDraw(chart) {
            const ctx = chart.ctx;
            ctx.save();
            ctx.font = `700 13px ${Chart.defaults.font.family}`;
            ctx.fillStyle = CHART_TEXT;
            ctx.textAlign = "center";
            ctx.textBaseline = "bottom";

            chart.data.datasets.forEach((dataset, i) => {
                // 검사한 날이 많아 숫자가 빽빽해지면 가장 큰 날만 적음 (나머지는 마우스를 올리면 보임)
                const isCrowded = dataset.data.filter((value) => value > 0).length > 10;
                const maxIndex = dataset.data.indexOf(Math.max(...dataset.data));

                chart.getDatasetMeta(i).data.forEach((bar, index) => {
                    const value = dataset.data[index];
                    if (!value || (isCrowded && index !== maxIndex)) return;
                    ctx.fillText(value, bar.x, bar.y - 4);
                });
            });
            ctx.restore();
        },
    };

    // 화면을 키우면(zoom) 마우스 위치가 어긋나서, 보이는 크기 기준으로 다시 계산해 주는 플러그인
    const zoomMousePlugin = {
        id: "zoomMouse",
        beforeEvent(chart, args) {
            const mouse = args.event.native;
            if (mouse?.clientX === undefined) return;       // 손가락 터치는 Chart.js 계산을 그대로 씀
            const rect = chart.canvas.getBoundingClientRect();
            args.event.x = (mouse.clientX - rect.left) / rect.width * chart.width;
            args.event.y = (mouse.clientY - rect.top) / rect.height * chart.height;
            args.inChartArea = chart.isPointInArea(args.event);
        },
    };

    // 한 번 만든 그래프는 지우지 않고 데이터만 바꿈 (자동 갱신 때 깜빡이지 않게)
    let dailyChartObj = null;

    // 그래프 크기를 흰 칸에 맞춤 (Chart.js 의 자동 맞춤은 zoom 을 몰라서 그래프가 칸 밖으로 커짐 → 직접 맞춤)
    // 그래프는 그림이라서 키운 만큼 더 촘촘하게 그려야 흐려지지 않음
    function resizeChart() {
        const box = dailyChart.parentElement;
        if (!dailyChartObj || box.clientWidth === 0) return;
        dailyChartObj.options.devicePixelRatio = window.devicePixelRatio * dashZoom;
        dailyChartObj.resize(box.clientWidth, box.clientHeight);
    }

    // 화면 배율(dashZoom)은 layout.js 가 먼저 계산함
    window.addEventListener("resize", resizeChart);
    new ResizeObserver(resizeChart).observe(dailyChart.parentElement);

    let lastParams = null;      // 마지막으로 조회에 성공한 기간 → 자동 갱신은 이 기간을 다시 씀
    let lastTotal = null;       // 직전 전체 검사량 (31건 → 32건 표시용)
    let requestNo = 0;          // 늦게 도착한 옛 응답을 버리기 위한 번호
    let lastJobId = null;       // 직전에 본 가장 새 검사 번호 → 새로 들어온 줄만 잠깐 강조
    let liveNo = 0;             // 최근 검사 · 라인 상태 요청용 번호 (위와 같은 역할)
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

    // 지금 고른 기간 : "7" · "30" · "custom"
    function getPeriod() {
        return periodBox.querySelector("input:checked").value;
    }

    // ------------------------------
    // D1 기간 → 쿼리 값 (null 이면 요청 중단)
    // 7일: 아무것도 안 보냄 (서버 기본값)
    // ------------------------------
    function getPeriodParams() {
        const period = getPeriod();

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

    // 처리 시간: 843 → "0.8초" (0.1초보다 짧으면 "43ms")
    function formatDuration(ms) {
        if (ms === null || ms === undefined) return "-";
        return ms >= 100 ? (ms / 1000).toFixed(1) + "초" : Math.round(ms) + "ms";
    }

    // ------------------------------
    // D2 숫자 카드 (S1)
    // ------------------------------
    function renderSummary(data) {
        // 7일이면 "12-25 ~ 12-31" 처럼 짧게 (연도는 빼고 표시)
        periodText.textContent = `${data.date_from.slice(5)} ~ ${data.date_to.slice(5)}`;
        const dayCount = (new Date(data.date_to) - new Date(data.date_from)) / 86400000 + 1;    // 86400000 = 하루(ms)
        totalLabelText.textContent = `${dayCount}일 전체 검사`;
        totalCountCard.textContent = data.total_count + "건";
        okCountCard.textContent = data.ok_count;
        ngCountCard.textContent = data.ng_count;
        unknownCountText.textContent = data.unknown_count ? ` · 판정불가 ${data.unknown_count}` : "";
        defectRateCard.textContent = formatRate(data.defect_rate);
        failureRateCard.textContent = formatRate(data.failure_rate);
        detectionCountCard.textContent = data.detection_count + "개";

        avgDurationCard.textContent = formatDuration(data.avg_duration_ms);
        failedCountText.textContent = `${data.failed_count}건`;
        detectionAvgText.textContent = data.total_count
            ? `1건당 평균 ${(data.detection_count / data.total_count).toFixed(1)}개`
            : "";

        defectRateText.textContent = data.defect_rate === null
            ? ""
            : `100건 중 약 ${Math.round(data.defect_rate)}건`;
    }

    // ------------------------------
    // 맨 위 한 줄 요약 : 조회 기간에 오늘이 있으면 오늘(S2), 없으면 기간 전체(S1)
    // ------------------------------
    function renderHeadline(summary, days) {
        const today = days.find((day) => day.date === formatDateText(new Date()));
        const when = today ? "오늘" : "이 기간에";
        const total = today ? today.total_count : summary.total_count;
        const ng = today ? today.ng_count : summary.ng_count;

        if (total === 0) {
            headlineText.textContent = `${when} 검사한 김치가 아직 없어요`;
        } else if (ng === 0) {
            headlineText.textContent = `${when} ${total}건을 검사했고 이물은 없었어요`;
        } else {
            const ngText = document.createElement("em");    // 불량 건수만 빨간 글씨
            ngText.textContent = `${ng}건`;
            headlineText.replaceChildren(`${when} ${total}건을 검사했고 `, ngText, "에서 이물이 나왔어요");
        }
    }

    // ------------------------------
    // 자동 갱신 상태 (기간 토글 옆 상자)
    // LIVE 초록 : 집계가 돌고 있음 / STALE 주황 : 30초 넘게 새 집계 없음 / ERROR 빨강 : 서버 응답 없음
    // 내 PC 시계가 틀려도 맞게 서버 응답의 Date 헤더와 비교함
    // ------------------------------
    function setLiveState(state, text) {
        liveBox.dataset.state = state;
        if (liveStateText.textContent !== text) liveStateText.textContent = text;
    }

    function renderLiveState(martUpdatedAt, serverDate) {
        if (!martUpdatedAt) {
            martUpdatedText.textContent = "아직 없음";
            setLiveState("STALE", "아직 집계 전");
            return;
        }

        const updated = new Date(martUpdatedAt);
        const now = serverDate ? new Date(serverDate) : new Date();
        const isToday = updated.toDateString() === now.toDateString();
        martUpdatedText.textContent = isToday
            ? updated.toLocaleTimeString("ko-KR")
            : updated.toLocaleString("ko-KR");

        if (now - updated > MART_STALE_MS) {
            setLiveState("STALE", "집계가 멈췄어요");
        } else {
            setLiveState("LIVE", "자동 갱신 중");
        }
    }

    // 자동 갱신 중 전체 검사량이 달라지면 "31건 → 32건" (다음에 또 바뀔 때까지 남겨 둠)
    function renderTotalChange(total, isAuto) {
        if (!isAuto) {
            totalChangeText.textContent = "";       // 직접 조회하면 기간이 달라질 수 있어서 비교하지 않음
        } else if (total !== lastTotal) {
            totalChangeText.textContent = `${lastTotal}건 → ${total}건`;
        }
        lastTotal = total;
    }

    // ------------------------------
    // D3 날짜별 정상 · 불량 나란한 막대 (S2)
    // ------------------------------
    function renderDailyChart(data) {
        // 기간이 길면(2주 넘게) 검사한 날만 그림 : 빈 날까지 다 넣으면 막대가 실처럼 얇아짐
        const isLong = data.days.length > 14;
        const days = isLong ? data.days.filter((day) => day.total_count > 0) : data.days;
        dailyNoteText.textContent = isLong ? "검사한 날만 표시" : "";
        const total = days.reduce((sum, day) => sum + day.total_count, 0);

        if (total === 0) {
            dailyChart.parentElement.style.display = "none";
            dailyEmptyText.style.display = "block";
            return;
        }

        dailyChart.parentElement.style.display = "block";
        dailyEmptyText.style.display = "none";

        const todayText = formatDateText(new Date());
        const labels = days.map((day) => (day.date === todayText ? "오늘" : day.date.slice(5)));
        // 0 은 null 로 바꿈 → 막대를 그리지 않음
        const okCounts = days.map((day) => day.ok_count || null);
        const ngCounts = days.map((day) => day.ng_count || null);
        // 기간 내내 정상만(또는 불량만) 있으면 다른 쪽 빈자리를 남기지 않고 막대를 두껍게 가운데에 그림
        const skipNull = [okCounts, ngCounts].some((counts) => counts.every((count) => count === null));

        if (dailyChartObj) {
            dailyChartObj.data.labels = labels;
            dailyChartObj.data.datasets[0].data = okCounts;
            dailyChartObj.data.datasets[1].data = ngCounts;
            dailyChartObj.data.datasets.forEach((dataset) => { dataset.skipNull = skipNull; });
            dailyChartObj.update("none");       // 움직이는 효과 없이 숫자만 바꿈
            return;
        }

        // 막대 두께 : 하루 칸의 80% 를 막대가 씀, 아무리 넓어도 64px 까지만
        const barStyle = { maxBarThickness: 64, borderRadius: 6, categoryPercentage: 0.8, barPercentage: 0.95, skipNull: skipNull };

        dailyChartObj = new Chart(dailyChart, {
            type: "bar",
            data: {
                labels: labels,
                datasets: [
                    { label: "정상 (OK)", data: okCounts, backgroundColor: CHART_OK, hoverBackgroundColor: CHART_OK, ...barStyle },
                    { label: "불량 (NG)", data: ngCounts, backgroundColor: CHART_NG, hoverBackgroundColor: CHART_NG, ...barStyle },
                ],
            },
            plugins: [barValuePlugin, zoomMousePlugin],
            options: {
                responsive: false,                                    // 크기는 resizeChart() 가 맞춤
                maintainAspectRatio: false,
                devicePixelRatio: window.devicePixelRatio * dashZoom,
                layout: { padding: { right: 6 } },                    // 마지막 날 숫자가 잘리지 않게
                interaction: { mode: "index", intersect: false },     // 날짜 칸 어디에 올려도 그날 숫자가 보임
                plugins: {
                    legend: { display: false },                       // 정상 · 불량 표시는 제목 오른쪽에 있음
                    tooltip: { callbacks: { label: (item) => ` ${item.dataset.label}: ${item.raw || 0}건` } },
                },
                scales: {
                    x: { grid: { display: false }, ticks: {
                            maxRotation: 0, autoSkip: false,
                            // 자리가 좁으면 며칠씩 건너뛰되, 마지막 날(오늘)은 항상 적음
                            callback(value, index, ticks) {
                                const step = Math.ceil(ticks.length * 52 / this.chart.width);
                                return (ticks.length - 1 - index) % step === 0 ? this.getLabelForValue(value) : "";
                            },
                            // "오늘" 만 굵고 진하게
                            color: (tick) => (tick.tick.label === "오늘" ? CHART_TEXT : CHART_MUTED),
                            font: (tick) => ({ weight: tick.tick?.label === "오늘" ? "700" : "400" }),
                        } },
                    y: {
                        beginAtZero: true, grace: "10%",
                        border: { display: false }, grid: { color: CHART_GRID }, ticks: { precision: 0, maxTicksLimit: 6 },
                    },
                },
            },
        });
        resizeChart();      // 처음 그린 그래프도 흰 칸에 맞춤
    }

    // ------------------------------
    // D4 이물 종류별 표 (S3) : 개수 막대 + AI 시험의 놓침 · 오검출
    // ------------------------------
    function formatShare(part, whole) {
        return whole ? Math.round(part / whole * 100) + "%" : "-";
    }

    function renderClassTable(data) {
        const classes = data.classes;       // 많이 나온 순서로 옴
        classTable.style.display = classes.length ? "table" : "none";
        classEmptyText.style.display = classes.length ? "none" : "block";

        const rows = classes.map((c) => {
            const test = MODEL_TEST.classes[c.class_name];

            const name = document.createElement("th");
            name.scope = "row";
            name.textContent = CLASS_NAME_KO[c.class_name] || c.class_name;

            const bar = document.createElement("span");
            bar.className = "class-bar";
            bar.style.width = c.detection_count / classes[0].detection_count * 100 + "%";

            const missCell = createCell(test ? formatShare(test.fn, test.gt) : "-");
            const wrongCell = createCell(test ? formatShare(test.fp, test.pred) : "-");
            if (test) {
                // 마우스를 올리면 몇 개 중 몇 개인지 보임
                missCell.title = `시험 사진의 정답 ${test.gt}개 중 ${test.fn}개를 못 찾음`;
                wrongCell.title = `AI가 찾았다고 한 ${test.pred}개 중 ${test.fp}개가 틀림`;
            }

            const tr = document.createElement("tr");
            tr.title = `불량 ${c.inspection_count}건에서 나옴`;
            tr.append(name, createCell(bar), createCell(`${c.detection_count}개`), missCell, wrongCell);
            return tr;
        });
        classTableBody.replaceChildren(...rows);
    }

    // ------------------------------
    // 라인 상태 (L2) : RUNNING 가동 / STOPPED 정지 / 그 밖 = 확인 안 됨
    // ------------------------------
    function renderLine(line) {
        let state = "WAIT";
        let text = "라인 확인 안 됨";

        if (line?.status === "RUNNING") {
            state = "LIVE";
            text = "라인 가동 중";
        } else if (line?.status === "STOPPED") {
            state = "ERROR";
            text = "라인 정지" + (line.stopped_at ? ` (${formatShortTime(line.stopped_at)}부터)` : "");
        }

        lineBox.dataset.state = state;
        if (lineStateText.textContent !== text) lineStateText.textContent = text;
    }

    // ------------------------------
    // 최근 검사 표 (I2)
    // ------------------------------

    // "2026-12-31T14:38:22+09:00" → 오늘이면 "14:38", 아니면 "12-22 14:38" (서버가 한국시간으로 보냄)
    function formatShortTime(isoText) {
        const date = isoText.slice(0, 10);
        const time = isoText.slice(11, 16);
        return date === formatDateText(new Date()) ? time : `${date.slice(5)} ${time}`;
    }

    function createCell(content) {
        const td = document.createElement("td");
        td.append(content);             // 글자는 textContent 처럼 안전하게 들어감
        return td;
    }

    // 결과 칸 : 정상 파랑 · 불량 빨강 글자
    function createResultElement(job) {
        const STATUS_KO = { PENDING: "대기 중", RUNNING: "검사 중", FAILED: "실패" };
        const DECISION_KO = { OK: "정상", NG: "불량", UNKNOWN: "판정불가" };
        const span = document.createElement("span");
        span.className = "result-text";
        span.dataset.result = job.decision || job.status;
        span.textContent = DECISION_KO[job.decision] || STATUS_KO[job.status] || "-";
        return span;
    }

    function formatDetection(count) {
        if (count === null) return "-";
        return count === 0 ? "이물 없음" : `이물 ${count}개`;
    }

    function renderRecent(jobs) {
        const rows = jobs.slice(0, RECENT_COUNT).map((job) => {
            const tr = document.createElement("tr");
            if (lastJobId !== null && job.job_id > lastJobId) tr.className = "is-new";
            tr.append(
                createCell(`#${job.job_id}`),
                createCell(formatShortTime(job.requested_at)),
                createCell(createResultElement(job)),
                createCell(formatDetection(job.detection_count)),
                createCell(formatDuration(job.duration_ms)),
            );
            return tr;
        });
        recentTableBody.replaceChildren(...rows);
        lastJobId = jobs.length ? jobs[0].job_id : 0;
        recentEmptyText.textContent = "최근 7일 동안 검사가 없습니다.";
        recentEmptyText.style.display = rows.length ? "none" : "block";
    }

    // 둘 중 하나가 실패해도 다른 하나는 보이게 allSettled 사용
    async function loadLive() {
        const mine = ++liveNo;
        const [line, jobs] = await Promise.allSettled([
            api.get("/safety/api/line/"),
            api.get("/inspections/api/jobs/", { params: { scope: "all" } }),
        ]);
        if (mine !== liveNo) return;

        renderLine(line.status === "fulfilled" ? line.value.data : null);

        if (jobs.status === "fulfilled") {
            renderRecent(jobs.value.data.results);
        } else {
            console.error("최근 검사 조회 실패:", jobs.reason.response?.data || jobs.reason);
            recentTableBody.replaceChildren();
            recentEmptyText.textContent = "최근 검사를 불러오지 못했습니다.";
            recentEmptyText.style.display = "block";
        }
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
            renderLiveState(summary.data.mart_updated_at, summary.headers.date);
            renderTotalChange(summary.data.total_count, isAuto);
            renderHeadline(summary.data, daily.data.days);
            renderDailyChart(daily.data);
            renderClassTable(classes.data);
            lastParams = params;
            dashMessageText.textContent = "";
        } catch (error) {
            if (mine !== requestNo) return;
            console.error("대시보드 조회 실패:", error.response?.data || error);

            if (error.response?.status === 403) {
                goToMain("관리자만 사용할 수 있습니다.");
                return;
            }
            setLiveState("ERROR", "연결 끊김");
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
        loadLive();
    }

    // 자동 갱신 : 조회에 성공한 적이 없거나, 앞 요청이 진행 중이거나, 탭이 안 보이면 쉼
    function refreshDashboard() {
        if (lastParams === null || isLoading || isLeaving || document.hidden) return;
        loadStats(lastParams, true);
        loadLive();
    }

    // D1 기간 선택: 7일 · 30일은 바로 조회, "직접 입력" 은 날짜칸 · 조회 버튼을 보여 줌
    function handlePeriodChange() {
        const isCustom = getPeriod() === "custom";
        [dateFromInput, dateToInput, searchBtn].forEach((element) => {
            element.style.display = isCustom ? "inline-block" : "none";
        });
        if (!isCustom) loadDashboard();
    }

    periodBox.addEventListener("change", handlePeriodChange);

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
