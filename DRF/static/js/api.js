const api = axios.create({
    timeout: 10000,
});

function getAccessToken() {
    return localStorage.getItem("access_token");
}

function getRefreshToken() {
    return localStorage.getItem("refresh_token");
}

function setTokens(access, refresh = null) {
    if (access) {
        localStorage.setItem("access_token", access);
    }
    if (refresh) {
        localStorage.setItem("refresh_token", refresh);
    }
}

function clearTokens() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
}

api.interceptors.request.use((config) => {
    const token = getAccessToken();
    if (token) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
});

api.interceptors.response.use(
    (response) => response,
    async (error) => {
        const originalRequest = error.config;

        if (!error.response || error.response.status !== 401 || originalRequest._retry) {
            return Promise.reject(error);
        }

        const refreshToken = getRefreshToken();
        if (!refreshToken) {
            clearTokens();
            window.location.href = "/accounts/login/";
            return Promise.reject(error);
        }

        originalRequest._retry = true;

        try {
            const response = await axios.post("/accounts/api/token/refresh/", {
                refresh: refreshToken,
            });
            setTokens(response.data.access);
            originalRequest.headers.Authorization = `Bearer ${response.data.access}`;
            return api(originalRequest);
        } catch (refreshError) {
            clearTokens();
            window.location.href = "/accounts/login/";
            return Promise.reject(refreshError);
        }
    }
);

const logoutButton = document.getElementById("logout-button");
if (logoutButton) {
    logoutButton.addEventListener("click", () => {
        clearTokens();
        alert("로그아웃 되었습니다.");
        window.location.href = "/accounts/login/";
    });
}