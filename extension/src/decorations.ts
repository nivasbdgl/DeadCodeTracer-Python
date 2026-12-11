import * as path from "node:path";
import * as vscode from "vscode";
import { formatDuration } from "./merger";
import { MergedReportState } from "./types";

export class DeadTraceDecorator implements vscode.Disposable {
  private readonly lineDecorationType: vscode.TextEditorDecorationType;

  constructor() {
    this.lineDecorationType = vscode.window.createTextEditorDecorationType({
      isWholeLine: true,
      backgroundColor: "rgba(234, 179, 8, 0.10)",
      borderWidth: "0 0 0 2px",
      borderStyle: "solid",
      borderColor: "rgba(234, 179, 8, 0.55)",
      overviewRulerColor: "rgba(234, 179, 8, 0.65)",
      overviewRulerLane: vscode.OverviewRulerLane.Right,
    });
  }

  public applyToAllVisibleEditors(
    state: MergedReportState | null,
    showInlineHints: boolean
  ): void {
    for (const editor of vscode.window.visibleTextEditors) {
      this.applyToEditor(editor, state, showInlineHints);
    }
  }

  public applyToEditor(
    editor: vscode.TextEditor,
    state: MergedReportState | null,
    showInlineHints: boolean
  ): void {
    if (!state || state.reachableNodes === 0 || editor.document.languageId !== "python") {
      editor.setDecorations(this.lineDecorationType, []);
      return;
    }

    const folder = vscode.workspace.getWorkspaceFolder(editor.document.uri);
    if (!folder) {
      editor.setDecorations(this.lineDecorationType, []);
      return;
    }

    const relPath = path
      .relative(folder.uri.fsPath, editor.document.uri.fsPath)
      .replace(/\\/g, "/");
    const unusedLines = state.unusedLinesByFile.get(relPath);
    if (!unusedLines || unusedLines.length === 0) {
      editor.setDecorations(this.lineDecorationType, []);
      return;
    }

    const uptimeLabel = formatDuration(state.maxUptimeSeconds);
    const decorations: vscode.DecorationOptions[] = [];

    for (const entry of unusedLines) {
      if (entry.line < 1 || entry.line > editor.document.lineCount) {
        continue;
      }
      const lineIdx = entry.line - 1;
      const lineObj = editor.document.lineAt(lineIdx);
      const hover = new vscode.MarkdownString();
      hover.appendMarkdown(`**DeadTrace — Unobserved Line**\n\n`);
      hover.appendMarkdown(`- **Function**: \`${entry.function}\` (line ${entry.line})\n`);
      hover.appendMarkdown(
        `- **Fleet Coverage**: ${entry.observedNodes} / ${entry.totalReachableNodes} reachable nodes executed this line\n`
      );
      hover.appendMarkdown(
        `- **Observation Window**: \`${state.windowStart ?? "unknown"}\` → \`${state.windowEnd ?? "unknown"}\` (${uptimeLabel})\n`
      );
      if (state.hasCommitMismatch) {
        const localShort = state.localGitSha?.slice(0, 7) ?? "unknown";
        const remoteShort = state.remoteGitShas.map((s) => s.slice(0, 7)).join(", ") || "unknown";
        hover.appendMarkdown(
          `- ⚠ **Commit Mismatch**: Local \`${localShort}\` vs Prod \`${remoteShort}\` (line numbers may differ)\n`
        );
      }

      const opt: vscode.DecorationOptions = {
        range: lineObj.range,
        hoverMessage: hover,
      };

      if (showInlineHints) {
        opt.renderOptions = {
          after: {
            contentText: `  deadtrace: unobserved in runtime (${entry.observedNodes}/${entry.totalReachableNodes} nodes)`,
            color: new vscode.ThemeColor("editorCodeLens.foreground"),
            fontStyle: "italic",
          },
        };
      }

      decorations.push(opt);
    }

    editor.setDecorations(this.lineDecorationType, decorations);
  }

  public dispose(): void {
    this.lineDecorationType.dispose();
  }
}
