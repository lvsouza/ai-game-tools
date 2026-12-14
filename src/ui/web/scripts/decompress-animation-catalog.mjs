#!/usr/bin/env node
import { mkdir, readFile, writeFile, copyFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

class NodeFileReader {
  result = null;
  onloadend = null;
  onerror = null;

  readAsArrayBuffer(blob) {
    blob
      .arrayBuffer()
      .then((buffer) => {
        this.result = buffer;
        if (this.onloadend) this.onloadend();
      })
      .catch((error) => {
        if (this.onerror) this.onerror(error);
      });
  }

  readAsDataURL(blob) {
    blob
      .arrayBuffer()
      .then((buffer) => {
        const type = blob.type || "application/octet-stream";
        this.result = `data:${type};base64,${Buffer.from(buffer).toString("base64")}`;
        if (this.onloadend) this.onloadend();
      })
      .catch((error) => {
        if (this.onerror) this.onerror(error);
      });
  }
}

globalThis.FileReader = globalThis.FileReader || NodeFileReader;

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, "..");
const sourceDir = path.resolve(
  process.argv[2] || path.join(webDir, "public", "animation-catalog")
);
const targetDir = path.resolve(
  process.argv[3] || path.join(webDir, "..", "dist", "animation-catalog-cli")
);

async function loadGlb(file) {
  const data = await readFile(file);
  const buffer = data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength);
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  return await new Promise((resolve, reject) => {
    loader.parse(buffer, "", resolve, reject);
  });
}

async function exportGlb(gltf, file) {
  const exporter = new GLTFExporter();
  const result = await exporter.parseAsync(gltf.scene, {
    binary: true,
    onlyVisible: false,
    animations: gltf.animations,
  });
  if (!(result instanceof ArrayBuffer)) {
    throw new Error("exporter did not return a binary GLB");
  }
  await mkdir(path.dirname(file), { recursive: true });
  await writeFile(file, Buffer.from(result));
}

async function main() {
  const catalogPath = path.join(sourceDir, "catalog.json");
  const catalog = JSON.parse(await readFile(catalogPath, "utf8"));
  const limit = Number(process.env.CATALOG_LIMIT || "0");
  const only = process.env.CATALOG_ONLY || "";
  const rig = process.env.CATALOG_RIG || "";
  const clips = (catalog.clips || []).filter((clip) => {
    if (only && clip.id !== only) return false;
    if (rig && clip.rig !== rig) return false;
    return true;
  });
  const selected = limit > 0 ? clips.slice(0, limit) : clips;
  console.log(
    `decompress: ${selected.length}/${catalog.clips?.length || 0} clips from ${sourceDir} -> ${targetDir}`
  );
  for (const clip of selected) {
    const source = path.join(sourceDir, clip.file);
    const target = path.join(targetDir, clip.file);
    const gltf = await loadGlb(source);
    await exportGlb(gltf, target);
    console.log(`  ${clip.id} (${gltf.animations?.length || 0} animations)`);
  }
  await mkdir(targetDir, { recursive: true });
  await copyFile(catalogPath, path.join(targetDir, "catalog.json"));
  const license = path.join(sourceDir, "LICENSE-CC0.MD");
  try {
    await copyFile(license, path.join(targetDir, "LICENSE-CC0.MD"));
  } catch {
    /* optional */
  }
  console.log("done");
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
