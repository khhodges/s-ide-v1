import { useState } from "react";
import DevelopmentImage from "./DevelopmentImage";
import NextBitstreamDesign from "./NextBitstreamDesign";
import TargetBuildPreview from "./TargetBuildPreview";

export type Mode = "image" | "target" | "saved";
/** Read-only direct view: ?view=target shows the target preview (same iframe hosting rules apply). */
export const initialMode = (search: string): Mode => new URLSearchParams(search).get("view") === "target" ? "target" : "image";

// All views stay mounted so drafts and in-flight state survive Switch cycles.
export default function App() {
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
      <DevelopmentImage onSwitch={key => { setReturnKey(key); setMode("target"); }} />
    </div>
    <div hidden={mode !== "target"}>
      {error && <p className="kiss-api-error" role="alert">{error} No saved data was changed.</p>}
      <TargetBuildPreview hidden={mode !== "target"} canReturn={!!returnKey} onReturn={() => void returnToDesigner()} onSavedLayout={() => setMode("saved")} />
    </div>
    <div hidden={mode !== "saved"}>
      <div className="kiss-workbench"><p className="kiss-api-message">Saved-layout inspection — legacy saved copies, not the approved target.{" "}
        <button type="button" onClick={() => setMode("target")}>Back to target build</button></p></div>
      <NextBitstreamDesign returnKey={returnKey} hidden={mode !== "saved"} onReturned={() => setMode("image")} />
    </div>
  </>;
}
