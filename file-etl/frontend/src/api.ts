export const appBase = import.meta.env.BASE_URL;
const configuredMaxUploadBytes = Number(import.meta.env.VITE_MAX_UPLOAD_BYTES);
export const MAX_UPLOAD_BYTES =
  Number.isSafeInteger(configuredMaxUploadBytes) && configuredMaxUploadBytes > 0
    ? configuredMaxUploadBytes
    : 10 * 1024 ** 3;

export function withBase(path: string) {
  return `${appBase}${path.replace(/^\/+/, "")}`;
}

export type Mapping = { source: string; target: string; data_type: string };
export type Column = {
  name: string;
  suggested_name: string;
  data_type: string;
  nullable: boolean;
  sample: unknown[];
};
export type Analysis = {
  format: string;
  encoding?: string;
  sheets: string[];
  members: string[];
  sheet?: string;
  member?: string;
  header_row: number;
  columns: Column[];
  preview: Record<string, unknown>[];
  sample_size: number;
  warnings: string[];
  source_crs?: string;
  has_geometry: boolean;
  analysis_error?: string;
};
export type Upload = {
  id: string;
  filename: string;
  size: number;
  status: string;
  created_at: string;
  analysis?: Analysis;
};
export type Dataset = {
  id: string;
  name: string;
  description: string;
  category: string;
  entity_type: string;
  status: string;
  record_count: number;
  error_count: number;
  created_at: string;
  upload_id: string;
  filename?: string;
  mapping: Mapping[];
  job_id?: string;
  error_message?: string;
};
export type Job = {
  id: string;
  dataset_id: string;
  dataset_name?: string;
  status: string;
  total_rows: number;
  processed_rows: number;
  error_count: number;
  error_message?: string;
  error_samples?: { row: number; message: string }[];
  created_at: string;
  completed_at?: string;
};
export type DataRecord = {
  id: string;
  entity_id: string;
  properties: Record<string, unknown>;
  geometry?: unknown;
};
export type Page<T> = {
  items: T[];
  total: number;
  page?: number;
  page_size?: number;
};
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  const response = await fetch(
    withBase(
      path.startsWith("/ngsi-ld") || path.startsWith("/contexts")
        ? path
        : `/api${path}`,
    ),
    { ...options, headers, credentials: "include" },
  );
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (
      response.status === 401 &&
      path !== "/auth/login" &&
      path !== "/auth/me" &&
      !path.includes("/records") &&
      !path.startsWith("/ngsi-ld")
    )
      window.dispatchEvent(new Event("session-expired"));
    const detail = data?.detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((x: { msg: string }) => x.msg).join(", ")
          : data?.title || `요청에 실패했습니다. (${response.status})`,
    );
  }
  return data as T;
}
export function dateText(value?: string) {
  return value
    ? new Date(value).toLocaleString("ko-KR", {
        timeZone: "Asia/Seoul",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
}
export function numberText(value: number | undefined) {
  return (value ?? 0).toLocaleString("ko-KR");
}
export function cellText(value: unknown) {
  return value === null || value === undefined
    ? "—"
    : typeof value === "object"
      ? JSON.stringify(value)
      : String(value);
}
export function sizeText(bytes: number) {
  return bytes >= 1024 ** 3
    ? `${(bytes / 1024 ** 3).toFixed(2)} GB`
    : bytes >= 1024 ** 2
      ? `${(bytes / 1024 ** 2).toFixed(1)} MB`
      : `${(bytes / 1024).toFixed(1)} KB`;
}
