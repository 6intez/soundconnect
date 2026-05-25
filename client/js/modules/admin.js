import { api, apiJson } from "../api.js";
import { state } from "../state.js";
import { escapeHtml, qs, showToast } from "../ui.js";

let adminCallbacks = {
  isAdmin: () => false,
};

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
    if (!items.length) {
      target.innerHTML = '<div class="empty">Заявок нет.</div>';
      return;
    }

    target.innerHTML = `
      <table>
        <thead><tr><th>Заявка</th><th>Матч</th><th>Статус</th><th>Review</th></tr></thead>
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
                <div class="actions-row">
                  <input data-comment="${item.deletion_request_id}" placeholder="Комментарий">
                  <button class="secondary" data-review-id="${item.deletion_request_id}" data-status="approved">OK</button>
                  <button class="danger" data-review-id="${item.deletion_request_id}" data-status="rejected">Нет</button>
                </div>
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

async function reviewDeletionRequest(event) {
  const button = event.target.closest("button[data-review-id]");
  if (!button) return;

  const id = button.dataset.reviewId;
  const comment = qs(`input[data-comment="${id}"]`)?.value || "";
  const reviewer = state.user?.email || "admin";
  button.disabled = true;

  try {
    await api(`/api/v1/admin/deletion-requests/review?deletion_request_id=${encodeURIComponent(id)}&new_status=${button.dataset.status}&admin_comment=${encodeURIComponent(comment)}&reviewer_subject=${encodeURIComponent(reviewer)}`, {
      method: "POST",
    });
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
  qs("#deletionRequestsList").addEventListener("click", reviewDeletionRequest);
}
