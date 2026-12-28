import { readFileSync, writeFileSync } from "node:fs";
import { replayReview } from "./review.ts";

try {
  if (process.argv.length !== 3)
    throw new Error("Usage: node replay.ts <snapshot.json>");
  const input = new TextDecoder("utf-8", { fatal: true }).decode(
    readFileSync(process.argv[2]),
  );
  const result = replayReview(JSON.parse(input));
  writeFileSync(1, JSON.stringify(result, null, 2) + "\n");
} catch (error) {
  console.error(
    "Cannot replay snapshot:",
    error instanceof SyntaxError ? "invalid JSON" : String(error),
  );
  process.exitCode = 1;
}
