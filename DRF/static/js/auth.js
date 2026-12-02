const signupForm = document.getElementById("signup-form");
const loginForm = document.getElementById("login-form");

if (signupForm) {
    signupForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const payload = {
            username: document.getElementById("username").value,
            email: document.getElementById("email").value,
            password: document.getElementById("password").value,
            password_confirm: document.getElementById("password_confirm").value,
        };

        try {
            await api.post("/accounts/api/signup/", payload);
            alert("회원가입이 완료되었습니다. 로그인해 주세요.");
            window.location.href = "/accounts/login/";
        } catch (error) {
            alert("회원가입 실패: " + JSON.stringify(error.response?.data || {}));
        }
    });
}

if (loginForm) {
    loginForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const payload = {
            username: document.getElementById("username").value,
            password: document.getElementById("password").value,
        };

        try {
            const response = await api.post("/accounts/api/login/", payload);
            setTokens(response.data.access, response.data.refresh);
            alert("로그인 성공");
            window.location.href = "/kimchi/";
        } catch (error) {
            alert("로그인 실패: " + JSON.stringify(error.response?.data || {}));
        }
    });
}