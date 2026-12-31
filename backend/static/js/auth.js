document.addEventListener("DOMContentLoaded", function () {
    const usernameInput = document.getElementById("usernameInput");
    const passwordInput = document.getElementById("passwordInput");

    const signupBtn = document.getElementById("signupBtn");
    const loginBtn = document.getElementById("loginBtn");
    const logoutBtn = document.getElementById("logoutBtn");

    const loginBox = document.getElementById("loginBox");
    const userBox = document.getElementById("userBox");
    const userNameText = document.getElementById("userNameText");
    const historyLink = document.getElementById("historyLink");
    const dashboardLink = document.getElementById("dashboardLink");

    // ------------------------------
    // 로그인 상태에 따라 화면 바꾸기
    // ------------------------------
    function renderAuth(isAuthenticated, username = "", isStaff = false) {
        if (isAuthenticated) {
            loginBox.style.display = "none";
            userBox.style.display = "block";
            userNameText.textContent = username;
        } else {
            loginBox.style.display = "block";
            userBox.style.display = "none";
            userNameText.textContent = "";
        }

        // 왼쪽 메뉴 [내 이력] · [로그아웃] : 로그인 후에만 보임
        historyLink.style.display = isAuthenticated ? "block" : "none";
        logoutBtn.style.display = isAuthenticated ? "block" : "none";

        // 왼쪽 메뉴 [대시보드] : 관리자(is_staff)에게만 보임
        // (버튼을 숨기는 건 화면 편의일 뿐, 실제로 막는 건 서버의 IsAdminUser)
        dashboardLink.style.display = isAuthenticated && isStaff ? "block" : "none";

        // main.js · belt.js 에 알림 → M2 버튼 켜고 끄기 · 벨트 상태 보이기
        emitAuthChanged(isAuthenticated, username, isStaff);
    }

    // ID / PW 입력값 가져오기 (비어 있으면 null)
    function getLoginInput() {
        const username = usernameInput.value.trim();
        const password = passwordInput.value;

        if (!username || !password) {
            alert("ID와 PW를 입력해주세요.");
            return null;
        }
        return { username, password };
    }

    // ------------------------------
    // 화면 처음 열릴 때 로그인 상태 확인
    // GET /accounts/api/me/
    // ------------------------------
    async function loadAuthState() {
        try {
            const response = await api.get("/accounts/api/me/");
            renderAuth(response.data.is_authenticated, response.data.username, response.data.is_staff);
        } catch (error) {
            console.error("로그인 상태 확인 실패:", error.response?.data || error);
            renderAuth(false);
        }
    }

    // ------------------------------
    // M3 회원가입
    // POST /accounts/api/signup/
    // ------------------------------
    async function handleSignupBtnClick() {
        const payload = getLoginInput();
        if (!payload) return;

        try {
            await api.post("/accounts/api/signup/", payload);
            alert("회원가입이 완료되었습니다. 로그인 버튼을 눌러주세요.");
        } catch (error) {
            console.error("회원가입 실패:", error.response?.data || error);
            alert("회원가입 실패: " + getErrorMessage(error));
        }
    }

    signupBtn.addEventListener("click", handleSignupBtnClick);

    // ------------------------------
    // M4 로그인
    // POST /accounts/api/token/
    // ------------------------------
    async function handleLoginSubmit() {
        const payload = getLoginInput();
        if (!payload) return;

        try {
            const response = await api.post("/accounts/api/token/", payload);
            saveTokens(response.data.access, response.data.refresh);
            passwordInput.value = "";
            await loadAuthState();
        } catch (error) {
            console.error("로그인 실패:", error.response?.data || error);
            alert("로그인 실패: " + getErrorMessage(error));
        }
    }

    // PW 입력칸에서 Enter 키 → 로그인
    function handlePasswordInputKeydown(e) {
        if (e.key === "Enter") {
            handleLoginSubmit();
        }
    }

    loginBtn.addEventListener("click", handleLoginSubmit);
    passwordInput.addEventListener("keydown", handlePasswordInputKeydown);

    // ------------------------------
    // 로그아웃
    // POST /accounts/api/logout/
    // ------------------------------
    async function handleLogoutBtnClick() {
        await fetchAuthLogout();
        renderAuth(false);
    }

    function handleAuthExpired() {
        renderAuth(false);
        alert("로그인이 만료되었습니다. 다시 로그인해주세요.");
    }

    logoutBtn.addEventListener("click", handleLogoutBtnClick);
    document.addEventListener("auth:expired", handleAuthExpired);

    // 로그인 후 상단 바에 세션 남은 시간 표시 (토큰이 없으면 빈칸)
    startSessionTimer(document.getElementById("sessionTimerText"));

    loadAuthState();
});