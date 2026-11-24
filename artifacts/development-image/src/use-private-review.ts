import { useEffect, useState } from "react";
import { request } from "./image-api";
import { validReviewId } from "./embedding";
import type { PrivateBuildReview, ReviewCatalogEntry } from "./private-build-review-types";

/** GET-only. Never prepares, installs or reuses the record as a PreparedImage. */
export type ReviewState =
  | {phase: "loading"; entries: ReviewCatalogEntry[]}
  | {phase: "error"; entries: ReviewCatalogEntry[]; error: string}
  | {phase: "empty"; entries: ReviewCatalogEntry[]}
  | {phase: "ready"; entries: ReviewCatalogEntry[]; review: PrivateBuildReview};

export function latestEntry(entries: ReviewCatalogEntry[]): ReviewCatalogEntry | undefined {
  return [...entries].sort((a, b) => b.createdAt.localeCompare(a.createdAt))[0];
}

export function usePrivateReview(selection: string, reload: number): ReviewState {
  const [state, setState] = useState<ReviewState>({phase: "loading", entries: []});
  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    setState(prev => ({phase: "loading", entries: prev.entries}));
    (async () => {
      const id = validReviewId(selection);
      if (!id) throw Error(`"${selection}" is not a retained review id (64 hex characters or "latest").`);
      const catalog = await request<{ok: true; entries: ReviewCatalogEntry[]}>(
        "/api/development-image/private-reviews", {signal, method: "GET"});
      const entries = Array.isArray(catalog.entries) ? catalog.entries : [];
      const exact = id === "latest" ? latestEntry(entries)?.id : id;
      if (!exact) { if (!signal.aborted) setState({phase: "empty", entries}); return; }
      const review = await request<{ok: true} & PrivateBuildReview>(
        "/api/development-image/private-reviews/" + exact, {signal, method: "GET"});
      if (review.schema !== "church.private-build-review/v1")
        throw Error(`Unsupported review schema ${String(review.schema)}. Nothing was interpreted.`);
      if (review.id !== exact) throw Error("The server returned a different review id than requested.");
      if (!signal.aborted) setState({phase: "ready", entries, review});
    })().catch(cause => {
      if (!signal.aborted) setState(prev => ({phase: "error", entries: prev.entries,
        error: cause instanceof Error ? cause.message : String(cause)}));
    });
    return () => controller.abort();
  }, [selection, reload]);
  return state;
}
