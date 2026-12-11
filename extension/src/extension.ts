import { execFile } from "node:child_process";
import * as fs from "node:fs/promises";
import * as path from "node:path";
import { promisify } from "node:util";
import * as vscode from "vscode";
import { DeadTraceCodeLensProvider } from "./codelens";
import { DeadTraceDecorator } from "./decorations";
import { fetchFlaskEndpoints, fetchReportSources } from "./fetcher";
import { formatDuration, mergeReports } from "./merger";
import { MergedReportState } from "./types";

const execFileAsync = promisify(execFile);

let currentState: MergedReportState | null = null;
let pollTimer: NodeJS.Timeout | undefined;
let lastWarnedMismatchKey = "";

async function resolveLocalGitSha(workspaceRoot: string | undefined): Promise<string | null> {
  if (!workspaceRoot) {
    return null;
  }
  try {
    const { stdout } = await execFileAsync("git", ["rev-parse", "HEAD"], {
      cwd: workspaceRoot,
      timeout: 2000,
    });
    return stdout.trim() || null;
  } catch {
    return null;
  }
}

function getWorkspaceRoot(): string | undefined {
  return vscode.workspace.workspaceFolders?.[0]?.uri.fsPath;
}

function getConfig() {
  const cfg = vscode.workspace.getConfiguration("deadtrace");
  return {
    workflow: cfg.get<"flask-multi-ip" | "on-demand-files">("workflow", "flask-multi-ip"),
    flaskEndpoints: cfg.get<string[]>("flaskEndpoints", []),
    authToken: cfg.get<string>("authToken", ""),
    reportSources: cfg.get<string[]>("reportSources", []),
    refreshIntervalSeconds: Math.max(5, cfg.get<number>("refreshIntervalSeconds", 30)),
    showInlineHints: cfg.get<boolean>("showInlineHints", true),
    remoteRoot: cfg.get<string>("remoteRoot", ""),
  };
}

function updateStatusBar(
  statusBar: vscode.StatusBarItem,
  state: MergedReportState | null,
  workflow: string
): void {
  if (!state) {
    statusBar.text = "$(pulse) DeadTrace: Idle";
    statusBar.tooltip = "Click to view DeadTrace runtime summary";
    statusBar.show();
    return;
  }

  const uptime = formatDuration(state.maxUptimeSeconds);
  const hasFailures = state.failures.length > 0;
  const prefix = state.hasCommitMismatch || hasFailures ? "$(warning)" : "$(pulse)";

  if (state.reachableNodes === 0) {
    statusBar.text = `$(warning) DeadTrace: 0/${state.totalNodes} nodes reachable`;
  } else if (workflow === "on-demand-files") {
    statusBar.text = `${prefix} DeadTrace: Merged ${state.reachableNodes} reports • ${state.totalUnusedFunctions} unused fns`;
  } else if (state.hasCommitMismatch) {
    statusBar.text = `$(warning) DeadTrace: ${state.reachableNodes}/${state.totalNodes} nodes (Commit Mismatch)`;
  } else {
    statusBar.text = `${prefix} DeadTrace: ${state.reachableNodes}/${state.totalNodes} nodes • ${state.totalUnusedFunctions} unused fns • ${uptime}`;
  }

  statusBar.tooltip = [
    `Reachable nodes: ${state.reachableNodes}/${state.totalNodes}`,
    `Unused functions: ${state.totalUnusedFunctions}`,
    `Unobserved lines: ${state.totalUnusedLines}`,
    `Window: ${state.windowStart ?? "n/a"} → ${state.windowEnd ?? "n/a"}`,
    state.localGitSha ? `Local SHA: ${state.localGitSha.slice(0, 7)}` : "Local SHA: unknown",
    state.remoteGitShas.length > 0
      ? `Prod SHA(s): ${state.remoteGitShas.map((s) => s.slice(0, 7)).join(", ")}`
      : "Prod SHA: unknown",
  ].join("\n");
  statusBar.show();
}

function maybeWarnCommitMismatch(state: MergedReportState): void {
  if (!state.hasCommitMismatch || state.reachableNodes === 0) {
    return;
  }
  const key = `${state.localGitSha ?? ""}::${state.remoteGitShas.join(",")}`;
  if (key === lastWarnedMismatchKey) {
    return;
  }
  lastWarnedMismatchKey = key;

  const localShort = state.localGitSha?.slice(0, 7) ?? "unknown";
  const prodShort = state.remoteGitShas.map((s) => s.slice(0, 7)).join(", ") || "unknown";
  const msg = state.hasMixedFleetCommits
    ? `DeadTrace: Fleet nodes are running mixed commits (${prodShort}; local ${localShort}). Line numbers may be shifted.`
    : `DeadTrace: Local commit (${localShort}) does not match production (${prodShort}). Line numbers may be shifted.`;
  void vscode.window.showWarningMessage(msg);
}

