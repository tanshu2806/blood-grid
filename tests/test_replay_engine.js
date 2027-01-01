"use strict";

const assert = require("assert");
const fs = require("fs");
const path = require("path");
const replay = require("../frontend/replay_engine.js");

let passed = 0;
function test(name, fn) {
  fn();
  passed++;
  console.log(`PASS: ${name}`);
}

test("1. finds valid shortest path on simple reachable grid", () => {
  const maze = { width: 3, height: 2, grid: ["...", "#.."], start: [0, 0], goal: [2, 1] };
  const r = replay.runBfsReplay(maze);
  assert.strictEqual(r.found, true);
  assert.strictEqual(r.pathLength, 3);
  assert.deepStrictEqual(r.path[0], [0, 0]);
  assert.deepStrictEqual(r.path[r.path.length - 1], [2, 1]);
  for (let i = 1; i < r.path.length; i++) {
    const man = Math.abs(r.path[i][0] - r.path[i - 1][0]) + Math.abs(r.path[i][1] - r.path[i - 1][1]);
    assert.strictEqual(man, 1, "steps must be 4-adjacent");
  }
});

test("2. handles unreachable maze cleanly", () => {
  const maze = { width: 3, height: 3, grid: [".#.", "###", ".#."], start: [0, 0], goal: [2, 2] };
  const r = replay.runBfsReplay(maze);
  assert.strictEqual(r.found, false);
  assert.strictEqual(r.pathLength, 0);
  assert.deepStrictEqual(r.path, []);
  const last = r.events[r.events.length - 1];
  assert.strictEqual(last.type, "complete");
  assert.strictEqual(last.found, false);
});

test("3. handles start equal to goal", () => {
  const maze = { width: 2, height: 2, grid: ["..", ".."], start: [1, 1], goal: [1, 1] };
  const r = replay.runBfsReplay(maze);
  assert.strictEqual(r.found, true);
  assert.strictEqual(r.pathLength, 0);
  assert.deepStrictEqual(r.path, [[1, 1]]);
  assert.strictEqual(r.visitedOrder.length, 1);
});

test("4. handles invalid inputs loudly", () => {
  assert.throws(() => replay.runBfsReplay({ width: 0, height: 1, grid: [""], start: [0, 0], goal: [0, 0] }));
  assert.throws(() => replay.runBfsReplay({ width: 2, height: 1, grid: [".X"], start: [0, 0], goal: [1, 0] }));
  assert.throws(() => replay.runBfsReplay({ width: 2, height: 1, grid: [".."], start: [5, 0], goal: [1, 0] }));
  assert.throws(() => replay.runBfsReplay({ width: 3, height: 1, grid: [".."], start: [0, 0], goal: [1, 0] }));
});

test("5. handles blocked start/goal endpoints", () => {
  const r = replay.runBfsReplay({ width: 2, height: 2, grid: ["#.", ".."], start: [0, 0], goal: [1, 1] });
  assert.strictEqual(r.found, false);
  assert.strictEqual(r.events[0].type, "fail");
});

test("6. deterministic across repeated runs on seed 42", () => {
  const seed42 = JSON.parse(fs.readFileSync(path.join(__dirname, "../benchmarks/workloads/maze_50_seed42.json"), "utf8").replace(/^\uFEFF/, ""));
  const a = replay.runBfsReplay(seed42);
  const b = replay.runBfsReplay(seed42);
  assert.strictEqual(a.found, true);
  assert.strictEqual(a.pathLength, 98);
  assert.deepStrictEqual(a.path, b.path);
  assert.deepStrictEqual(a.visitedOrder, b.visitedOrder);
  assert.strictEqual(a.events.length, b.events.length);
});

test("7. event ordering invariants (discover before visit, goal before path, complete last)", () => {
  const maze = { width: 4, height: 4, grid: ["....", ".##.", "....", "...."], start: [0, 0], goal: [3, 3] };
  const r = replay.runBfsReplay(maze);
  const discovered = new Set();
  let sawGoal = false;
  let sawPath = false;
  for (const ev of r.events) {
    if (ev.type === "discover") discovered.add(ev.idx);
    if (ev.type === "visit") assert.ok(discovered.has(ev.idx), "cell must be discovered before visited");
    if (ev.type === "goal") sawGoal = true;
    if (ev.type === "path") {
      assert.ok(sawGoal, "goal must precede path");
      sawPath = true;
    }
  }
  assert.ok(sawPath);
  assert.strictEqual(r.events[r.events.length - 1].type, "complete");
});

test("8. alternate neighbor order yields equal shortest length with different exploration/path", () => {
  const maze = { width: 4, height: 4, grid: ["....", "....", "....", "...."], start: [0, 0], goal: [3, 3] };
  const c = replay.runBfsReplay(maze, { order: "canonical" });
  const a = replay.runBfsReplay(maze, { order: "alt" });
  assert.strictEqual(c.pathLength, 6);
  assert.strictEqual(a.pathLength, 6);
  assert.notDeepStrictEqual(c.path, a.path);
  const p = replay.checkParity(c, { found: true, path_length: 6, path: a.path });
  assert.strictEqual(p.status, "optimal_alt");
});

test("9. overlay overlap calculation is accurate", () => {
  const vA = [[0, 0], [1, 0], [2, 0]];
  const vB = [[0, 0], [0, 1], [1, 0]];
  const ov = replay.computeOverlap(vA, 3, vB, 3);
  assert.deepStrictEqual(ov, { onlyA: 1, onlyB: 1, overlap: 2 });
});

test("10. parity checker detects exact match, mismatch, and engine errors", () => {
  const rep = { found: true, pathLength: 2, path: [[0, 0], [1, 0], [1, 1]] };
  assert.strictEqual(replay.checkParity(rep, { found: true, path_length: 2, path: [[0, 0], [1, 0], [1, 1]] }).status, "exact");
  assert.strictEqual(replay.checkParity(rep, { found: false, path_length: 0, path: [] }).status, "mismatch");
  assert.strictEqual(replay.checkParity(rep, { found: true, path_length: 4, path: [] }).status, "mismatch");
  assert.strictEqual(replay.checkParity(rep, { error: "timeout" }).status, "error");
});

console.log(`\nAll ${passed} replay engine tests passed.`);
