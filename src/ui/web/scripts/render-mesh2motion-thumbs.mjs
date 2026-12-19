// Generates SVG thumbnails (skeleton silhouette) and real durations for the catalog
// do Mesh2Motion. Usa o GLTFLoader + MeshoptDecoder do three para lidar com
// EXT_meshopt_compression. Executado por build/vendor-mesh2motion-animations.py.
//
// Uso: node scripts/render-mesh2motion-thumbs.mjs <catalog.json> <outDir>

import fs from "node:fs";
import path from "node:path";

globalThis.self = globalThis;

const THREE = await import("three");
const { GLTFLoader } = await import("three/examples/jsm/loaders/GLTFLoader.js");
const meshoptModule = await import("three/examples/jsm/libs/meshopt_decoder.module.js");
const MeshoptDecoder = meshoptModule.MeshoptDecoder || meshoptModule.default;

const catalogPath = process.argv[2];
const outDir = process.argv[3];
if (!catalogPath || !outDir) {
  console.error("uso: node render-mesh2motion-thumbs.mjs <catalog.json> <outDir>");
  process.exit(2);
}

const catalog = JSON.parse(fs.readFileSync(catalogPath, "utf8"));
const fpsByRig = Object.fromEntries((catalog.rigs || []).map((rig) => [rig.id, rig.fps || 24]));

const loader = new GLTFLoader();
loader.setMeshoptDecoder(MeshoptDecoder);

const SIZE = 512;
const MARGIN = 0.12 * SIZE;
const YAW = (-32 * Math.PI) / 180;
const PITCH = (12 * Math.PI) / 180;
const LINE = "#7c6cff";
const JOINT = "#c4b5fd";

function boneEdges(bones) {
  const indexOf = new Map(bones.map((bone, index) => [bone, index]));
  const edges = [];
  for (let i = 0; i < bones.length; i += 1) {
    let parent = bones[i].parent;
    while (parent && !parent.isBone) parent = parent.parent;
    if (parent && indexOf.has(parent)) edges.push([indexOf.get(parent), i]);
  }
  return edges;
}

function worldPositions(bones) {
  const points = [];
  const v = new THREE.Vector3();
  for (const bone of bones) {
    bone.getWorldPosition(v);
    points.push([v.x, v.y, v.z]);
  }
  return points;
}

function spread(points) {
  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  for (const [x, y, z] of points) {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (z < minZ) minZ = z;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
    if (z > maxZ) maxZ = z;
  }
  return maxX - minX + (maxY - minY) + (maxZ - minZ);
}

function project(points) {
  let minX = Infinity, minY = Infinity, minZ = Infinity;
  let maxX = -Infinity, maxY = -Infinity, maxZ = -Infinity;
  for (const [x, y, z] of points) {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (z < minZ) minZ = z;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
    if (z > maxZ) maxZ = z;
  }
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  const cz = (minZ + maxZ) / 2;
  const cosY = Math.cos(YAW), sinY = Math.sin(YAW);
  const cosX = Math.cos(PITCH), sinX = Math.sin(PITCH);
  const screen = points.map(([x, y, z]) => {
    const dx = x - cx, dy = y - cy, dz = z - cz;
    const x1 = dx * cosY - dz * sinY;
    const z1 = dx * sinY + dz * cosY;
    const y1 = dy * cosX - z1 * sinX;
    return [x1, y1];
  });
  let sxMin = Infinity, syMin = Infinity, sxMax = -Infinity, syMax = -Infinity;
  for (const [x, y] of screen) {
    if (x < sxMin) sxMin = x;
    if (y < syMin) syMin = y;
    if (x > sxMax) sxMax = x;
    if (y > syMax) syMax = y;
  }
  const spanX = Math.max(sxMax - sxMin, 1e-6);
  const spanY = Math.max(syMax - syMin, 1e-6);
  const scale = Math.min((SIZE - 2 * MARGIN) / spanX, (SIZE - 2 * MARGIN) / spanY);
  const midX = (sxMin + sxMax) / 2;
  const midY = (syMin + syMax) / 2;
  return screen.map(([x, y]) => [
    SIZE / 2 + (x - midX) * scale,
    SIZE / 2 - (y - midY) * scale,
  ]);
}

function buildSvg(points, edges) {
  const screen = project(points);
  const lines = edges
    .map(([a, b]) => {
      const [x1, y1] = screen[a];
      const [x2, y2] = screen[b];
      return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`;
    })
    .join("");
  const dots = screen
    .map(([x, y]) => `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.2"/>`)
    .join("");
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${SIZE} ${SIZE}" width="${SIZE}" height="${SIZE}">` +
    `<g stroke="${LINE}" stroke-width="4" stroke-linecap="round" opacity="0.95">${lines}</g>` +
    `<g fill="${JOINT}">${dots}</g>` +
    `</svg>`
  );
}

async function processClip(clip) {
  const glbPath = path.join(outDir, clip.file);
  const buffer = fs.readFileSync(glbPath);
  const arrayBuffer = buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength);
  const gltf = await loader.parseAsync(arrayBuffer, "");
  const root = gltf.scene;
  root.updateMatrixWorld(true);

  const bones = [];
  root.traverse((object) => {
    if (object.isBone) bones.push(object);
  });

  const animation = (gltf.animations || [])[0];
  const duration = animation?.duration ?? 0;

  if (bones.length > 0) {
    const edges = boneEdges(bones);
    let best = null;
    if (animation && duration > 0) {
      const mixer = new THREE.AnimationMixer(root);
      mixer.clipAction(animation).play();
      const candidates = [0.25, 0.5, 0.75].map((f) => duration * f);
      for (const time of candidates) {
        mixer.setTime(time);
        root.updateMatrixWorld(true);
        const points = worldPositions(bones);
        const value = spread(points);
        if (!best || value > best.value) best = { points, value };
      }
      mixer.stopAllAction();
    } else {
      best = { points: worldPositions(bones), value: 0 };
    }
    if (best) {
      const svg = buildSvg(best.points, edges);
      const relative = clip.thumbnail.replace(/^\/animation-catalog\//, "");
      const target = path.join(outDir, relative);
      fs.mkdirSync(path.dirname(target), { recursive: true });
      fs.writeFileSync(target, svg);
    }
  }

  clip.duration = Number(duration.toFixed(4));
  clip.frameCount = Math.round(duration * (fpsByRig[clip.rig] || 24));
}

let done = 0;
for (const clip of catalog.clips) {
  try {
    await processClip(clip);
  } catch (error) {
    console.warn(`falha em ${clip.file}: ${error instanceof Error ? error.message : error}`);
  }
  done += 1;
  if (done % 25 === 0 || done === catalog.clips.length) {
    console.log(`  thumbs ${done}/${catalog.clips.length}`);
  }
}

fs.writeFileSync(catalogPath, JSON.stringify(catalog, null, 1), "utf8");
console.log("catalog updated with durations/thumbnails.");
