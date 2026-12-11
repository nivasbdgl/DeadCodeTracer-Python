export interface ReportSourceMeta {
  mode: "http" | "file";
  host: string;
  pid: number;
  git_sha: string | null;
}

export interface UnusedFunctionEntry {
  file: string;
  function: string;
  start_line: number;
  end_line: number;
}

export interface PartiallyUsedFunctionEntry {
  file: string;
  function: string;
  start_line: number;
  end_line: number;
  unused_lines: number[];
}

export interface DeadTraceReport {
  schema_version: number;
  started_at: string;
  generated_at: string;
  uptime_seconds?: number;
  source: ReportSourceMeta;
  unused_functions: UnusedFunctionEntry[];
  partially_used_functions: PartiallyUsedFunctionEntry[];
}

export interface FetchFailure {
  source: string;
  reason: string;
}

export interface MergedUnusedFunction extends UnusedFunctionEntry {
  observedNodes: number;
  totalReachableNodes: number;
}

export interface MergedUnusedLine {
  file: string;
  function: string;
  line: number;
  observedNodes: number;
  totalReachableNodes: number;
}

export interface MergedReportState {
  reachableNodes: number;
  totalNodes: number;
  failures: FetchFailure[];
  windowStart: string | null;
  windowEnd: string | null;
  maxUptimeSeconds: number;
  localGitSha: string | null;
  remoteGitShas: string[];
  hasCommitMismatch: boolean;
  hasMixedFleetCommits: boolean;
  unusedByFile: Map<string, MergedUnusedFunction[]>;
  unusedLinesByFile: Map<string, MergedUnusedLine[]>;
  totalUnusedFunctions: number;
  totalUnusedLines: number;
  rawReports: DeadTraceReport[];
}
