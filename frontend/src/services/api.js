import axios from "axios";

export const TOKEN_KEY = "twiggy_token";
export const REMEMBER_KEY = "twiggy_remember";
export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  withCredentials: true,
});

export function getAuthToken() {
  return (
    window.localStorage.getItem(TOKEN_KEY) ||
    window.sessionStorage.getItem(TOKEN_KEY) ||
    null
  );
}

export function setAuthToken(token, remember = true) {
  window.localStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(TOKEN_KEY);

  if (!token) return;

  if (remember) {
    window.localStorage.setItem(TOKEN_KEY, token);
    window.localStorage.setItem(REMEMBER_KEY, "true");
  } else {
    window.sessionStorage.setItem(TOKEN_KEY, token);
    window.localStorage.setItem(REMEMBER_KEY, "false");
  }
}

export function clearAuthToken() {
  window.localStorage.removeItem(TOKEN_KEY);
  window.sessionStorage.removeItem(TOKEN_KEY);
}

api.interceptors.request.use((config) => {
  const token = getAuthToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && getAuthToken()) {
      clearAuthToken();
      window.dispatchEvent(new Event("twiggy:auth-expired"));
    }
    return Promise.reject(error);
  }
);

export default api;
