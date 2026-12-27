const NOISE_TOKENS = new Set([
  "bone", "bones", "jnt", "joint", "joints", "def", "deform", "org", "mch",
  "ctrl", "bn", "armature", "b", "j", "skin", "rig", "end", "tip", "leaf",
  "twist", "helper", "roll", "aux",
]);

const COMPOUND_TOKENS: Record<string, string[]> = {
  upperarm: ["upper", "arm"],
  lowerarm: ["lower", "arm"],
  forearm: ["fore", "arm"],
  upperleg: ["upper", "leg"],
  lowerleg: ["lower", "leg"],
  upleg: ["up", "leg"],
  loleg: ["lo", "leg"],
  upperchest: ["upper", "chest"],
  lowerchest: ["lower", "chest"],
  clavicle: ["shoulder"],
  collar: ["shoulder"],
};

const LEFT_TOKENS = new Set(["left", "l", "lf", "lft"]);
const RIGHT_TOKENS = new Set(["right", "r", "rt", "rgt"]);
const FINGER_DIGITS: Record<string, string> = {
  thumb: "thumb",
  index: "index",
  middle: "middle",
  ring: "ring",
  pinky: "pinky",
  little: "pinky",
};
export const FINGER_SLOT_RE = /^(left|right)_(thumb|index|middle|ring|pinky)(?:_(\d+))?$/;

