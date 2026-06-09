import { state } from "./js/state.js";
import { loadMe, logout, bindAuthModule } from "./js/modules/auth.js";
import { bindUploadModule } from "./js/modules/upload.js";
import { bindResultsModule, refreshAssets } from "./js/modules/results.js";
import { bindAdminModule, refreshDeletionRequests, refreshUsers } from "./js/modules/admin.js";
import { qs, qsa, showToast } from "./js/ui.js";

const titles = {
  home: ["SoundConnect", "Сервис поиска совпадений в аудиозаписях"],
  auth: ["Авторизация", "Войдите или создайте аккаунт"],
  upload: ["Загрузка аудио", "Файл отправляется на обработку"],
  results: ["Результаты", "Просмотр аудио, совпадений, отчётов и заявок на удаление"],
  admin: ["Админка", "Блокировка пользователей и разбор заявок на удаление"],
};

export function isAdmin() {
  return Boolean(state.user && Array.isArray(state.user.roles) && state.user.roles.includes("admin"));
}

export function renderSession() {
  const email = state.user?.email || "Гость";
  const roles = state.user?.roles?.length ? state.user.roles.join(", ") : "нет роли";
  qs("#sessionEmail").textContent = email;
  qs("#sessionRoles").textContent = state.tokens ? `Роли: ${roles}` : "Войдите, чтобы открыть модули";
  qs("#logoutBtn").classList.toggle("hidden", !state.tokens);

  qsa(".protected").forEach((button) => button.classList.toggle("locked", !state.tokens));
  qsa(".guest-only").forEach((button) => button.classList.toggle("hidden", Boolean(state.tokens)));
  qsa(".admin-only").forEach((button) => button.classList.toggle("hidden", !isAdmin()));
}

export function routeTo(nextRoute) {
  if (nextRoute === "auth" && state.tokens) {
    showToast("Вы уже вошли в систему");
    nextRoute = "upload";
  }
  if (!["home", "auth"].includes(nextRoute) && !state.tokens) {
    showToast("Сначала войдите в систему", true);
    nextRoute = "auth";
  }
  if (nextRoute === "admin" && !isAdmin()) {
    showToast("Админка доступна только пользователям с ролью admin", true);
    nextRoute = "results";
  }

  state.route = nextRoute;
  const [title, subtitle] = titles[nextRoute];
  qs("#pageTitle").textContent = title;
  qs("#pageSubtitle").textContent = subtitle;

  qsa(".view").forEach((view) => view.classList.remove("active"));
  qs(`#${nextRoute}View`).classList.add("active");
  qsa(".nav-link").forEach((button) => button.classList.toggle("active", button.dataset.route === nextRoute));

  if (nextRoute === "results") refreshAssets();
  if (nextRoute === "admin") {
    refreshUsers();
    refreshDeletionRequests();
  }
}

function bindShell() {
  qsa(".nav-link").forEach((button) => button.addEventListener("click", () => routeTo(button.dataset.route)));
  qs("#logoutBtn").addEventListener("click", logout);
}

bindShell();
bindAuthModule({ routeTo, renderSession });
bindUploadModule();
bindResultsModule();
bindAdminModule({ isAdmin });

renderSession();
loadMe(renderSession).then(() => routeTo(state.tokens ? "upload" : "home"));
