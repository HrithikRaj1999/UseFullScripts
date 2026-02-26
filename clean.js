#!/usr/bin/env node
"use strict";

const fs = require("fs/promises");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const DEFAULT_TARGET_DIRS = [
  "node_modules",
  "dist",
  "build",
  "out",
  "coverage",
  ".next",
  ".nuxt",
  ".svelte-kit",
  ".angular",
  ".cache",
  ".turbo",
  ".parcel-cache",
  ".vite",
  "tmp",
  "temp",
  "venv",
  ".venv",
  "env",
  "__pycache__",
  ".pytest_cache",
  ".mypy_cache",
  ".ruff_cache",
  ".tox",
  "pip-wheel-metadata",
];

const SKIP_TRAVERSAL_DIRS = new Set([".git", ".hg", ".svn"]);
const cpuCount = Math.max(
  1,
  os.availableParallelism ? os.availableParallelism() : os.cpus().length,
);
const desiredPoolSize = Math.min(128, Math.max(32, cpuCount * 4));
const scanWorkers = Math.min(256, Math.max(64, cpuCount * 8));
const deleteWorkers = Math.min(128, Math.max(32, cpuCount * 4));

function isProtectedName(name) {
  const lower = name.toLowerCase();
  return lower === ".env" || lower.startsWith(".env.");
}

async function runWithConcurrency(items, workerLimit, workerFn) {
  if (items.length === 0) {
    return [];
  }

  const results = new Array(items.length);
  let cursor = 0;

  const workers = Array.from(
    { length: Math.min(workerLimit, items.length) },
    async () => {
      while (true) {
        const index = cursor;
        cursor += 1;
        if (index >= items.length) {
          return;
        }
        results[index] = await workerFn(items[index], index);
      }
    },
  );

  await Promise.all(workers);
  return results;
}

function rel(rootPath, fullPath) {
  const value = path.relative(rootPath, fullPath);
  return value || ".";
}

async function findTargets(rootPath, targetNames) {
  const targets = [];
  const errors = [];
  let scannedDirectories = 0;
  let frontier = [rootPath];

  while (frontier.length > 0) {
    scannedDirectories += frontier.length;

    const batch = await runWithConcurrency(
      frontier,
      scanWorkers,
      async (folder) => {
        try {
          const entries = await fs.readdir(folder, { withFileTypes: true });
          return { folder, entries, error: null };
        } catch (err) {
          return {
            folder,
            entries: null,
            error: `Cannot read ${folder}: ${err.message}`,
          };
        }
      },
    );

    const nextFrontier = [];
    for (const result of batch) {
      if (result.error) {
        errors.push(result.error);
        continue;
      }

      for (const entry of result.entries) {
        if (!entry.isDirectory()) {
          continue;
        }

        const lowerName = entry.name.toLowerCase();
        const fullPath = path.join(result.folder, entry.name);

        if (isProtectedName(lowerName)) {
          continue;
        }

        if (targetNames.has(lowerName)) {
          targets.push(fullPath);
          continue;
        }

        if (SKIP_TRAVERSAL_DIRS.has(lowerName)) {
          continue;
        }

        nextFrontier.push(fullPath);
      }
    }

    frontier = nextFrontier;
  }

  return { targets, scannedDirectories, errors };
}

async function removeTargets(targets) {
  const total = targets.length;
  if (total === 0) {
    return { removed: 0, errors: [] };
  }

  let removed = 0;
  let failed = 0;
  let completed = 0;
  let cursor = 0;
  const errors = [];
  const deleteStart = Date.now();
  const printProgress = () => {
    const seconds = ((Date.now() - deleteStart) / 1000).toFixed(1);
    console.log(
      `[delete] ${completed}/${total} completed | removed=${removed} failed=${failed} | ${seconds}s`,
    );
  };

  const timer = setInterval(printProgress, 1000);
  if (typeof timer.unref === "function") {
    timer.unref();
  }

  const workers = Array.from(
    { length: Math.min(deleteWorkers, total) },
    async () => {
      while (true) {
        const index = cursor;
        cursor += 1;
        if (index >= total) {
          return;
        }

        const target = targets[index];
        try {
          await fs.rm(target, {
            recursive: true,
            force: true,
            maxRetries: 3,
            retryDelay: 50,
          });
          removed += 1;
        } catch (err) {
          failed += 1;
          errors.push(`Failed to remove ${target}: ${err.message}`);
        } finally {
          completed += 1;
        }
      }
    },
  );

  await Promise.all(workers);
  clearInterval(timer);
  printProgress();

  return { removed, errors };
}

function ensureThreadPoolAndRerunIfNeeded(scriptArgs) {
  const current = Number(process.env.UV_THREADPOOL_SIZE || 0);
  if (
    current >= desiredPoolSize ||
    process.env.CLEAN_ALREADY_RESTARTED === "1"
  ) {
    return false;
  }

  const child = spawn(process.execPath, [__filename, ...scriptArgs], {
    stdio: "inherit",
    env: {
      ...process.env,
      UV_THREADPOOL_SIZE: String(desiredPoolSize),
      CLEAN_ALREADY_RESTARTED: "1",
    },
  });

  child.on("exit", (code) => process.exit(code ?? 0));
  child.on("error", () => process.exit(1));
  return true;
}

async function main() {
  const scriptArgs = process.argv.slice(2);
  if (ensureThreadPoolAndRerunIfNeeded(scriptArgs)) {
    return;
  }

  const inputPath = scriptArgs[0];
  const rootPath = inputPath ? path.resolve(inputPath) : process.cwd();
  if (inputPath && !path.isAbsolute(inputPath)) {
    throw new Error("When passing a path, provide an absolute path.");
  }

  const rootStat = await fs.stat(rootPath).catch(() => null);
  if (!rootStat || !rootStat.isDirectory()) {
    throw new Error(`Path does not exist or is not a directory: ${rootPath}`);
  }

  const targetNames = new Set(
    DEFAULT_TARGET_DIRS.map((name) => name.toLowerCase()),
  );

  console.log(`Root: ${rootPath}`);
  console.log(`CPU cores: ${cpuCount}`);
  console.log(`UV threadpool: ${process.env.UV_THREADPOOL_SIZE || "default"}`);
  console.log(`Scan workers: ${scanWorkers}`);
  console.log(`Delete workers: ${deleteWorkers}`);
  console.log("Running cleanup...");

  const start = Date.now();
  const {
    targets,
    scannedDirectories,
    errors: scanErrors,
  } = await findTargets(rootPath, targetNames);

  console.log(`Found ${targets.length} folders to delete.`);
  if (targets.length > 0) {
    const previewLimit = 10;
    for (const target of targets.slice(0, previewLimit)) {
      console.log(`- ${rel(rootPath, target)}`);
    }
    if (targets.length > previewLimit) {
      console.log(`- ... +${targets.length - previewLimit} more`);
    }
  }

  const { removed, errors: deleteErrors } = await removeTargets(targets);
  const totalErrors = [...scanErrors, ...deleteErrors];
  const durationMs = Date.now() - start;

  console.log("");
  console.log(`Scanned directories: ${scannedDirectories}`);
  console.log(`Matched targets: ${targets.length}`);
  console.log(`Removed targets: ${removed}`);
  console.log(`Duration: ${(durationMs / 1000).toFixed(2)}s`);

  if (totalErrors.length > 0) {
    console.log("");
    console.log("Warnings:");
    for (const err of totalErrors) {
      console.log(`- ${err}`);
    }
    process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error(`Error: ${err.message}`);
  process.exit(1);
});
