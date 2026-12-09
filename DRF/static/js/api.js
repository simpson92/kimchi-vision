// ------------------------------
// 쿠키 값 읽기
// 예: getCookie("csrftoken")
// ------------------------------
function getCookie(name) {
    const cookies = document.cookie ? document.cookie.split("; ") : [];

    for (const cookie of cookies) {
        const [key, ...rest] = cookie.split("=");
        if (key === name) {
            return decodeURIComponent(rest.join("="));
        }
    }
    return null;
}

const ACCESS_KEY = "access";
const REFRESH_KEY = "refresh";

function getAccessToken() {
    return localStorage.getItem(ACCESS_KEY);
}

function getRefreshToken() {
    return localStorage.getItem(REFRESH_KEY);
}

function saveTokens(access, refresh) {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) {
        localStorage.setItem(REFRESH_KEY, refresh);
    }
}

function clearTokens() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
}

// ------------------------------
// 공통 axios 인스턴스
// ------------------------------
const api = axios.create({
    timeout: 10000,
});

// ------------------------------
// 요청 인터셉터
// POST / PUT / PATCH / DELETE 요청에 CSRF 토큰 자동 첨부
// (로그인 후 csrftoken 값이 바뀌기 때문에 매번 쿠키에서 새로 읽습니다)
// ------------------------------
api.interceptors.request.use(function (config) {
    const method = (config.method || "get").toLowerCase();

    if (!["get", "head", "options"].includes(method)) {
        const csrftoken = getCookie("csrftoken");
        if (csrftoken) {
            config.headers["X-CSRFToken"] = csrftoken;
        }
    }

    const access = getAccessToken();
    if (access) {
        config.headers["Authorization"] = "Bearer " + access;
    }

    return config;
});


let refreshPromise = null;

function fetchAuthTokenRefresh() {
    if (!refreshPromise) {
        refreshPromise = axios
            .post("/accounts/api/token/refresh/", { refresh: getRefreshToken() })
            .then(function (response) {
                saveTokens(response.data.access, response.data.refresh);
                return response.data.access;
            })
            .finally(function () {
                refreshPromise = null;
            });
    }
    return refreshPromise;
}

api.interceptors.response.use(
    function (response) {
        return response;
    },
    async function (error) {
        const original = error.config;
        const isTokenUrl = original?.url?.includes("/accounts/api/token/");

        if (error.response?.status !== 401 || !original || original._retry || isTokenUrl || !getRefreshToken()) {
            return Promise.reject(error);
        }

        original._retry = true;

        try {
            const access = await fetchAuthTokenRefresh();
            original.headers["Authorization"] = "Bearer " + access;
            return api(original);
        } catch (refreshError) {
            clearTokens();
            document.dispatchEvent(new CustomEvent("auth:expired"));
            return Promise.reject(error);
        }
    }
);

// ------------------------------
// 에러 응답에서 사람이 읽을 메시지 꺼내기
// 예: {"username": ["이미 사용 중인 아이디입니다."]} → "이미 사용 중인 아이디입니다."
// ------------------------------
function getErrorMessage(error) {
    const data = error.response?.data;

    if (!data) {
        return "서버에 연결할 수 없습니다.";
    }
    if (data.detail) {
        return data.detail;
    }

    const firstKey = Object.keys(data)[0];
    const value = data[firstKey];
    return Array.isArray(value) ? value[0] : JSON.stringify(data);
}

// ------------------------------
// 로그인 상태가 바뀌었다고 다른 JS 에 알리기
// auth.js 가 보내고 → main.js 가 받아서 M2 버튼을 켜고 끔
// ------------------------------
function emitAuthChanged(isAuthenticated, username = "") {
    document.dispatchEvent(
        new CustomEvent("auth:changed", {
            detail: { isAuthenticated, username },
        })
    );
}

// ------------------------------
// 로그아웃 (A3) : 서버에 알리고 → 브라우저 토큰 지우기
// 서버 호출이 실패해도 토큰은 지움 (화면에서는 로그아웃 된 상태로)
// auth.js (메인) · dashboard.js (대시보드) 가 같이 씀
// ------------------------------
async function fetchAuthLogout() {
    try {
        await api.post("/accounts/api/logout/", { refresh: getRefreshToken() });
    } catch (error) {
        console.error("로그아웃 실패:", error.response?.data || error);
    }
    clearTokens();
}

// 전역으로 사용 가능하게 등록
window.api = api;
window.getErrorMessage = getErrorMessage;
window.emitAuthChanged = emitAuthChanged;

window.saveTokens = saveTokens;
window.clearTokens = clearTokens;
window.getRefreshToken = getRefreshToken;
window.fetchAuthLogout = fetchAuthLogout;