import { useEffect, useRef, type RefObject } from "react";
import { clipboardHasPlainText, readClipboardFile } from "../utils/clipboard";

interface PasteTarget {
  element: () => HTMLElement | null;
  canPaste: () => boolean;
  isHovered: () => boolean;
  onFile: (file: File) => void;
}

const targets = new Set<PasteTarget>();
let listening = false;

const NON_EDITABLE_INPUT_TYPES = new Set([
  "button",
  "checkbox",
  "color",
  "file",
  "hidden",
  "image",
  "radio",
  "range",
  "reset",
  "submit",
]);

function isEditableElement(value: EventTarget | null): boolean {
  const element = value instanceof Element ? value : null;
  if (!element) return false;
  if (
    element.closest(
      "textarea, select, [contenteditable]:not([contenteditable='false']), [role='textbox']"
    )
  ) {
    return true;
  }
  const input = element.closest("input");
  return input instanceof HTMLInputElement && !NON_EDITABLE_INPUT_TYPES.has(input.type);
}

function isVisible(target: PasteTarget): boolean {
  const element = target.element();
  return Boolean(
    element && element.isConnected && element.getClientRects().length > 0
  );
}

function hasFocus(target: PasteTarget): boolean {
  const element = target.element();
  const active = document.activeElement;
  return Boolean(element && active && element.contains(active));
}

function blockedByModal(target: PasteTarget): boolean {
  const modals = Array.from(document.querySelectorAll('[aria-modal="true"]'));
  if (!modals.length) return false;
  const element = target.element();
  return Boolean(element && !modals.some((modal) => modal.contains(element)));
}

function handlePaste(event: ClipboardEvent) {
  if (event.defaultPrevented) return;
  const data = event.clipboardData;
  const file = readClipboardFile(data);
  if (!file) return;
  if (
    (isEditableElement(document.activeElement) || isEditableElement(event.target)) &&
    clipboardHasPlainText(data)
  ) {
    return;
  }

  const visible = Array.from(targets).filter(isVisible);
  if (!visible.length) return;
  const target =
    visible.find(hasFocus) ??
    visible.find((item) => item.isHovered()) ??
    (visible.length === 1 ? visible[0] : null);
  if (!target || !target.canPaste() || blockedByModal(target)) return;

  event.preventDefault();
  target.onFile(file);
}

function updateListener() {
  if (typeof document === "undefined") return;
  if (targets.size > 0 && !listening) {
    document.addEventListener("paste", handlePaste);
    listening = true;
  } else if (targets.size === 0 && listening) {
    document.removeEventListener("paste", handlePaste);
    listening = false;
  }
}

interface UseClipboardPasteOptions {
  elementRef: RefObject<HTMLElement | null>;
  disabled?: boolean;
  onFile: (file: File) => void;
}

export function useClipboardPaste({
  elementRef,
  disabled = false,
  onFile,
}: UseClipboardPasteOptions) {
  const onFileRef = useRef(onFile);
  const disabledRef = useRef(disabled);
  const hoveredRef = useRef(false);
  onFileRef.current = onFile;
  disabledRef.current = disabled;

  useEffect(() => {
    const target: PasteTarget = {
      element: () => elementRef.current,
      canPaste: () => !disabledRef.current && Boolean(elementRef.current?.isConnected),
      isHovered: () => hoveredRef.current,
      onFile: (file) => onFileRef.current(file),
    };
    targets.add(target);
    hoveredRef.current = false;
    updateListener();
    return () => {
      targets.delete(target);
      hoveredRef.current = false;
      updateListener();
    };
  }, [elementRef]);

  return {
    onPointerEnter: () => {
      hoveredRef.current = true;
    },
    onPointerLeave: () => {
      hoveredRef.current = false;
    },
  };
}
