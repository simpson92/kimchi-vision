document.addEventListener("DOMContentLoaded", function () {
    const usernameInput = document.getElementById("username");
    const passwordInput = document.getElementById("password");

    const signupBtn = document.getElementById("signupBtn");
    const loginBtn = document.getElementById("loginBtn");
    const logoutBtn = document.getElementById("logoutBtn");

    const loginBox = document.getElementById("loginBox");
    const userBox = document.getElementById("userBox");
    const userName = document.getElementById("userName");

    // ------------------------------
    // 로그인 상태에 따라 화면 바꾸기
    // ------------------------------
    function renderAuth(isAuthenticated, username = "") {
        if (isAuthenticated) {
            loginBox.style.display = "none";
            userBox.style.display = "block";
            userName.textContent = username;
        } else {
            loginBox.style.display = "block";
            userBox.style.display = "none";
            userName.textContent = "";
        }

        // inference.js 에 알림 → ② 버튼 켜고 끄기
        notifyAuthChanged(isAuthenticated, username);
    }

    // ID / PW 입력값 가져오기 (비어 있으면 null)
    function getIdPw() {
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
    async function checkLogin() {
        try {
            const response = await api.get("/accounts/api/me/");
            renderAuth(response.data.is_authenticated, response.data.username);
        } catch (error) {
            console.error("로그인 상태 확인 실패:", error.response?.data || error);
            renderAuth(false);
        }
    }

    // ------------------------------
    // ③ 회원가입
    // POST /accounts/api/signup/
    // ------------------------------
    signupBtn.addEventListener("click", async function () {
        const payload = getIdPw();
        if (!payload) return;

        try {
            await api.post("/accounts/api/signup/", payload);
            alert("회원가입이 완료되었습니다. 로그인 버튼을 눌러주세요.");
        } catch (error) {
            console.error("회원가입 실패:", error.response?.data || error);
            alert("회원가입 실패: " + getErrorMessage(error));
        }
    });

    // ------------------------------
    // ④ 로그인
    // POST /accounts/api/token/
    // ------------------------------
    async function doLogin() {
        const payload = getIdPw();
        if (!payload) return;

        try {
            const response = await api.post("/accounts/api/token/", payload);
            saveTokens(response.data.access, response.data.refresh);
            passwordInput.value = "";
            await checkLogin();
        } catch (error) {
            console.error("로그인 실패:", error.response?.data || error);
            alert("로그인 실패: " + getErrorMessage(error));
        }
    }

    loginBtn.addEventListener("click", doLogin);

    // PW 입력칸에서 Enter 키 → 로그인
    passwordInput.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
            doLogin();
        }
    });

    // ------------------------------
    // 로그아웃
    // POST /accounts/api/logout/
    // ------------------------------
    logoutBtn.addEventListener("click", async function () {
        try {
            await api.post("/accounts/api/logout/", { refresh: getRefreshToken() });
        } catch (error) {
            console.error("로그아웃 실패:", error.response?.data || error);
        }
        clearTokens();
        renderAuth(false);
    });

    document.addEventListener("auth:expired", function () {
        renderAuth(false);
        alert("로그인이 만료되었습니다. 다시 로그인해주세요.");
    });

    checkLogin();
});