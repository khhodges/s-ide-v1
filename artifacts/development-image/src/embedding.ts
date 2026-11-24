/** Development Image is shown inside the Church Machine IDE shell. */
export const IDE_ROUTE = "/simulator/#development-image";

/** True only when the parent is the same-origin IDE view that hosts this app. */
export function isEmbeddedInIde(win: Window = window): boolean {
  if (win.parent === win) return false;
  try {
    return !!win.parent.document.getElementById("developmentImageFrame");
  } catch {
    return false;
  }
}

/** Exact retained review id (64 lowercase hex) or "latest"; anything else is rejected. */
export function validReviewId(value: string | null | undefined): string | null {
  return typeof value === "string" && (/^[0-9a-f]{64}$/.test(value) || value === "latest") ? value : null;
}
/** Review selection from ?view=review&review=<id-or-latest>; null for every other view. */
export function reviewFromSearch(search: string): string | null {
  const params = new URLSearchParams(search);
  if (params.get("view") !== "review") return null;
  return validReviewId(params.get("review")) ?? "latest";
}

export function ideUrl(search: string): string {
  const params = new URLSearchParams(search);
  const namespace = params.get("selection") || params.get("namespace");
  const review = reviewFromSearch(search);
  const query = [
    ...(namespace ? ["namespace=" + encodeURIComponent(namespace)] : []),
    ...(review ? ["review=" + encodeURIComponent(review)] : []),
  ];
  return IDE_ROUTE + (query.length ? "?" + query.join("&") : "");
}

/**
 * Standalone visits redirect to the integrated IDE view, preserving selection.
 * Embedded copies never redirect, so the IDE frame cannot loop.
 */
export function redirectStandalone(win: Window = window): boolean {
  if (isEmbeddedInIde(win)) return false;
  win.location.replace(ideUrl(win.location.search));
  return true;
}

export function notifyIde(message: Record<string, unknown>, win: Window = window) {
  if (isEmbeddedInIde(win)) win.parent.postMessage(message, win.location.origin);
}

/**
 * One-shot "Load development image" handoff from the IDE Build Approval view.
 * Accepted only from the same-origin hosting parent, only for an explicit
 * request id, and only when it names the exact Namespace already selected.
 * It never installs: it may only start prepare + target check, which ends at
 * the explicit runtime-replacement confirmation dialog.
 */
export type LoadRequest = {type: "development-image:load"; namespace: string; requestId: string; action?: "prepare" | "load"};
export function acceptLoadRequest(
  event: {origin: string; source: unknown; data: unknown},
  win: {parent: unknown; location: {origin: string}},
): LoadRequest | null {
  if (win.parent === win || event.source !== win.parent || event.origin !== win.location.origin) return null;
  const data = event.data as Partial<LoadRequest> | null;
  if (!data || data.type !== "development-image:load") return null;
  if (typeof data.namespace !== "string" || !data.namespace) return null;
  if (typeof data.requestId !== "string" || !data.requestId) return null;
  if (data.action !== undefined && data.action !== "prepare" && data.action !== "load") return null;
  return {type: data.type, namespace: data.namespace, requestId: data.requestId,
    ...(data.action ? {action:data.action} : {})};
}
/** The request runs only once, and only when the loaded inspection is that exact identity. */
export function loadRequestReady(request: LoadRequest | null, loadedId: string | undefined, handled: Set<string>): boolean {
  return !!request && !handled.has(request.requestId) && loadedId === request.namespace;
}
