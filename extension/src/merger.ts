import {
  DeadTraceReport,
  FetchFailure,
  MergedReportState,
  MergedUnusedFunction,
  MergedUnusedLine,
} from "./types";

export function normalizeReportPath(rawPath: string, remoteRoot = ""): string {
  let normalized = rawPath.replace(/\\/g, "/").replace(/^\.\//, "");
  if (remoteRoot) {
    const cleanRoot = remoteRoot.replace(/\\/g, "/").replace(/\/+$/, "");
    if (cleanRoot && normalized.startsWith(cleanRoot + "/")) {
      normalized = normalized.slice(cleanRoot.length + 1);
    }
  }
  return normalized;
}

export function commitsMatch(localSha: string | null, remoteSha: string | null): boolean {
  if (!localSha || !remoteSha) {
    return true;
  }
  const a = localSha.trim().toLowerCase();
  const b = remoteSha.trim().toLowerCase();
  if (!a || !b) {
    return true;
  }
  return a === b || a.startsWith(b) || b.startsWith(a);
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "0s";
  }
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) {
    return `${hours}h ${minutes}m`;
  }
  if (minutes > 0) {
    return `${minutes}m ${secs}s`;
  }
  return `${secs}s`;
}

function functionKey(file: string, fn: string, startLine: number, endLine: number): string {
  return `${file}::${fn}::${startLine}:${endLine}`;
}

/**
 * Union-merge N DeadTrace reports across a fleet or multiple runs.
 * A function is dead only if it appears in `unused_functions` of every reachable report.
 * A line inside a function is dead only if it was never observed on any reachable node
 * (i.e. present in `unused_lines` or the enclosing function was in `unused_functions` in every report).
 */
export function mergeReports(
  reports: DeadTraceReport[],
  totalNodes: number,
  failures: FetchFailure[],
  localGitSha: string | null,
  remoteRoot = ""
): MergedReportState {
  const reachableNodes = reports.length;
  const unusedByFile = new Map<string, MergedUnusedFunction[]>();
  const unusedLinesByFile = new Map<string, MergedUnusedLine[]>();

  if (reachableNodes === 0) {
    return {
      reachableNodes: 0,
      totalNodes,
      failures,
      windowStart: null,
      windowEnd: null,
      maxUptimeSeconds: 0,
      localGitSha,
      remoteGitShas: [],
      hasCommitMismatch: false,
      hasMixedFleetCommits: false,
      unusedByFile,
      unusedLinesByFile,
      totalUnusedFunctions: 0,
      totalUnusedLines: 0,
      rawReports: [],
    };
  }

  let windowStart: string | null = null;
  let windowEnd: string | null = null;
  let maxUptimeSeconds = 0;
  const remoteShaSet = new Set<string>();

  interface FuncInfo {
    file: string;
    function: string;
    start_line: number;
    end_line: number;
  }

  const perReportUnusedFuncs: Array<Map<string, FuncInfo>> = [];
  const perReportPartialLines: Array<Map<string, Set<number>>> = [];
  const allCandidateFuncs = new Map<string, FuncInfo>();

  for (const report of reports) {
    if (report.started_at && (!windowStart || report.started_at < windowStart)) {
      windowStart = report.started_at;
    }
    if (report.generated_at && (!windowEnd || report.generated_at > windowEnd)) {
      windowEnd = report.generated_at;
    }
    if (typeof report.uptime_seconds === "number" && report.uptime_seconds > maxUptimeSeconds) {
      maxUptimeSeconds = report.uptime_seconds;
    }
    if (report.source?.git_sha) {
      remoteShaSet.add(report.source.git_sha.trim());
    }

    const unusedMap = new Map<string, FuncInfo>();
    for (const fn of report.unused_functions ?? []) {
      const file = normalizeReportPath(fn.file, remoteRoot);
      const key = functionKey(file, fn.function, fn.start_line, fn.end_line);
      const info: FuncInfo = {
        file,
        function: fn.function,
        start_line: fn.start_line,
        end_line: fn.end_line,
      };
      unusedMap.set(key, info);
      allCandidateFuncs.set(key, info);
    }
    perReportUnusedFuncs.push(unusedMap);

    const partialMap = new Map<string, Set<number>>();
    for (const fn of report.partially_used_functions ?? []) {
      const file = normalizeReportPath(fn.file, remoteRoot);
      const key = functionKey(file, fn.function, fn.start_line, fn.end_line);
      const info: FuncInfo = {
        file,
        function: fn.function,
        start_line: fn.start_line,
        end_line: fn.end_line,
      };
      allCandidateFuncs.set(key, info);
      partialMap.set(key, new Set(fn.unused_lines ?? []));
    }
    perReportPartialLines.push(partialMap);
  }

  let totalUnusedFunctions = 0;
  let totalUnusedLines = 0;

  for (const [key, info] of allCandidateFuncs.entries()) {
    const unusedOnAllNodes = perReportUnusedFuncs.every((m) => m.has(key));
    if (unusedOnAllNodes) {
      const list = unusedByFile.get(info.file) ?? [];
      list.push({
        file: info.file,
        function: info.function,
        start_line: info.start_line,
        end_line: info.end_line,
        observedNodes: 0,
        totalReachableNodes: reachableNodes,
      });
      unusedByFile.set(info.file, list);
      totalUnusedFunctions++;
      continue;
    }

    // Collect candidate unhit lines from any node where this function was partial.
    const candidateLines = new Set<number>();
    for (const partialMap of perReportPartialLines) {
      const lines = partialMap.get(key);
      if (lines) {
        for (const ln of lines) {
          candidateLines.add(ln);
        }
      }
    }

    for (const line of Array.from(candidateLines).sort((a, b) => a - b)) {
      // A line is dead across the fleet only if every node either:
      // 1) didn't run the function at all (in unusedMap), or
      // 2) ran the function partially and still has `line` in unused_lines.
      // If any node executed the function completely (neither in unusedMap nor partialMap),
      // or executed it partially without `line` in unused_lines, then `line` was observed!
      let observedCount = 0;
      for (let i = 0; i < reachableNodes; i++) {
        const isFnUnused = perReportUnusedFuncs[i].has(key);
        const partialLines = perReportPartialLines[i].get(key);
        if (!isFnUnused && (!partialLines || !partialLines.has(line))) {
          observedCount++;
        }
      }

      if (observedCount === 0) {
        const list = unusedLinesByFile.get(info.file) ?? [];
        list.push({
          file: info.file,
          function: info.function,
          line,
          observedNodes: 0,
          totalReachableNodes: reachableNodes,
        });
        unusedLinesByFile.set(info.file, list);
        totalUnusedLines++;
      }
    }
  }

  const remoteGitShas = Array.from(remoteShaSet);
  const hasMixedFleetCommits = remoteGitShas.length > 1;
  const hasCommitMismatch =
    hasMixedFleetCommits ||
    remoteGitShas.some((remoteSha) => !commitsMatch(localGitSha, remoteSha));

  return {
    reachableNodes,
    totalNodes,
    failures,
    windowStart,
    windowEnd,
    maxUptimeSeconds,
    localGitSha,
    remoteGitShas,
    hasCommitMismatch,
    hasMixedFleetCommits,
    unusedByFile,
    unusedLinesByFile,
    totalUnusedFunctions,
    totalUnusedLines,
    rawReports: reports,
  };
}
