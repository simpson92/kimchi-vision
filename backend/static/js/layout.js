// ------------------------------
// 새 디자인 화면(.dash) 공통 : 큰 모니터에서 전체를 같은 비율로 키움
// 화면이 1500 × 850 보다 크면 글씨 · 카드 · 그래프가 함께 커짐
// (그대로 두면 글씨는 작고 빈칸만 커짐. 실제 크기 조절은 style.css 의 .dash { zoom })
// 검사 화면(main.html) · 대시보드(dashboard.html) 가 같이 씀
// ------------------------------
let dashZoom = 1;      // 지금 배율 (dashboard.js 가 그래프를 선명하게 그릴 때 씀)

function fitScreen() {
    const ratio = Math.min(window.innerWidth / 1500, window.innerHeight / 850);
    dashZoom = Math.min(Math.max(ratio, 1), 2.5);
    document.querySelector(".dash").style.setProperty("--dash-zoom", dashZoom.toFixed(3));
}

fitScreen();
window.addEventListener("resize", fitScreen);
