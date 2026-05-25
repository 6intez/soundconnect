import { api, apiJson } from "../api.js";
import { state } from "../state.js";
import { qs, qsa, showToast } from "../ui.js";

let authCallbacks = {
  routeTo: () => {},
  renderSession: () => {},
};

export async function loadMe(renderSession = authCallbacks.renderSession) {
  if (!state.tokens) return;

  try {
    state.user = await api("/api/users/me");
    state.save();
  } catch (error) {
    state.tokens = null;
    state.user = null;
    state.save();
    showToast(`Сессия недействительна: ${error.message}`, true);
  }

  renderSession();
}

async function handleAuth(event, mode) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button");
  button.disabled = true;

  try {
    const data = Object.fromEntries(new FormData(form).entries());
    state.tokens = await apiJson(`/api/auth/${mode}`, "POST", data);
    await loadMe();
    showToast(mode === "login" ? "Вход выполнен" : "Аккаунт создан");
    authCallbacks.routeTo("upload");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export async function logout() {
  try {
    if (state.tokens?.refresh_token) {
      await apiJson("/api/auth/logout", "POST", { refresh_token: state.tokens.refresh_token });
    }
  } catch (_) {
    // Client logout should still clear local tokens if backend rejects an expired token.
  }

  state.tokens = null;
  state.user = null;
  state.save();
  authCallbacks.renderSession();
  authCallbacks.routeTo("home");
}

function setAuthMode(mode) {
  qsa("[data-auth-tab]").forEach((button) => {
    const active = button.dataset.authTab === mode;
    button.classList.toggle("active", active);
    button.classList.toggle("secondary", !active);
  });
  qs("#loginForm").classList.toggle("active", mode === "login");
  qs("#signupForm").classList.toggle("active", mode === "signup");
  authCallbacks.routeTo("auth");
}

export function bindAuthModule(callbacks) {
  authCallbacks = callbacks;
  qsa("[data-auth-mode]").forEach((button) => {
    button.addEventListener("click", () => setAuthMode(button.dataset.authMode));
  });
  qsa("[data-auth-tab]").forEach((button) => {
    button.addEventListener("click", () => setAuthMode(button.dataset.authTab));
  });
  qs("#loginForm").addEventListener("submit", (event) => handleAuth(event, "login"));
  qs("#signupForm").addEventListener("submit", (event) => handleAuth(event, "signup"));
}
