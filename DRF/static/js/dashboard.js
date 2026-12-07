// ------------------------------
// [P3 대시보드] dashboard.js
// STEP 03: API 없이 버튼 · 이벤트 연결만 확인
// ------------------------------
document.addEventListener("DOMContentLoaded", function () {
    const periodSelect = document.getElementById("periodSelect");
    const dateFrom = document.getElementById("dateFrom");
    const dateTo = document.getElementById("dateTo");
    const searchBtn = document.getElementById("searchBtn");
    const dashMessage = document.getElementById("dashMessage");

    // D1 기간 선택: "직접 입력" 일 때만 날짜칸 보이기
    periodSelect.addEventListener("change", function () {
        const isCustom = periodSelect.value === "custom";
        dateFrom.style.display = isCustom ? "inline-block" : "none";
        dateTo.style.display = isCustom ? "inline-block" : "none";
    });

    // D1 조회 버튼: 지금은 문구만 바꿈 (STEP 04 에서 S1 ~ S3 호출로 바꿈)
    searchBtn.addEventListener("click", function () {
        dashMessage.textContent = "조회 버튼 클릭됨 (기간: " + periodSelect.value + ")";
    });
});
