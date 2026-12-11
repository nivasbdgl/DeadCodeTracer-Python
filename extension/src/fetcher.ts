import * as fs from "node:fs/promises";
import * as path from "node:path";
import { DeadTraceReport, FetchFailure } from "./types";

export interface FetchBatchResult {
  reports: DeadTraceReport[];
  failures: FetchFailure[];
}

function isValidReport(value: unknown): value is DeadTraceReport {
  if (!value || typeof value !== "object") {
    return false;
  }
  const obj = value as Record<string, unknown>;
  return (
    typeof obj.schema_version === "number" &&
    Array.isArray(obj.unused_functions) &&
    Array.isArray(obj.partially_used_functions)
  );
}

async function fetchSingleHttp(
  url: string,
  authToken: string,
  timeoutMs = 5000
): Promise<DeadTraceReport> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (authToken.trim()) {
      headers.Authorization = `Bearer ${authToken.trim()}`;
    }
    const response = await fetch(url, { headers, signal: controller.signal });
    if (!response.ok) {
      throw new Error(`HTTP ${response.status} ${response.statusText}`);
    }
    const data: unknown = await response.json();
    if (!isValidReport(data)) {
      throw new Error("Malformed DeadTrace JSON report");
    }
    return data;
  } finally {
    clearTimeout(timer);
  }
}

async function loadSingleSource(
  source: string,
  workspaceRoot: string,
  authToken: string
): Promise<DeadTraceReport> {
  const trimmed = source.trim();
  if (/^https?:\/\//i.test(trimmed)) {
    return fetchSingleHttp(trimmed, authToken);
  }
  const resolved = path.isAbsolute(trimmed)
    ? trimmed
    : path.resolve(workspaceRoot, trimmed);
  const raw = await fs.readFile(resolved, "utf-8");
  const parsed: unknown = JSON.parse(raw);
  if (!isValidReport(parsed)) {
    throw new Error(`Malformed DeadTrace JSON in ${resolved}`);
  }
  return parsed;
}

export async function fetchFlaskEndpoints(
  endpoints: string[],
  authToken: string
): Promise<FetchBatchResult> {
  const clean = endpoints.map((e) => e.trim()).filter(Boolean);
  const settled = await Promise.allSettled(
    clean.map((url) => fetchSingleHttp(url, authToken))
  );

  const reports: DeadTraceReport[] = [];
  const failures: FetchFailure[] = [];

  settled.forEach((result, idx) => {
    if (result.status === "fulfilled") {
      reports.push(result.value);
    } else {
      const reason =
        result.reason instanceof Error ? result.reason.message : String(result.reason);
      failures.push({ source: clean[idx], reason });
    }
  });

  return { reports, failures };
}

export async function fetchReportSources(
  sources: string[],
  workspaceRoot: string,
  authToken: string
): Promise<FetchBatchResult> {
  const clean = sources.map((s) => s.trim()).filter(Boolean);
  const settled = await Promise.allSettled(
    clean.map((src) => loadSingleSource(src, workspaceRoot, authToken))
  );

  const reports: DeadTraceReport[] = [];
  const failures: FetchFailure[] = [];

  settled.forEach((result, idx) => {
    if (result.status === "fulfilled") {
      reports.push(result.value);
    } else {
      const reason =
        result.reason instanceof Error ? result.reason.message : String(result.reason);
      failures.push({ source: clean[idx], reason });
    }
  });

  return { reports, failures };
}
