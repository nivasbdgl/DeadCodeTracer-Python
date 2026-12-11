import * as path from "node:path";
import * as vscode from "vscode";
import { formatDuration } from "./merger";
import { MergedReportState } from "./types";

export class DeadTraceCodeLensProvider implements vscode.CodeLensProvider {
  private readonly _onDidChangeCodeLenses = new vscode.EventEmitter<void>();
  public readonly onDidChangeCodeLenses = this._onDidChangeCodeLenses.event;

  private state: MergedReportState | null = null;

  public updateState(state: MergedReportState | null): void {
    this.state = state;
    this._onDidChangeCodeLenses.fire();
  }

  public provideCodeLenses(document: vscode.TextDocument): vscode.CodeLens[] {
    if (!this.state || this.state.reachableNodes === 0) {
      return [];
    }

    const folder = vscode.workspace.getWorkspaceFolder(document.uri);
    if (!folder) {
      return [];
    }

    const relPath = path
      .relative(folder.uri.fsPath, document.uri.fsPath)
      .replace(/\\/g, "/");
    const unusedFuncs = this.state.unusedByFile.get(relPath);
    if (!unusedFuncs || unusedFuncs.length === 0) {
      return [];
    }

    const uptimeLabel = formatDuration(this.state.maxUptimeSeconds);
    const mismatchSuffix = this.state.hasCommitMismatch ? " • SHA mismatch" : "";
    const icon = this.state.hasCommitMismatch ? "$(warning)" : "$(eye-closed)";

    return unusedFuncs
      .filter((fn) => fn.start_line >= 1 && fn.start_line <= document.lineCount)
      .map((fn) => {
        const lineIdx = fn.start_line - 1;
        const range = new vscode.Range(lineIdx, 0, lineIdx, 0);
        const title = `${icon} DeadTrace: Unobserved in runtime (0/${fn.totalReachableNodes} nodes • uptime ${uptimeLabel}${mismatchSuffix})`;
        return new vscode.CodeLens(range, {
          title,
          command: "deadtrace.showSummary",
          tooltip: `Function '${fn.function}' had no observed execution between ${this.state?.windowStart ?? "start"} and ${this.state?.windowEnd ?? "now"}.`,
        });
      });
  }
}