async function persistMergedSnapshot(
  workspaceRoot: string | undefined,
  state: MergedReportState
): Promise<void> {
  if (!workspaceRoot || state.reachableNodes === 0) {
    return;
  }
  const outDir = path.join(workspaceRoot, ".deadtrace");
  const outFile = path.join(outDir, "merged_report.json");
  const payload = {
    schema_version: 1,
    merged_at: new Date().toISOString(),
    reachable_nodes: state.reachableNodes,
    total_nodes: state.totalNodes,
    window_start: state.windowStart,
    window_end: state.windowEnd,
    local_git_sha: state.localGitSha,
    remote_git_shas: state.remoteGitShas,
    unused_functions: Array.from(state.unusedByFile.values()).flat(),
    unused_lines: Array.from(state.unusedLinesByFile.values()).flat(),
  };
  await fs.mkdir(outDir, { recursive: true });
  await fs.writeFile(outFile, JSON.stringify(payload, null, 2) + "\n", "utf-8");
}

export function activate(context: vscode.ExtensionContext): void {
  const codeLensProvider = new DeadTraceCodeLensProvider();
  const decorator = new DeadTraceDecorator();
  const statusBar = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  statusBar.command = "deadtrace.showSummary";

  context.subscriptions.push(
    vscode.languages.registerCodeLensProvider({ language: "python" }, codeLensProvider),
    decorator,
    statusBar
  );

  const applyState = (state: MergedReportState | null) => {
    currentState = state;
    const cfg = getConfig();
    codeLensProvider.updateState(state);
    decorator.applyToAllVisibleEditors(state, cfg.showInlineHints);
    updateStatusBar(statusBar, state, cfg.workflow);
    if (state) {
      maybeWarnCommitMismatch(state);
    }
  };

  const refreshFlaskNodes = async (interactive = false) => {
    const cfg = getConfig();
    if (cfg.flaskEndpoints.length === 0) {
      if (interactive) {
        void vscode.window.showInformationMessage(
          "DeadTrace: Configure 'deadtrace.flaskEndpoints' in settings to poll Flask/FastAPI nodes."
        );
      }
      return;
    }

    const workspaceRoot = getWorkspaceRoot();
    const [batch, localSha] = await Promise.all([
      fetchFlaskEndpoints(cfg.flaskEndpoints, cfg.authToken),
      resolveLocalGitSha(workspaceRoot),
    ]);

    const merged = mergeReports(
      batch.reports,
      cfg.flaskEndpoints.length,
      batch.failures,
      localSha,
      cfg.remoteRoot
    );
    applyState(merged);

    if (interactive && batch.failures.length > 0) {
      void vscode.window.showWarningMessage(
        `DeadTrace: ${batch.failures.length} endpoint(s) unreachable (${merged.reachableNodes}/${merged.totalNodes} reachable).`
      );
    }
  };

  const fetchAndMergeReports = async () => {
    const cfg = getConfig();
    const workspaceRoot = getWorkspaceRoot();
    let sources = cfg.reportSources;

    if (sources.length === 0) {
      const picked = await vscode.window.showOpenDialog({
        canSelectMany: true,
        filters: { "DeadTrace JSON": ["json"] },
        openLabel: "Merge DeadTrace Reports",
      });
      if (!picked || picked.length === 0) {
        return;
      }
      sources = picked.map((u) => u.fsPath);
    }

    if (!workspaceRoot) {
      void vscode.window.showWarningMessage("DeadTrace: Open a workspace folder to map report paths.");
      return;
    }

    const [batch, localSha] = await Promise.all([
      fetchReportSources(sources, workspaceRoot, cfg.authToken),
      resolveLocalGitSha(workspaceRoot),
    ]);

    const merged = mergeReports(
      batch.reports,
      sources.length,
      batch.failures,
      localSha,
      cfg.remoteRoot
    );
    applyState(merged);
    await persistMergedSnapshot(workspaceRoot, merged);

    void vscode.window.showInformationMessage(
      `DeadTrace: Merged ${merged.reachableNodes}/${merged.totalNodes} reports (${merged.totalUnusedFunctions} unused functions, ${merged.totalUnusedLines} unobserved lines).`
    );
  };

  const restartPolling = () => {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = undefined;
    }
    const cfg = getConfig();
    if (cfg.workflow === "flask-multi-ip" && cfg.flaskEndpoints.length > 0) {
      void refreshFlaskNodes(false);
      pollTimer = setInterval(() => {
        void refreshFlaskNodes(false);
      }, cfg.refreshIntervalSeconds * 1000);
    }
  };

  context.subscriptions.push(
    vscode.commands.registerCommand("deadtrace.refreshFlaskNodes", () =>
      refreshFlaskNodes(true)
    ),
    vscode.commands.registerCommand("deadtrace.fetchAndMergeReports", fetchAndMergeReports),
    vscode.commands.registerCommand("deadtrace.clearDecorations", () => {
      lastWarnedMismatchKey = "";
      applyState(null);
    }),
    vscode.commands.registerCommand("deadtrace.showSummary", async () => {
      if (!currentState) {
        void vscode.window.showInformationMessage("DeadTrace: No active report loaded.");
        return;
      }

      interface DeadTracePickItem extends vscode.QuickPickItem {
        filePath?: string;
        line?: number;
      }

      const items: DeadTracePickItem[] = [];

      if (currentState.unusedByFile.size > 0) {
        items.push({ label: "Unused Functions", kind: vscode.QuickPickItemKind.Separator });
        for (const [file, funcs] of currentState.unusedByFile.entries()) {
          for (const fn of funcs) {
            items.push({
              label: `$(eye-closed) ${fn.function}`,
              description: `${file}:${fn.start_line}-${fn.end_line}`,
              detail: `0/${fn.totalReachableNodes} nodes observed`,
              filePath: file,
              line: fn.start_line,
            });
          }
        }
      }

      if (currentState.unusedLinesByFile.size > 0) {
        items.push({ label: "Unobserved Lines (Partially Used Functions)", kind: vscode.QuickPickItemKind.Separator });
        for (const [file, lineEntries] of currentState.unusedLinesByFile.entries()) {
          const byFunc = new Map<string, number[]>();
          for (const entry of lineEntries) {
            const list = byFunc.get(entry.function) ?? [];
            list.push(entry.line);
            byFunc.set(entry.function, list);
          }
          for (const [fnName, fnLines] of byFunc.entries()) {
            const sorted = [...fnLines].sort((a, b) => a - b);
            items.push({
              label: `$(circle-slash) ${fnName}`,
              description: `${file} • lines ${sorted.join(", ")}`,
              detail: `${sorted.length} unobserved line(s) in ${currentState.reachableNodes}/${currentState.totalNodes} node(s)`,
              filePath: file,
              line: sorted[0],
            });
          }
        }
      }

      if (items.length === 0) {
        void vscode.window.showInformationMessage(
          `DeadTrace: ${currentState.reachableNodes}/${currentState.totalNodes} nodes reachable — 0 unused functions and 0 unobserved lines.`
        );
        return;
      }

      const picked = await vscode.window.showQuickPick(items, {
        title: `DeadTrace (${currentState.reachableNodes}/${currentState.totalNodes} nodes • ${currentState.totalUnusedFunctions} unused fns • ${currentState.totalUnusedLines} unobserved lines)`,
        placeHolder: "Select a function or line to jump to it in the editor",
        matchOnDescription: true,
        matchOnDetail: true,
      });

      if (!picked?.filePath) {
        return;
      }

      const workspaceRoot = getWorkspaceRoot();
      let targetUri: vscode.Uri | undefined;
      if (workspaceRoot) {
        const directPath = path.join(workspaceRoot, picked.filePath);
        try {
          await fs.access(directPath);
          targetUri = vscode.Uri.file(directPath);
        } catch {
          const matches = await vscode.workspace.findFiles(
            `**/${picked.filePath}`,
            "**/{.venv,venv,node_modules,.git}/**",
            2
          );
          if (matches.length === 1) {
            targetUri = matches[0];
          } else if (matches.length > 1) {
            const active = vscode.window.activeTextEditor?.document.uri.fsPath;
            targetUri =
              matches.find((m) => active && path.dirname(m.fsPath) === path.dirname(active)) ??
              matches[0];
          }
        }
      }

      if (!targetUri) {
        void vscode.window.showWarningMessage(
          `DeadTrace: Could not locate '${picked.filePath}' in the workspace.`
        );
        return;
      }

      const doc = await vscode.workspace.openTextDocument(targetUri);
      const editor = await vscode.window.showTextDocument(doc);
      const targetLine = Math.max(0, (picked.line ?? 1) - 1);
      const pos = new vscode.Position(targetLine, 0);
      editor.selection = new vscode.Selection(pos, pos);
      editor.revealRange(new vscode.Range(pos, pos), vscode.TextEditorRevealType.InCenter);
    }),
    vscode.window.onDidChangeVisibleTextEditors(() => {
      const cfg = getConfig();
      decorator.applyToAllVisibleEditors(currentState, cfg.showInlineHints);
    }),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("deadtrace")) {
        restartPolling();
      }
    }),
    {
      dispose: () => {
        if (pollTimer) {
          clearInterval(pollTimer);
        }
      },
    }
  );

  updateStatusBar(statusBar, null, getConfig().workflow);
  restartPolling();
}

export function deactivate(): void {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = undefined;
  }
}
