export type CatalogEntry = {
  id: number;
  name: string;
  category: string;
  provider?: string;
  collection_method?: string;
  reference_url?: string;
  note?: string;
};
export type SourceCatalog = { items: CatalogEntry[]; excluded: CatalogEntry[] };
export type SourceInput = {
  name: string;
  description: string;
  catalog_id: number | null;
  url: string;
  mode: "direct" | "page";
  link_selector: string;
  detail_link_selector: string;
  max_pages: number;
  filename_pattern: string;
  category: string;
  interval_minutes: number;
  enabled: boolean;
  max_files: number;
};
export type CrawlSource = SourceInput & {
  id: string;
  created_at: string;
  updated_at: string;
  last_run_at?: string;
  next_run_at?: string;
  last_status?: string;
  last_error?: string;
};
export type CrawlRun = {
  id: string;
  source_id: string;
  source_name: string;
  status: "queued" | "running" | "completed" | "failed" | "partial";
  trigger: "manual" | "scheduled";
  discovered_count: number;
  downloaded_count: number;
  skipped_count: number;
  error_count: number;
  error_message?: string;
  created_at: string;
  started_at?: string;
  completed_at?: string;
};
export type CrawlFile = {
  id: string;
  source_id: string;
  source_name: string;
  run_id: string;
  upload_id: string;
  filename: string;
  size: number;
  sha256: string;
  download_url: string;
  created_at: string;
  analysis_status: string;
};
export const emptySource: SourceInput = {
  name: "",
  description: "",
  catalog_id: null,
  url: "",
  mode: "direct",
  link_selector: "a[href]",
  detail_link_selector: "",
  max_pages: 3,
  filename_pattern: "*",
  category: "공공데이터",
  interval_minutes: 1440,
  enabled: false,
  max_files: 10,
};
export function sourceInput(source: CrawlSource): SourceInput {
  return Object.fromEntries(
    Object.keys(emptySource).map((key) => [
      key,
      source[key as keyof SourceInput] ?? emptySource[key as keyof SourceInput],
    ]),
  ) as SourceInput;
}
