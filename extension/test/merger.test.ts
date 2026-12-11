import assert from "node:assert/strict";
import test from "node:test";
import { commitsMatch, mergeReports, normalizeReportPath } from "../src/merger";
import { DeadTraceReport } from "../src/types";

function makeReport(
  host: string,
  unused: DeadTraceReport["unused_functions"],
  partial: DeadTraceReport["partially_used_functions"],
  gitSha: string | null = "abc1234"
): DeadTraceReport {
  return {
    schema_version: 1,
    started_at: "2026-11-27T10:00:00Z",
    generated_at: "2026-11-27T12:00:00Z",
    uptime_seconds: 7200,
    source: {
      mode: "http",
      host,
      pid: 100,
      git_sha: gitSha,
    },
    unused_functions: unused,
    partially_used_functions: partial,
  };
}

test("union merge marks function dead only when unused on all nodes", () => {
  const nodeA = makeReport(
    "node-a",
    [
      { file: "billing/legacy.py", function: "old_rule", start_line: 10, end_line: 20 },
      { file: "billing/vip.py", function: "vip_only", start_line: 1, end_line: 5 },
    ],
    []
  );
  const nodeB = makeReport(
    "node-b",
    [{ file: "billing/legacy.py", function: "old_rule", start_line: 10, end_line: 20 }],
    []
  );

  const merged = mergeReports([nodeA, nodeB], 2, [], "abc1234");
  assert.equal(merged.totalUnusedFunctions, 1);
  assert.equal(merged.unusedByFile.get("billing/legacy.py")?.[0].function, "old_rule");
  assert.equal(merged.unusedByFile.has("billing/vip.py"), false);
});

test("union merge marks line dead only when unobserved on all nodes", () => {
  const nodeA = makeReport(
    "node-a",
    [],
    [
      {
        file: "billing/discounts.py",
        function: "calc",
        start_line: 1,
        end_line: 10,
        unused_lines: [4, 5],
      },
    ]
  );
  const nodeB = makeReport(
    "node-b",
    [],
    [
      {
        file: "billing/discounts.py",
        function: "calc",
        start_line: 1,
        end_line: 10,
        unused_lines: [5, 8],
      },
    ]
  );

  const merged = mergeReports([nodeA, nodeB], 2, [], "abc1234");
  const lines = merged.unusedLinesByFile.get("billing/discounts.py") ?? [];
  assert.deepEqual(
    lines.map((l) => l.line),
    [5]
  );
});

test("detects local vs production commit mismatch and normalizes remote paths", () => {
  const nodeA = makeReport(
    "node-a",
    [{ file: "/app\\billing\\legacy.py", function: "old_rule", start_line: 10, end_line: 20 }],
    [],
    "deadbeef"
  );
  const merged = mergeReports([nodeA], 1, [], "1234567", "/app");
  assert.equal(merged.hasCommitMismatch, true);
  assert.equal(merged.unusedByFile.has("billing/legacy.py"), true);
  assert.equal(commitsMatch("abc1234567", "abc1234"), true);
  assert.equal(normalizeReportPath("\\app\\x.py", "/app"), "x.py");
});
