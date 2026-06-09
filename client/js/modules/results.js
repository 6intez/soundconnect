import { api } from "../api.js";
import { state } from "../state.js";
import {
  getMyRequests,
  hasDeletionRequest,
  markDeletionRequest,
  upsertReportRequest,
} from "../history.js";
import { escapeHtml, fmtNumber, qs, showToast } from "../ui.js";

let pendingDeletionRequest = null;

function matchPercent(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "0%";
  const percent = number <= 1 ? number * 100 : number;
  return `${Math.max(0, Math.min(100, percent)).toFixed(1)}%`;
}

function formatDate(value) {
  if (!value) return "";
  return new Date(value).toLocaleString("ru-RU", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export async function refreshAssets() {
  if (!state.tokens) return;
  const target = qs("#assetsList");
  target.innerHTML = '<div class="empty">Загружаю ваши проверки...</div>';

  try {
    const [assetsResult, reportsResult] = await Promise.all([
      api("/api/v1/assets"),
      api("/api/v1/reports"),
    ]);
    renderMyRequests(mergeAssetsAndReports(assetsResult.items || [], reportsResult.items || []));
  } catch (error) {
    showToast(error.message, true);
    renderMyRequests(getMyRequests());
  }
}

function mergeAssetsAndReports(assets, reports) {
  const reportsByAsset = new Map(reports.map((report) => [report.source_asset_id, report]));

  return assets.map((asset) => {
    const report = reportsByAsset.get(asset.asset_id);
    return {
      asset_id: asset.asset_id,
      original_filename: asset.original_filename,
      status: asset.status,
      duration_seconds: asset.duration_seconds,
      sample_rate: asset.sample_rate,
      channels: asset.channels,
      created_at: asset.created_at,
      updated_at: report?.updated_at || asset.updated_at,
      report_id: report?.report_id,
      items_count: report?.items_count || 0,
    };
  });
}

function renderMyRequests(items = getMyRequests()) {
  const target = qs("#assetsList");

  if (!items.length) {
    target.innerHTML = `
      <div class="empty">
        Здесь появятся ваши загруженные песни и результаты проверок. Сначала загрузите аудиозапись в модуле загрузки.
      </div>
    `;
    qs("#reportDetails").innerHTML = '<div class="empty">Пока нечего отображать.</div>';
    return;
  }

  target.innerHTML = items.map((item) => `
    <article class="request-card ${state.lastReport?.report?.source_asset_id === item.asset_id ? "active" : ""}">
      <div>
        <strong>${escapeHtml(item.original_filename)}</strong>
        <span class="muted">${formatDate(item.updated_at || item.created_at)}</span>
      </div>
      <div class="request-meta">
        <span class="badge ${item.report_id ? "ok" : "warn"}">${item.report_id ? "проверено" : "без отчёта"}</span>
        <span>${fmtNumber(item.duration_seconds)} сек.</span>
        <span>${escapeHtml(item.sample_rate || "")} Hz</span>
      </div>
      <button data-open-request="${escapeHtml(item.asset_id)}">
        ${item.report_id ? "Показать похожие" : "Найти похожие"}
      </button>
    </article>
  `).join("");
}

async function openRequest(event) {
  const button = event.target.closest("button[data-open-request]");
  if (!button) return;

  const assetId = button.dataset.openRequest;
  const request = getMyRequests().find((item) => item.asset_id === assetId);
  if (!request) return;

  button.disabled = true;
  qs("#reportDetails").innerHTML = '<div class="empty">Загружаю результаты проверки...</div>';

  try {
    let report;
    if (request.report_id) {
      report = await api(`/api/v1/reports/${encodeURIComponent(request.report_id)}`);
    } else {
      report = await api(`/api/v1/reports?asset_id=${encodeURIComponent(assetId)}&top_k=5`, { method: "POST" });
      upsertReportRequest(report);
      refreshAssets();
    }

    state.lastReport = report;
    renderReport(report);
  } catch (error) {
    qs("#reportDetails").innerHTML = `<div class="empty">Ошибка: ${escapeHtml(error.message)}</div>`;
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export function renderReport(report) {
  const source = report.source_asset || {};
  const reportId = report.report.report_id;
  const items = report.items || [];

  qs("#reportDetails").innerHTML = `
    <div class="result-summary">
      <div>
        <span class="muted">Выбранная песня</span>
        <strong>${escapeHtml(source.original_filename || "Аудиозапись")}</strong>
      </div>
      <span class="badge ok">${items.length} совпадений</span>
    </div>

    <div class="match-list">
      ${items.length ? items.map((item) => {
        const alreadySent = hasDeletionRequest(reportId, item.item_id);
        return `
          <article class="match-card">
            <div class="match-main">
              <strong>${escapeHtml(item.matched_asset?.original_filename || "Похожая запись")}</strong>
              <span class="muted">Совпадение ${matchPercent(item.final_match_score)}</span>
            </div>
            <div class="match-actions">
              <button class="secondary" disabled>Послушать позже</button>
              <button
                class="${alreadySent ? "secondary" : "danger"}"
                data-delete-item="${escapeHtml(item.item_id)}"
                data-delete-title="${escapeHtml(item.matched_asset?.original_filename || "Похожая запись")}"
                ${alreadySent ? "disabled" : ""}
              >
                ${alreadySent ? "Заявка отправлена" : "Запросить удаление"}
              </button>
            </div>
          </article>
        `;
      }).join("") : '<div class="empty">Похожих записей пока нет.</div>'}
    </div>
  `;
}

function closeDeletionRequestForm() {
  pendingDeletionRequest = null;
  qs("#deletionReason").value = "";
  qs("#deletionRequestModal").classList.add("hidden");
  qs("#deletionRequestModal").setAttribute("aria-hidden", "true");
}

function openDeletionRequestForm(event) {
  const button = event.target.closest("button[data-delete-item]");
  if (!button || !state.lastReport) return;

  const reportId = state.lastReport.report.report_id;
  const itemId = button.dataset.deleteItem;

  if (hasDeletionRequest(reportId, itemId)) {
    showToast("Заявка по этой записи уже отправлена", true);
    return;
  }

  pendingDeletionRequest = {
    reportId,
    itemId,
    title: button.dataset.deleteTitle || "Похожая запись",
  };

  qs("#deletionRequestTarget").textContent = pendingDeletionRequest.title;
  qs("#deletionReason").value = "";
  qs("#deletionRequestModal").classList.remove("hidden");
  qs("#deletionRequestModal").setAttribute("aria-hidden", "false");
  qs("#deletionReason").focus();
}

async function submitDeletionRequest(event) {
  event.preventDefault();
  if (!pendingDeletionRequest) return;

  const { reportId, itemId } = pendingDeletionRequest;
  const reason = qs("#deletionReason").value.trim();
  const requester = state.user?.email || "";
  const button = event.currentTarget.querySelector("button[type='submit']");
  button.disabled = true;

  try {
    await api(`/api/v1/deletion-requests?report_id=${encodeURIComponent(reportId)}&report_item_id=${encodeURIComponent(itemId)}&request_reason=${encodeURIComponent(reason)}&requester_subject=${encodeURIComponent(requester)}`, {
      method: "POST",
    });
    markDeletionRequest(reportId, itemId);
    closeDeletionRequestForm();
    renderReport(state.lastReport);
    showToast("Заявка на удаление создана");
  } catch (error) {
    if (String(error.message).includes("duplicate") || String(error.message).includes("Unique")) {
      markDeletionRequest(reportId, itemId);
      closeDeletionRequestForm();
      renderReport(state.lastReport);
      showToast("Заявка по этой записи уже была создана");
      return;
    }
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export function bindResultsModule() {
  qs("#refreshAssetsBtn").addEventListener("click", refreshAssets);
  qs("#assetsList").addEventListener("click", openRequest);
  qs("#reportDetails").addEventListener("click", openDeletionRequestForm);
  qs("#deletionRequestForm").addEventListener("submit", submitDeletionRequest);
  qs("#deletionRequestModal").addEventListener("click", (event) => {
    if (event.target.closest("[data-close-deletion-modal]")) closeDeletionRequestForm();
  });
}