export function tokenizeBone(name: string): string[] {
  const segment = name.split("|").pop()?.split(":").pop() || name;
  const spaced = segment
    .replace(/([a-z])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .replace(/([A-Za-z])(\d)/g, "$1 $2")
    .replace(/(\d)([A-Za-z])/g, "$1 $2")
    .toLowerCase();
  const raw = spaced.split(/[^a-z0-9]+/).filter(Boolean);
  const tokens: string[] = [];
  for (const token of raw) {
    const compound = COMPOUND_TOKENS[token];
    if (compound) tokens.push(...compound);
    else if (!NOISE_TOKENS.has(token)) tokens.push(token);
  }
  return tokens;
}

export function isLeafBone(name: string): boolean {
  const segment = name.split("|").pop()?.split(":").pop() || name;
  const spaced = segment.replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  const tokens = spaced
    .split(/[^A-Za-z]+/)
    .filter(Boolean)
    .map((token) => token.toLowerCase());
  return tokens.length > 0 && ["leaf", "tip", "nub", "end"].includes(tokens[tokens.length - 1]);
}

export function isHelperBone(name: string): boolean {
  const lowered = name.toLowerCase();
  return ["twist", "helper", "_mch", "mch_"].some((token) => lowered.includes(token));
}

export function slotForBone(name: string, parentSlot?: string | null): string | null {
  const tokens = tokenizeBone(name);
  if (tokens.length === 0) return null;
  const has = (...values: string[]) => values.some((value) => tokens.includes(value));
  const numbers = tokens
    .filter((token) => /^\d+$/.test(token))
    .map((token) => Number.parseInt(token, 10));
  const side = tokens.some((token) => LEFT_TOKENS.has(token))
    ? "left"
    : tokens.some((token) => RIGHT_TOKENS.has(token))
      ? "right"
      : "";

  if (has("hips", "hip", "pelvis")) return "hips";
  if (has("head")) return "head";
  if (has("neck")) return "neck";
  if (has("spine")) {
    const index = numbers[0];
    if (index === 3) return "spine3";
    if (index === 2) return "spine2";
    if (index === 1) return "spine1";
    return "spine";
  }
  if (has("chest")) return "spine3";
  if (!side) return null;
  if (has("eye")) return `${side}_eye`;

  const finger = tokens
    .map((token) => FINGER_DIGITS[token])
    .find((value): value is string => Boolean(value));
  if (finger) {
    const segment = numbers[0];
    return `${side}_${finger}${segment !== undefined ? `_${segment}` : ""}`;
  }

  if (has("shoulder")) return `${side}_shoulder`;
  if (has("upper") && has("arm")) return `${side}_upperarm`;
  if (has("fore", "lower", "lo") && has("arm")) return `${side}_forearm`;
  if (has("elbow")) return `${side}_forearm`;
  if (has("upper", "up") && has("leg")) return `${side}_upleg`;
  if (has("thigh")) return `${side}_upleg`;
  if (has("calf", "shin")) return `${side}_leg`;
  if (has("knee")) return `${side}_leg`;
  if (has("lower", "lo") && has("leg")) return `${side}_leg`;
  if (has("foot", "ankle")) return `${side}_foot`;
  if (has("toe", "ball")) return `${side}_toe`;
  if (has("hand") && !has("finger")) return `${side}_hand`;
  if (has("arm")) return `${side}_upperarm`;
  if (has("leg")) {
    if (parentSlot === "hips") return `${side}_upleg`;
    if (parentSlot === `${side}_upleg` || parentSlot === `${side}_leg`) return `${side}_leg`;
    return `${side}_upleg`;
  }
  return null;
}

export function classifyBoneNames(
  names: string[],
  parents: Record<string, string | null | undefined> = {}
): Record<string, string | null> {
  const namesSet = new Set(names);
  const slots: Record<string, string | null> = {};
  const visiting = new Set<string>();
  const resolve = (name: string): string | null => {
    if (name in slots) return slots[name];
    if (visiting.has(name)) return null;
    visiting.add(name);
    const parent = parents[name];
    const parentSlot = parent && namesSet.has(parent) ? resolve(parent) : null;
    slots[name] = slotForBone(name, parentSlot);
    visiting.delete(name);
    return slots[name];
  };
  for (const name of names) resolve(name);
  return slots;
}

export function depthMap(
  names: string[],
  parents: Record<string, string | null | undefined> = {}
): Record<string, number> {
  const namesSet = new Set(names);
  const result: Record<string, number> = {};
  for (const name of namesSet) {
    let depth = 0;
    let parent = parents[name] ?? null;
    const seen = new Set([name]);
    while (parent && namesSet.has(parent) && !seen.has(parent)) {
      seen.add(parent);
      depth += 1;
      parent = parents[parent] ?? null;
    }
    result[name] = depth;
  }
  return result;
}

function chainKey(slot: string): string | null {
  if (slot.startsWith("spine")) return "spine";
  if (slot === "neck") return "neck";
  const match = FINGER_SLOT_RE.exec(slot);
  if (match) return `${match[1]}_${match[2]}`;
  return null;
}

function pairChains(
  source: Array<[string, string]>,
  target: Array<[string, string]>,
  sequential = false
): Record<string, string> {
  const result: Record<string, string> = {};
  if (source.length === 0 || target.length === 0) return result;
  if (sequential || source.length === target.length) {
    const count = Math.min(source.length, target.length);
    for (let index = 0; index < count; index++) {
      result[source[index][0]] = target[index][0];
    }
    return result;
  }
  if (target.length === 1) {
    result[source[0][0]] = target[0][0];
    return result;
  }
  const used = new Set<string>();
  source.forEach(([sourceName], index) => {
    let targetIndex =
      source.length === 1
        ? 0
        : Math.round((index * (target.length - 1)) / (source.length - 1));
    targetIndex = Math.max(0, Math.min(target.length - 1, targetIndex));
    const candidate = target[targetIndex][0];
    if (used.has(candidate)) return;
    used.add(candidate);
    result[sourceName] = candidate;
  });
  return result;
}

export function autoMapBones(
  sourceBones: string[],
  targetBones: string[],
  sourceParents: Record<string, string | null | undefined> = {},
  targetParents: Record<string, string | null | undefined> = {},
  base: Record<string, string> = {}
): Record<string, string> {
  const sourceSlots = classifyBoneNames(sourceBones, sourceParents);
  const targetSlots = classifyBoneNames(targetBones, targetParents);
  const sourceDepth = depthMap(sourceBones, sourceParents);
  const targetDepth = depthMap(targetBones, targetParents);
  const targetCandidates = new Map<string, string[]>();
  for (const name of targetBones) {
    if (isHelperBone(name)) continue;
    const slot = targetSlots[name];
    if (!slot) continue;
    const list = targetCandidates.get(slot) || [];
    list.push(name);
    targetCandidates.set(slot, list);
  }
  for (const list of targetCandidates.values()) {
    list.sort((a, b) => {
      const leafDiff = Number(isLeafBone(a)) - Number(isLeafBone(b));
      if (leafDiff !== 0) return leafDiff;
      const depthDiff = (targetDepth[a] ?? 0) - (targetDepth[b] ?? 0);
      if (depthDiff !== 0) return depthDiff;
      return a.localeCompare(b);
    });
  }

  const mapping: Record<string, string> = {};
  const usedTargets = new Set<string>();
  for (const [sourceName, targetName] of Object.entries(base)) {
    if (!sourceBones.includes(sourceName) || !targetBones.includes(targetName)) continue;
    if (usedTargets.has(targetName)) continue;
    mapping[sourceName] = targetName;
    usedTargets.add(targetName);
  }

  const roles = new Set<string>(["spine", "neck"]);
  for (const slot of [...Object.values(sourceSlots), ...Object.values(targetSlots)]) {
    if (!slot) continue;
    const key = chainKey(slot);
    if (key) roles.add(key);
  }
  for (const role of Array.from(roles).sort()) {
    const sourceChain = sourceBones
      .filter((name) => {
        const slot = sourceSlots[name];
        return Boolean(slot && chainKey(slot) === role && !isLeafBone(name));
      })
      .sort((a, b) => (sourceDepth[a] ?? 0) - (sourceDepth[b] ?? 0) || a.localeCompare(b))
      .map((name) => [name, sourceSlots[name] || ""] as [string, string]);
    const targetChain = targetBones
      .filter((name) => {
        const slot = targetSlots[name];
        return Boolean(
          slot &&
            chainKey(slot) === role &&
            !isLeafBone(name) &&
            !isHelperBone(name)
        );
      })
      .sort((a, b) => (targetDepth[a] ?? 0) - (targetDepth[b] ?? 0) || a.localeCompare(b))
      .map((name) => [name, targetSlots[name] || ""] as [string, string]);
    for (const [sourceName, targetName] of Object.entries(
      pairChains(sourceChain, targetChain, role !== "spine" && role !== "neck")
    )) {
      if (mapping[sourceName] || usedTargets.has(targetName)) continue;
      mapping[sourceName] = targetName;
      usedTargets.add(targetName);
    }
  }

  const sourceOrder = [...sourceBones]
    .filter((name) => !isLeafBone(name) && !isHelperBone(name))
    .sort((a, b) => (sourceDepth[a] ?? 0) - (sourceDepth[b] ?? 0) || a.localeCompare(b));
  for (const sourceName of sourceOrder) {
    if (mapping[sourceName]) continue;
    const slot = sourceSlots[sourceName];
    if (!slot) continue;
    for (const candidate of targetCandidates.get(slot) || []) {
      if (usedTargets.has(candidate)) continue;
      mapping[sourceName] = candidate;
      usedTargets.add(candidate);
      break;
    }
  }
  return mapping;
}
