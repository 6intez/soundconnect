import { api, apiJson } from "../api.js";
import { state } from "../state.js";
import { escapeHtml, qs, showToast } from "../ui.js";

let adminCallbacks = {
  isAdmin: () => false,
};

const deletionRequestsById = new Map();
let pendingReviewRequest = null;
let sourceAudioUrl = null;

function authHeaders() {
  return state.tokens?.access_token ? { Authorization: `Bearer ${state.tokens.access_token}` } : {};
}

function clearSourceAudio() {
  const audio = qs("#adminSourceAudio");
  audio.removeAttribute("src");
  audio.load();

  if (sourceAudioUrl) {
    URL.revokeObjectURL(sourceAudioUrl);
    sourceAudioUrl = null;
  }
}

async function loadSourceAudio(assetId) {
  clearSourceAudio();
  qs("#adminSourceAudioStatus").textContent = "Загружаю пользовательский файл...";

  try {
    const response = await fetch(`${state.gateway}/api/v1/assets/${encodeURIComponent(assetId)}/audio`, {
      headers: authHeaders(),
    });

    if (!response.ok) {
      const message = await response.text();
      throw new Error(message || `HTTP ${response.status}`);
    }

    sourceAudioUrl = URL.createObjectURL(await response.blob());
    qs("#adminSourceAudio").src = sourceAudioUrl;
    qs("#adminSourceAudioStatus").textContent = "Можно прослушать загруженную пользователем запись.";
  } catch (error) {
    qs("#adminSourceAudioStatus").textContent = `Не удалось загрузить аудио: ${error.message}`;
  }
}

export async function refreshUsers() {
  if (!adminCallbacks.isAdmin()) return;
  const target = qs("#usersList");
  target.innerHTML = '<div class="empty">Загружаю пользователей...</div>';

  try {
    const users = await api("/api/users");
    target.innerHTML = `
      <table>
        <thead><tr><th>Email</th><th>Статус</th><th>Действие</th></tr></thead>
        <tbody>
          ${users.map((user) => `
            <tr>
              <td>
                <strong>${escapeHtml(user.email)}</strong>
                <div class="mono">id: ${escapeHtml(user.id)}</div>
              </td>
              <td><span class="badge ${user.is_active ? "ok" : "warn"}">${user.is_active ? "active" : "blocked"}</span></td>
              <td>
                <button class="${user.is_active ? "danger" : "secondary"}" data-user-id="${user.id}" data-active="${!user.is_active}">
                  ${user.is_active ? "Отключить" : "Включить"}
                </button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  } catch (error) {
    target.innerHTML = `<div class="empty">Ошибка: ${escapeHtml(error.message)}</div>`;
  }
}

