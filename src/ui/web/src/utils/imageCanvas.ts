export function loadImageUrl(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error("invalid image"));
    image.src = url;
  });
}

export function canvasToBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("PNG encoding failed"));
    }, "image/png");
  });
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function snap16(value: number): number {
  return Math.max(16, Math.round(value / 16) * 16);
}

export function frameDimension(value: number): number {
  return clamp(snap16(value), 256, 2048);
}

export function revokeBlobUrl(url?: string): void {
  if (url?.startsWith("blob:")) URL.revokeObjectURL(url);
}
