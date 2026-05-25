import { state } from "./state.js";

function userKey(prefix) {
  const subject = state.user?.id || state.user?.email || "guest";
  return `soundconnect.${prefix}.${subject}`;
}

function readList(key) {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(value) ? value : [];
  } catch (_) {
    return [];
  }
}

function writeList(key, items) {
  localStorage.setItem(key, JSON.stringify(items));
}

export function getMyRequests() {
  return readList(userKey("requests"));
}

export function upsertAssetRequest(asset) {
  const key = userKey("requests");
  const items = readList(key);
  const now = new Date().toISOString();
  const index = items.findIndex((item) => item.asset_id === asset.asset_id);
  const next = {
    ...(index >= 0 ? items[index] : {}),
    asset_id: asset.asset_id,
    original_filename: asset.original_filename,
    status: asset.status,
    duration_seconds: asset.duration_seconds,
    sample_rate: asset.sample_rate,
    channels: asset.channels,
    created_at: index >= 0 ? items[index].created_at : now,
    updated_at: now,
  };

  if (index >= 0) {
    items[index] = next;
  } else {
    items.unshift(next);
  }

  writeList(key, items);
  return next;
}

export function upsertReportRequest(reportResult) {
  const source = reportResult.source_asset || {};
  const report = reportResult.report || {};
  const assetId = report.source_asset_id || source.asset_id;
  const key = userKey("requests");
  const items = readList(key);
  const now = new Date().toISOString();
  const index = items.findIndex((item) => item.asset_id === assetId);
  const next = {
    ...(index >= 0 ? items[index] : {}),
    asset_id: assetId,
    original_filename: source.original_filename || items[index]?.original_filename || "Аудиозапись",
    status: source.status || items[index]?.status || "processed",
    duration_seconds: source.duration_seconds ?? items[index]?.duration_seconds,
    sample_rate: source.sample_rate ?? items[index]?.sample_rate,
    channels: source.channels ?? items[index]?.channels,
    report_id: report.report_id,
    items_count: reportResult.items_count || reportResult.items?.length || 0,
    created_at: index >= 0 ? items[index].created_at : now,
    updated_at: now,
  };

  if (index >= 0) {
    items[index] = next;
  } else {
    items.unshift(next);
  }

  writeList(key, items);
  return next;
}

export function markDeletionRequest(reportId, reportItemId) {
  const key = userKey("deletionRequests");
  const items = readList(key);
  const requestKey = `${reportId}:${reportItemId}`;

  if (!items.some((item) => item.key === requestKey)) {
    items.unshift({
      key: requestKey,
      report_id: reportId,
      report_item_id: reportItemId,
      created_at: new Date().toISOString(),
    });
    writeList(key, items);
  }
}

export function hasDeletionRequest(reportId, reportItemId) {
  const requestKey = `${reportId}:${reportItemId}`;
  return readList(userKey("deletionRequests")).some((item) => item.key === requestKey);
}