async function toggleUser(event) {
  const button = event.target.closest("button[data-user-id]");
  if (!button) return;

  button.disabled = true;
  try {
    await apiJson(`/api/users/${button.dataset.userId}`, "PUT", {
      is_active: button.dataset.active === "true",
    });
    await refreshUsers();
    showToast("Статус пользователя обновлён");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export async function refreshDeletionRequests() {
  if (!adminCallbacks.isAdmin()) return;
  const target = qs("#deletionRequestsList");
  const status = qs("#deletionStatus").value;
  target.innerHTML = '<div class="empty">Загружаю заявки...</div>';

  try {
    const suffix = status ? `?status=${encodeURIComponent(status)}` : "";
    const data = await api(`/api/v1/deletion-requests${suffix}`);
    const items = data.items || [];
    deletionRequestsById.clear();
    items.forEach((item) => deletionRequestsById.set(String(item.deletion_request_id), item));

    if (!items.length) {
      target.innerHTML = '<div class="empty">Заявок нет.</div>';
      return;
    }

    target.innerHTML = `
      <table>
        <thead><tr><th>Заявка</th><th>Матч</th><th>Статус</th><th>Рассмотрение</th></tr></thead>
        <tbody>
          ${items.map((item) => `
            <tr>
              <td>
                <strong>${escapeHtml(item.requester_subject || "без автора")}</strong>
                <div>${escapeHtml(item.request_reason || "причина не указана")}</div>
                <div class="mono">${escapeHtml(item.deletion_request_id)}</div>
              </td>
              <td>
                ${escapeHtml(item.source_original_filename || item.source_asset_id)}
                <div class="muted">match: ${escapeHtml(item.matched_original_filename || item.matched_asset_id)}</div>
              </td>
              <td><span class="badge ${item.status === "pending_review" ? "warn" : "ok"}">${escapeHtml(item.status)}</span></td>
              <td>
                <button class="secondary" data-review-id="${escapeHtml(item.deletion_request_id)}">Рассмотреть</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  } catch (error) {
    target.innerHTML = `<div class="empty">Ошибка: ${escapeHtml(error.message)}</div>`;
  }
}

function closeReviewForm() {
  pendingReviewRequest = null;
  clearSourceAudio();
  qs("#adminReviewComment").value = "";
  qs("#adminReviewModal").classList.add("hidden");
  qs("#adminReviewModal").setAttribute("aria-hidden", "true");
}

function openReviewForm(event) {
  const button = event.target.closest("button[data-review-id]");
  if (!button) return;

  const id = button.dataset.reviewId;
  const item = deletionRequestsById.get(String(id));
  if (!item) return;

  pendingReviewRequest = item;
  qs("#adminReviewTarget").textContent = item.requester_subject || "без автора";
  qs("#adminReviewDetails").innerHTML = `
    <div>
      <span class="muted">Причина</span>
      <strong>${escapeHtml(item.request_reason || "причина не указана")}</strong>
    </div>
    <div>
      <span class="muted">Исходная запись</span>
      <strong>${escapeHtml(item.source_original_filename || item.source_asset_id)}</strong>
    </div>
    <div>
      <span class="muted">Найденное совпадение</span>
      <strong>${escapeHtml(item.matched_original_filename || item.matched_asset_id)}</strong>
    </div>
    <div>
      <span class="muted">Текущий статус</span>
      <strong>${escapeHtml(item.status)}</strong>
    </div>
  `;
  qs("#adminSourceAudioTitle").textContent = item.source_original_filename || "Пользовательская запись";
  qs("#adminMatchedAudioTitle").textContent = item.matched_original_filename || "Эталонный трек";
  qs("#adminReviewStatus").value = item.status === "rejected" ? "rejected" : "approved";
  qs("#adminReviewComment").value = "";
  qs("#adminReviewModal").classList.remove("hidden");
  qs("#adminReviewModal").setAttribute("aria-hidden", "false");
  qs("#adminReviewComment").focus();
  loadSourceAudio(item.source_asset_id);
}

async function submitReviewForm(event) {
  event.preventDefault();
  if (!pendingReviewRequest) return;

  const id = pendingReviewRequest.deletion_request_id;
  const comment = qs("#adminReviewComment").value.trim();
  const newStatus = qs("#adminReviewStatus").value;
  const reviewer = state.user?.email || "admin";
  const button = event.currentTarget.querySelector("button[type='submit']");
  button.disabled = true;

  try {
    await api(`/api/v1/admin/deletion-requests/review?deletion_request_id=${encodeURIComponent(id)}&new_status=${encodeURIComponent(newStatus)}&admin_comment=${encodeURIComponent(comment)}&reviewer_subject=${encodeURIComponent(reviewer)}`, {
      method: "POST",
    });
    closeReviewForm();
    await refreshDeletionRequests();
    showToast("Заявка обновлена");
  } catch (error) {
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export function bindAdminModule(callbacks) {
  adminCallbacks = callbacks;
  qs("#refreshUsersBtn").addEventListener("click", refreshUsers);
  qs("#usersList").addEventListener("click", toggleUser);
  qs("#refreshDeletionBtn").addEventListener("click", refreshDeletionRequests);
  qs("#deletionStatus").addEventListener("change", refreshDeletionRequests);
  qs("#deletionRequestsList").addEventListener("click", openReviewForm);
  qs("#adminReviewForm").addEventListener("submit", submitReviewForm);
  qs("#adminReviewModal").addEventListener("click", (event) => {
    if (event.target.closest("[data-close-admin-review-modal]")) closeReviewForm();
  });
}
