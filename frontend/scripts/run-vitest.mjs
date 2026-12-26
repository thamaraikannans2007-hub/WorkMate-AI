// Vitest launcher that normalises Windows drive-letter casing before starting
// Vitest.
//
// On Windows, cmd.exe can report the working directory with a lowercase drive
// letter (c:\Users\...) while Vite normalises the same path to uppercase
// (C:\Users\...). Vitest keys its runner modules by absolute path, so the test
// file imports a second copy of the runner and every suite fails to collect
// with "Cannot read properties of undefined (reading 'config')" or "Vitest
// failed to find the current suite". Starting Vitest with a normalised working
// directory *and* a normalised CLI path keeps a single module instance. On
// POSIX paths the replacement is a no-op.
import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import process from "node:process";

function normalizeDrive(filePath) {
  return filePath.replace(/^([a-z]):/, (_, drive) => `${drive.toUpperCase()}:`);
}

const require = createRequire(import.meta.url);
const vitestCli = normalizeDrive(
  join(dirname(require.resolve("vitest/package.json")), "vitest.mjs"),
);

const child = spawn(process.execPath, [vitestCli, ...process.argv.slice(2)], {
  cwd: normalizeDrive(process.cwd()),
  stdio: "inherit",
});

child.on("exit", (code, signal) => {
  if (signal) {
    process.kill(process.pid, signal);
    return;
  }
  process.exit(code ?? 1);
});
