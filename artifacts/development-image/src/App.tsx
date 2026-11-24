import { useState } from "react";
import DevelopmentImage from "./DevelopmentImage";
import NextBitstreamDesign from "./NextBitstreamDesign";
import TargetBuildPreview from "./TargetBuildPreview";
import PrivateBuildReview from "./PrivateBuildReview";
import { reviewFromSearch } from "./embedding";

export type Mode = "image" | "target" | "saved";
/** Read-only direct view: ?view=target shows the target preview (same iframe hosting rules apply). */
export const initialMode = (search: string): Mode => {
  const view = new URLSearchParams(search).get("view");
  return view === "target" || view === "saved" ? view : "image";
};

// All views stay mounted so drafts and in-flight state survive Switch cycles.
export default function App() {
  // Direct review loads mount ONLY the read-only review: no legacy view (which
  // may prepare or accept load handoffs) is constructed in this document.
  const [review] = useState(() => reviewFromSearch(window.location.search));
  if (review) return <PrivateBuildReview initialId={review} />;
  return <Workbench />;
}

function Workbench() {
  const [mode, setMode] = useState<Mode>(() => initialMode(window.location.search));
  const [returnKey, setReturnKey] = useState("");
  const [error, setError] = useState("");
  async function returnToDesigner() {
    try {
      const host = window.parent as Window & {DevelopmentImageView?: {openDesigner(key: string): Promise<void>}};
      if (!returnKey || host === window || !host.DevelopmentImageView?.openDesigner)
        throw Error("Select a saved Namespace in Image Development inside the IDE to return to its designer.");
      await host.DevelopmentImageView.openDesigner(returnKey);
      setError(""); setMode("image");
    } catch (cause) { setError(cause instanceof Error ? cause.message : String(cause)); }
  }
  return <>
    <div hidden={mode !== "image"}>
      <DevelopmentImage onSwitch={key => { setReturnKey(key); setMode("saved"); }} />
    </div>
    <div hidden={mode !== "target"}>
      {error && <p className="kiss-api-error" role="alert">{error} No saved data was changed.</p>}
      <TargetBuildPreview hidden={mode !== "target"} canReturn={!!returnKey} onReturn={() => void returnToDesigner()} onSavedLayout={() => setMode("saved")} />
    </div>
    <div hidden={mode !== "saved"}>
      <NextBitstreamDesign returnKey={returnKey} hidden={mode !== "saved"} onReturned={() => setMode("image")} onPreview={() => setMode("target")} />
    </div>
  </>;
}
