/** Detects whether the image already has relevant transparency (background removed). */
export async function imageHasTransparency(
  source: Blob | File | string,
  threshold = 0.001
): Promise<boolean> {
  let objectUrl: string | null = null;
  try {
    let blob: Blob;
    if (typeof source === "string") {
      const response = await fetch(source);
      if (!response.ok) return false;
      blob = await response.blob();
    } else {
      blob = source;
    }
    objectUrl = URL.createObjectURL(blob);
    const image = await loadImage(objectUrl);
    const maxSide = 256;
    const scale = Math.min(1, maxSide / Math.max(image.width, image.height));
    const width = Math.max(1, Math.round(image.width * scale));
    const height = Math.max(1, Math.round(image.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) return false;
    ctx.drawImage(image, 0, 0, width, height);
    const data = ctx.getImageData(0, 0, width, height).data;
    let transparent = 0;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] < 250) transparent += 1;
    }
    return transparent / Math.max(1, width * height) > threshold;
  } catch {
    return false;
  } finally {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("invalid image"));
    image.src = url;
  });
}
