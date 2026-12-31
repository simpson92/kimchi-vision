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
    // JSON 이 아닌 응답(500 HTML 오류 페이지 등)은 글자를 그대로 보여 주지 않음
    if (typeof data !== "object") {
        return `서버 오류가 발생했습니다. (${error.response.status})`;
    }
    if (data.detail) {
        return data.detail;
    }

    const firstKey = Object.keys(data)[0];
    const value = data[firstKey];
    return Array.isArray(value) ? value[0] : JSON.stringify(data);
}

// ------------------------------
// 이물 종류 이름 (서버의 영어 이름 → 화면의 한글 이름)
// main.js (검사 결과) · dashboard.js (이물 종류별) 가 같이 씀
// ------------------------------
const CLASS_NAME_KO = {
    leaf_paper: "나뭇잎 · 종이",
    plastic_stone_metal: "플라스틱 · 돌 · 금속",
    branch: "나뭇가지",
    insect: "벌레",
    rubber_glove_unused: "고무장갑",
    disease_browning: "병해 · 갈변",
    green_onion_pepper: "파 · 고추",
};

// ------------------------------
// 로그인 상태가 바뀌었다고 다른 JS 에 알리기
// auth.js 가 보내고 → main.js(M2 버튼 켜고 끄기) · belt.js(벨트 상태) 가 받음
// ------------------------------
function emitAuthChanged(isAuthenticated, username = "", isStaff = false) {
    document.dispatchEvent(
        new CustomEvent("auth:changed", {
            detail: { isAuthenticated, username, isStaff },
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

// ------------------------------
// 세션(Access 토큰) 남은 시간 표시
// JWT 는 "헤더.페이로드.서명" 세 조각이고, 가운데 페이로드에 만료 시각 exp(초 단위)가 들어 있음
// 서명 확인은 서버 일이고, 화면은 남은 시간만 보여 주면 되므로 여기서는 읽기만 함
// ------------------------------
function getTokenExpiryMs(token) {
    try {
        // base64url → base64 로 바꾼 뒤 해독 (- → +, _ → /)
        const payload = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
        const data = JSON.parse(atob(payload));
        return data.exp * 1000;   // exp 는 초 → 자바스크립트 Date 는 밀리초
    } catch (error) {
        return null;              // 토큰 모양이 이상하면 표시하지 않음
    }
}

// 125 → "2분 5초"
function formatRemaining(seconds) {
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    return minutes + "분 " + rest + "초";
}

// 1초마다 localStorage 의 Access 토큰을 다시 읽어서 남은 시간을 그림
// → 자동 갱신(refresh)으로 토큰이 바뀌면 다음 1초에 저절로 30분부터 다시 셈
function startSessionTimer(element) {
    if (!element) return;

    function tick() {
        const access = getAccessToken();
        const expiryMs = access ? getTokenExpiryMs(access) : null;

        if (!expiryMs) {
            element.textContent = "";
            return;
        }

        const remaining = Math.max(0, Math.floor((expiryMs - Date.now()) / 1000));
        element.textContent = remaining > 0
            ? "세션 " + formatRemaining(remaining) + " 남음"
            : "세션 만료 (다음 요청 때 자동 연장)";
    }

    tick();                       // 처음 한 번 바로 그리고
    return setInterval(tick, 1000);   // 이후 1초마다
}

// 전역으로 사용 가능하게 등록
window.api = api;
window.getErrorMessage = getErrorMessage;
window.emitAuthChanged = emitAuthChanged;

window.saveTokens = saveTokens;
window.clearTokens = clearTokens;
window.getRefreshToken = getRefreshToken;
window.fetchAuthLogout = fetchAuthLogout;
window.startSessionTimer = startSessionTimer;
