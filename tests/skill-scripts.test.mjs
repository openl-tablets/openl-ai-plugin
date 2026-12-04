import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readdir } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

// Skills that bundle a Python script (change-log-and-reapply, feedback) keep its
// unit tests in tests/skill-scripts/<skill>/. They need python3 and check POSIX
// file modes, so they run on macOS and Linux and are skipped elsewhere.
const repositoryRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const suitesRoot = join(repositoryRoot, "tests", "skill-scripts");

function findPython() {
  if (process.platform === "win32") {
    return null;
  }
  const probe = spawnSync("python3", ["--version"], { encoding: "utf8" });
  return probe.status === 0 ? "python3" : null;
}

const python = findPython();
const suites = (await readdir(suitesRoot, { withFileTypes: true }))
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)
  .sort();

for (const suite of suites) {
  test(`skill script unit tests: ${suite}`, { skip: python ? false : "python3 is not available on this platform" }, () => {
    const run = spawnSync(python, ["-B", "-m", "unittest", "discover", "-s", join(suitesRoot, suite)], {
      cwd: repositoryRoot,
      encoding: "utf8",
    });
    assert.equal(run.status, 0, `${suite} unit tests failed:\n${run.stdout}\n${run.stderr}`);
  });
}
