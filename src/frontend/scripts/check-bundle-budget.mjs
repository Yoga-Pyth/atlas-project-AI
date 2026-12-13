import { readdir, readFile } from "node:fs/promises";
import { gzipSync } from "node:zlib";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const assetsDirectory = fileURLToPath(new URL("../dist/assets/", import.meta.url));
const totalGzipBudget = 150 * 1024;
const chunkGzipBudget = 100 * 1024;
const files = await readdir(assetsDirectory);
const javascriptFiles = files.filter((file) => file.endsWith(".js"));

if (javascriptFiles.length === 0) {
  throw new Error("No JavaScript assets were produced by the frontend build.");
}

const assets = await Promise.all(
  javascriptFiles.map(async (file) => {
    const contents = await readFile(join(assetsDirectory, file));
    return { file, gzipBytes: gzipSync(contents).byteLength };
  }),
);
const totalGzipBytes = assets.reduce((total, asset) => total + asset.gzipBytes, 0);

for (const asset of assets) {
  console.log(`${asset.file}: ${(asset.gzipBytes / 1024).toFixed(1)} KiB gzip`);
}
console.log(`Total JavaScript: ${(totalGzipBytes / 1024).toFixed(1)} KiB gzip`);

const oversizedAssets = assets.filter(
  (asset) => asset.gzipBytes > chunkGzipBudget,
);
if (oversizedAssets.length > 0 || totalGzipBytes > totalGzipBudget) {
  throw new Error(
    `JavaScript bundle budget exceeded (maximum chunk 100 KiB gzip; ` +
      `total 150 KiB gzip).`,
  );
}
