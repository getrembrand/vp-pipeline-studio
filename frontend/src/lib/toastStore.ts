/** A tiny external store so toasts can be raised from anywhere, including outside React. */

export type ToastTone = "info" | "success" | "error";

export interface Toast {
  id: number;
  tone: ToastTone;
  message: string;
}

const LIFETIME_MS = 5000;

let toasts: Toast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit(next: Toast[]): void {
  toasts = next;
  listeners.forEach((listener) => listener());
}

export const toastStore = {
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
  getSnapshot: (): Toast[] => toasts,
  dismiss(id: number): void {
    emit(toasts.filter((toast) => toast.id !== id));
  },
  show(tone: ToastTone, message: string): void {
    const id = nextId++;
    emit([...toasts, { id, tone, message }]);
    setTimeout(() => toastStore.dismiss(id), LIFETIME_MS);
  },
};

export const toast = {
  info: (message: string) => toastStore.show("info", message),
  success: (message: string) => toastStore.show("success", message),
  error: (message: string) => toastStore.show("error", message),
};
