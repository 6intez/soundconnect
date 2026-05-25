import { api } from "../api.js";
import { state } from "../state.js";
import { qs, showToast } from "../ui.js";
import { upsertAssetRequest, upsertReportRequest } from "../history.js";

function appendStatus(message) {
  const box = qs("#uploadStatus");
  const time = new Date().toLocaleTimeString("ru-RU");
  box.textContent = `${box.textContent}\n[${time}] ${message}`.trim();
}

async function uploadAudio(event) {
  event.preventDefault();
  const file = qs("#audioFile").files[0];
  if (!file) return;

  const button = event.currentTarget.querySelector("button");
  button.disabled = true;
  qs("#uploadStatus").textContent = "";

  try {
    appendStatus(`Загрузка файла ${file.name}`);
    const source = encodeURIComponent(qs("#uploadSource").value || "client-upload");
    const filename = encodeURIComponent(file.name);
    const asset = await api(`/api/v1/assets/upload/raw?filename=${filename}&source=${source}`, {
      method: "POST",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    });
    appendStatus(`Файл сохранён: ${asset.asset_id}`);
    upsertAssetRequest(asset);

    if (qs("#autoBuild").checked) {
      appendStatus("Построение embedding и chroma");
      await api(`/api/v1/embeddings/build/${asset.asset_id}`, { method: "POST" });
      appendStatus("Embedding построен");
    }

    if (qs("#autoReport").checked) {
      appendStatus("Создание отчёта совпадений");
      state.lastReport = await api(`/api/v1/reports?asset_id=${asset.asset_id}&top_k=5`, { method: "POST" });
      appendStatus(`Отчёт создан: ${state.lastReport.report.report_id}`);
      upsertReportRequest(state.lastReport);
    }

    showToast("Аудиозапись обработана");
  } catch (error) {
    appendStatus(`Ошибка: ${error.message}`);
    showToast(error.message, true);
  } finally {
    button.disabled = false;
  }
}

export function bindUploadModule() {
  qs("#uploadForm").addEventListener("submit", uploadAudio);
}
