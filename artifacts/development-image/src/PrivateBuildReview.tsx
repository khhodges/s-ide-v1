import "./_kiss.css";
import "./private-review.css";
import { Fragment, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { isEmbeddedInIde, notifyIde, validReviewId } from "./embedding";
import { usePrivateReview } from "./use-private-review";
import type { PrivateBuildReview as Review, ReviewBindingRow, ReviewSlot, ReviewThread } from "./private-build-review-types";

const hex = (v: number | null | undefined, pad = 8) =>
  v == null || !Number.isFinite(v) ? "NULL" : "0x" + (v >>> 0).toString(16).toUpperCase().padStart(pad, "0");
const PAGE = 128;
type Tab = "overview" | "namespaces" | "references" | "threads" | "compilations" | "image" | "evidence";

function Flag({ok, yes, no}: {ok: boolean; yes: string; no: string}) {
  return <span className={"pbr-flag " + (ok ? "is-ok" : "is-bad")}>{ok ? yes : no}</span>;
}
function Claim({label, value}: {label: string; value: false}) {
  return <div className="pbr-claim"><span>{label}</span><b>{String(value)}</b><small>not claimed</small></div>;
}
function Json({value, label}: {value: unknown; label: string}) {
  const [open, setOpen] = useState(false);
  if (value == null) return <span className="pbr-null">NULL</span>;
  return <details className="pbr-json" onToggle={e => setOpen((e.target as HTMLDetailsElement).open)}>
    <summary>{label} <em>{Array.isArray(value) ? `${value.length} items` : typeof value === "object" ? `${Object.keys(value as object).length} keys` : typeof value}</em></summary>
    {open && <pre>{JSON.stringify(value, null, 2)}</pre>}
  </details>;
}
function Hash({value}: {value: string | null | undefined}) {
  return value ? <code className="pbr-hash" title={value}>{value}</code> : <span className="pbr-null">NULL</span>;
}
function Dl({rows}: {rows: Array<[string, ReactNode]>}) {
  return <dl className="pbr-dl">{rows.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl>;
}

/** Paged word viewer: renders one page of rows, never thousands of nodes. */
function Words({columns, base = 0, unit = "word", title}: {
  columns: Array<{label: string; words: number[]}>; base?: number; unit?: "word" | "byte"; title: string;
}) {
  const length = Math.max(0, ...columns.map(c => c.words.length));
  const [page, setPage] = useState(0);
  const [jump, setJump] = useState("");
  const [diffOnly, setDiffOnly] = useState(false);
  const pages = Math.max(1, Math.ceil(length / PAGE));
  const differs = (i: number) => columns.some(c => c.words[i] !== columns[0].words[i]);
  const diffIdx = useMemo(() => columns.length > 1 ? Array.from({length}, (_, i) => i).filter(i => columns.some(c => c.words[i] !== columns[0].words[i])) : [], [columns, length]);
  const indices = diffOnly ? diffIdx.slice(page * PAGE, page * PAGE + PAGE)
    : Array.from({length: Math.min(PAGE, length - page * PAGE)}, (_, i) => page * PAGE + i);
  const total = diffOnly ? Math.max(1, Math.ceil(diffIdx.length / PAGE)) : pages;
  useEffect(() => setPage(0), [length]);
  function go() {
    const n = /^0x/i.test(jump) ? parseInt(jump, 16) : Number(jump);
    if (!Number.isFinite(n)) return;
    const index = unit === "byte" ? Math.floor(n / 4) : n;
    setDiffOnly(false); setPage(Math.min(pages - 1, Math.max(0, Math.floor(index / PAGE))));
  }
  if (!length) return <p className="pbr-muted">{title}: no words recorded.</p>;
  return <div className="pbr-words">
    <div className="pbr-words-bar">
      <strong>{title}</strong><span>{length.toLocaleString()} words</span>
      {columns.length > 1 && <label className="pbr-inline"><input type="checkbox" checked={diffOnly} onChange={e => {setDiffOnly(e.target.checked); setPage(0);}} /> differing only ({diffIdx.length})</label>}
      <input aria-label={`Jump to ${unit} index`} placeholder={unit === "byte" ? "byte addr / 0x" : "word index / 0x"} value={jump} onChange={e => setJump(e.target.value)} onKeyDown={e => e.key === "Enter" && go()} />
      <button onClick={go}>Go</button>
      <button disabled={page === 0} onClick={() => setPage(page - 1)}>Prev</button>
      <span>page {page + 1}/{total}</span>
      <button disabled={page >= total - 1} onClick={() => setPage(page + 1)}>Next</button>
    </div>
    <div className="pbr-scroll"><table className="pbr-table pbr-mono"><thead><tr>
      <th>word</th><th>{unit === "byte" ? "byte addr" : "abs word"}</th>{columns.map(c => <th key={c.label}>{c.label}</th>)}
    </tr></thead><tbody>{indices.map(i => <tr key={i} className={columns.length > 1 && differs(i) ? "pbr-diff" : undefined}>
      <td>{i}</td><td>{unit === "byte" ? hex((base + i) * 4) : base + i}</td>
      {columns.map(c => <td key={c.label}>{c.words[i] === undefined ? <span className="pbr-null">absent</span> : hex(c.words[i])}</td>)}
    </tr>)}</tbody></table></div>
  </div>;
}

function BindingTable({rows}: {rows: ReviewBindingRow[]}) {
  if (!rows.length) return <p className="pbr-muted">No C-list rows recorded.</p>;
  return <div className="pbr-scroll"><table className="pbr-table pbr-mono"><thead><tr>
    <th>row</th><th>name</th><th>perm</th><th>status</th><th>previous GT</th><th>new GT</th><th>target slot</th></tr></thead>
    <tbody>{rows.map(r => <tr key={r.index} className={r.newGT == null ? "pbr-unresolved" : undefined}>
      <td>{r.index}</td><td>{r.name}</td><td>{r.permissions}</td><td>{r.status}</td>
      <td>{hex(r.previousGT)}</td><td>{r.newGT == null ? <b className="pbr-null">NULL unresolved</b> : hex(r.newGT)}</td>
      <td>{r.targetSlot ?? <span className="pbr-null">NULL</span>}</td></tr>)}</tbody></table></div>;
}

function SlotDetail({slot, ns}: {slot: ReviewSlot; ns: Review["namespaces"][number]}) {
  const d = slot.descriptor;
  return <div className="pbr-detail">
    <h3>Slot {slot.slot} · {slot.name} <small>{slot.kind} · {slot.policy}</small></h3>
    <section><h4>Namespace descriptor (raw)</h4>
      <Dl rows={[
        ["words", <span className="pbr-mono">{d.words.map(w => hex(w)).join(" ")}</span>],
        ["descriptor position", `absolute word ${d.storedWordOffset} · Namespace-relative word ${d.storedWordOffset - ns.baseWord}`],
        ["location", `${hex(d.location)} (${d.location} ${d.locationUnit}s)`],
        ["byte address", d.byteAddress == null ? <span className="pbr-null">NULL</span> : `${hex(d.byteAddress)} bytes`],
        ["inclusive word limit", d.empty ? "Empty descriptor; no span" : `${d.limitWords} · covers ${d.limitWords + 1} words (${(d.limitWords + 1) * 4} bytes)`],
        ["location unit", d.locationUnit], ["sequence", String(d.sequence)], ["cache token", hex(d.cacheToken)],
        ["seal valid", d.empty ? "Empty descriptor; no seal" : <Flag ok={d.sealValid} yes="valid" no="INVALID" />], ["empty", String(d.empty)],
        ["boot / resident", `${slot.boot} / ${slot.resident}`], ["slot sequence", String(slot.sequence)],
      ]} />
    </section>
    {slot.preparedThread && <section><h4>Prepared Thread</h4><Json label="preparedThread" value={slot.preparedThread} /></section>}
    <section><h4>Binding</h4>{slot.binding ? <>
      <Dl rows={[["status", slot.binding.status], ["reason", slot.binding.reason || "none"], ["derivative hash", <Hash value={slot.binding.derivativeHash} />]]} />
      <BindingTable rows={slot.binding.rows} />
      <Json label="calls" value={slot.binding.calls} />
    </> : <p className="pbr-muted">No binding record for this slot.</p>}</section>
    <section><h4>LUMP</h4>{slot.lump ? <>
      <Dl rows={[
        ["filename", slot.lump.filename], ["binary SHA-256", <Hash value={slot.lump.binaryHash} />],
        ["canonical words", String(slot.lump.canonicalWordCount)], ["code words", String(slot.lump.codeWordCount)],
        ["C-list rows", String(slot.lump.clistRowCount)], ["source note", slot.lump.sourceNote || "none"],
      ]} />
      <Json label="API / methods" value={slot.lump.api} />
      <Json label="compilation inputs" value={slot.lump.compilation} />
      {slot.lump.embeddedSource != null
        ? <details className="pbr-json"><summary>embedded source <em>{slot.lump.embeddedSource.length} chars</em></summary><pre>{slot.lump.embeddedSource}</pre></details>
        : <p className="pbr-muted">No embedded source retained. Source claims are unverified.</p>}
      <Words title="Source canonical vs localized bound vs actual runtime" columns={[
        {label: "canonical (source)", words: slot.lump.canonicalWords},
        {label: "bound (localized)", words: slot.lump.boundWords},
        {label: "runtime (actual)", words: slot.lump.runtimeWords}]} />
    </> : <p className="pbr-muted">Not a LUMP slot.</p>}</section>
  </div>;
}

function ThreadCard({t}: {t: ReviewThread}) {
  return <article className="pbr-card">
    <h3>{t.name} <small>{t.namespaceName} · slot {t.slot}</small></h3>
    <Dl rows={[
      ["size / stack", `${t.sizeWords} / ${t.stackWords} words`],
      ["CR0 target", `${t.entryName} · slot ${t.entrySlot}`],
      ["active frame NIA", `${hex(t.entryNia)}${t.entryNia === 0x7fff ? " · poison-root sentinel, not an executable entry offset" : ""}`],
      ["actor", t.actorName ? `${t.actorName} · slot ${t.actorSlot}` : <span className="pbr-null">NULL</span>],
      ["body SHA-256", <Hash value={t.bodySha256} />], ["expected SHA-256", <Hash value={t.expectedSha256} />],
      ["template match", t.exactTemplateMatch == null ? "No independent template comparison recorded" : <Flag ok={t.exactTemplateMatch} yes="exact" no="MISMATCH" />],
      ["protected STO word", hex(t.protectedStoWord)],
      ["poison root preserved", <Flag ok={t.poisonRootPreserved} yes="preserved" no="NOT preserved" />],
    ]} />
    <div className="pbr-regs">
      {t.capabilityRegisters.map((v, i) => <span key={"c" + i}><i>CR{i}</i>{hex(v)}</span>)}
      {t.dataRegisters.map((v, i) => <span key={"d" + i}><i>DR{i}</i>{hex(v)}</span>)}
    </div>
    <Words title="Active stored frame (STO+1, STO+2)" columns={[{label: "value", words: t.resumeFrame}]} />
    <Words title="Root frame" columns={[{label: "value", words: t.rootFrame}]} />
  </article>;
}

export default function PrivateBuildReview({initialId}: {initialId: string}) {
  const [selection, setSelection] = useState(initialId);
  const [reload, setReload] = useState(0);
  const state = usePrivateReview(selection, reload);
  const [tab, setTab] = useState<Tab>("overview");
  const [nsIndex, setNsIndex] = useState(0);
  const [slotFilter, setSlotFilter] = useState("");
  const [slotNo, setSlotNo] = useState<number | null>(null);
  const [refFilter, setRefFilter] = useState("");
  const [unresolvedOnly, setUnresolvedOnly] = useState(false);
  const embedded = isEmbeddedInIde();

  useEffect(() => {
    notifyIde({type: "development-image:ready"});
    const report = () => notifyIde({type: "development-image:height", height: document.documentElement.scrollHeight});
    const observer = new ResizeObserver(() => requestAnimationFrame(report));
    observer.observe(document.body); report();
    return () => observer.disconnect();
  }, []);

  function choose(id: string) {
    if (!validReviewId(id)) return;
    setSelection(id); setSlotNo(null); setNsIndex(0);
    const url = new URL(location.href); url.searchParams.set("view", "review"); url.searchParams.set("review", id);
    history.replaceState(null, "", url);
    notifyIde({type: "development-image:review", review: id});
  }
  function close() {
    if (embedded) notifyIde({type: "development-image:review-close"});
    else location.assign(location.pathname);
  }

  const review = state.phase === "ready" ? state.review : null;
  const ns = review?.namespaces[nsIndex];
  const slots = useMemo(() => {
    const q = slotFilter.trim().toLowerCase();
    return (ns?.slots ?? []).filter(s => !q || [String(s.slot), s.name, s.kind, s.policy, s.lump?.filename ?? "", s.binding?.status ?? ""].some(v => v.toLowerCase().includes(q)));
  }, [ns, slotFilter]);
  const refs = useMemo(() => {
    const q = refFilter.trim().toLowerCase();
    return (review?.namespaces ?? []).flatMap(n => n.slots.flatMap(s => (s.binding?.rows ?? []).map(r => ({n, s, r}))))
      .filter(({n, s, r}) => (!unresolvedOnly || r.newGT == null) &&
        (!q || [n.name, s.name, r.name, r.permissions, r.status, String(r.targetSlot ?? "null")].some(v => v.toLowerCase().includes(q))));
  }, [review, refFilter, unresolvedOnly]);

  function exportJson() {
    if (!review) return;
    const blob = new Blob([JSON.stringify(review, null, 2)], {type: "application/json"});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `private-build-review-${review.id}.json`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const slot = ns?.slots.find(s => s.slot === slotNo);
  const st = review?.status;

  return <main className="kiss-workbench pbr">
    <header className="pbr-top">
      <div>
        <span className="pbr-kicker">READ-ONLY · RETAINED PRIVATE BUILD EVIDENCE</span>
        <h1>Private build review</h1>
      </div>
      <div className="pbr-actions">
        <select aria-label="Retained review" value={review?.id ?? selection} onChange={e => choose(e.target.value)} disabled={!state.entries.length}>
          {selection === "latest" && !review && <option value="latest">latest</option>}
          {state.entries.map(e => <option key={e.id} value={e.id}>{e.label} · {e.createdAt} · {e.genesisCompatible ? "Genesis-compatible" : "not Genesis"}</option>)}
        </select>
        <button onClick={() => setReload(r => r + 1)}>Re-read</button>
        <button onClick={exportJson} disabled={!review}>Export JSON</button>
        <button className="kiss-primary" onClick={close}>{embedded ? "Close review" : "Back to Development Image"}</button>
      </div>
    </header>

    {state.phase === "loading" && <div className="pbr-skeleton" role="status" aria-label="Reading retained review"><i /><i /><i /></div>}
    {state.phase === "error" && <p className="kiss-api-error" role="alert">{state.error} Nothing was prepared, installed or sent. <button onClick={() => setReload(r => r + 1)}>Retry</button></p>}
    {state.phase === "empty" && <div className="pbr-empty"><strong>No retained private builds.</strong><p>The server has no review records. Reviews are produced by the backend build process; this view cannot create one.</p></div>}

    {review && st && <>
      {review.compilations.some(c => c.origin === "latest-source-current-compiler") && <p className="kiss-api-error" role="note">
        Historical recompiled-source review — not a build from the selected saved binaries.
        Current builds use exact saved LUMP selections; this retained record has not been rebuilt.
      </p>}
      <section className={"pbr-verdict " + (st.genesisCompatible && st.v2BuildStatus === "validated" ? "is-ok" : "is-bad")} aria-label="Status">
        <div className="pbr-verdict-main">
          <span className="pbr-kicker">{st.phase}</span>
          <h2>{st.genesisCompatible ? "Genesis-compatible artifact" : "NOT a Genesis V2 candidate"} · V2 build {st.v2BuildStatus}</h2>
          <p>{st.summary}</p>
          {review.artifact.genesisError && <p className="pbr-error"><b>Genesis error:</b> {review.artifact.genesisError}</p>}
          <p className="pbr-muted">{review.label} · {review.id} · created {review.createdAt}. Evidence record only; it is never used as a prepared image.</p>
        </div>
        <div className="pbr-claims">
          <div className="pbr-claim"><span>image prepared</span><b>{String(st.imagePrepared)}</b><small>{st.imagePrepared ? "build output exists" : "no image"}</small></div>
          <Claim label="installed" value={st.installed} />
          <Claim label="started" value={st.started} />
          <Claim label="physical execution verified" value={st.physicalExecutionVerified} />
        </div>
      </section>

      <nav className="pbr-tabs" role="tablist">
        {([["overview", "Overview"], ["namespaces", "Namespaces & slots"], ["references", `References (${review.bindingSummary.unresolvedReferences} unresolved)`],
          ["threads", `Threads (${review.threads.length})`], ["compilations", `Build inputs (${review.compilations.length})`],
          ["image", `Image words (${review.imageWords.length})`], ["evidence", "Raw evidence"]] as Array<[Tab, string]>).map(([k, l]) =>
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "is-active" : undefined} onClick={() => setTab(k)}>{l}</button>)}
      </nav>

      {tab === "overview" && <div className="pbr-grid">
        <article className="pbr-card"><h3>Artifact</h3><Dl rows={[
          ["SHA-256", <Hash value={review.artifact.sha256} />], ["size", `${review.artifact.sizeBytes} bytes (${review.artifact.sizeBytes / 4} words)`],
          ["format", review.artifact.imageFormat], ["byte order", review.artifact.byteOrder],
          ["header words", <span className="pbr-mono">{review.artifact.headerWords.map(w => hex(w)).join(" ")}</span>],
          ["expected Genesis tag", hex(review.artifact.expectedGenesisHeaderTag)],
          ["actual format tag (word 1)", <span className={review.artifact.headerWords[1] === review.artifact.expectedGenesisHeaderTag ? "" : "pbr-error"}>{hex(review.artifact.headerWords[1])}</span>],
        ]} /></article>
        <article className="pbr-card"><h3>Preservation</h3><Dl rows={[
          ["saved inputs at preparation", <Flag ok={review.preservation.savedInputsUnchanged} yes="unchanged" no="CHANGED" />],
          ["live hierarchy at preparation", <Flag ok={review.preservation.liveHierarchyUnchanged} yes="unchanged" no="CHANGED" />],
        ]} /><h3>Binding summary</h3><Dl rows={[
          ["references", `${review.bindingSummary.boundReferences} bound / ${review.bindingSummary.unresolvedReferences} unresolved / ${review.bindingSummary.totalReferences} total`],
          ["LUMPs", `${review.bindingSummary.boundLumps} bound / ${review.bindingSummary.unresolvedLumps} unresolved`],
        ]} /></article>
        <article className="pbr-card pbr-span"><h3>Checks</h3><table className="pbr-table"><thead><tr><th>state</th><th>check</th><th>detail</th></tr></thead>
          <tbody>{review.checks.map((c, i) => <tr key={i}><td><span className={"pbr-state pbr-" + c.state}>{c.state}</span></td><td>{c.name}</td><td className="pbr-wrap">{c.detail}</td></tr>)}</tbody></table>
          {!review.checks.length && <p className="pbr-muted">No checks recorded.</p>}</article>
        <article className="pbr-card pbr-span"><h3>Warnings ({review.warnings.length})</h3>
          {review.warnings.length ? <ul className="pbr-warn">{review.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul> : <p className="pbr-muted">None recorded.</p>}</article>
      </div>}

      {tab === "namespaces" && <div>
        <div className="pbr-ns-tabs">{review.namespaces.map((n, i) => <button key={n.index} className={i === nsIndex ? "is-active" : undefined} onClick={() => {setNsIndex(i); setSlotNo(null);}}>{n.index} · {n.name}</button>)}</div>
        {ns ? <>
          <article className="pbr-card"><Dl rows={[
            ["identity", `${ns.identity.profile} / ${ns.identity.designId || "Original"}`], ["fingerprint", <Hash value={ns.fingerprint} />],
            ["source design SHA-256", <Hash value={ns.sourceDesignSha256} />],
            ["base word", `${ns.baseWord} (${hex(ns.baseWord * 4)} bytes)`], ["capacity", `${ns.capacityWords} words`],
            ["table", `${ns.tableWords} words · ${ns.slotCount} slots`],
          ]} /></article>
          <div className="pbr-split">
            <div className="pbr-card">
              <input className="pbr-search" placeholder="Filter slots: number, name, kind, file, status" value={slotFilter} onChange={e => setSlotFilter(e.target.value)} />
              <div className="pbr-scroll pbr-tall"><table className="pbr-table"><thead><tr><th>slot</th><th>name</th><th>kind</th><th>location</th><th>limit</th><th>binding</th></tr></thead>
                <tbody>{slots.map(s => <tr key={s.slot} className={(s.slot === slotNo ? "kiss-active " : "") + (s.binding?.rows.some(r => r.newGT == null) ? "pbr-unresolved" : "")}>
                  <td>{s.slot}</td><td><button className="kiss-slot-button" onClick={() => setSlotNo(s.slot)}>{s.name}</button>{s.boot && <span className="kiss-tag">boot</span>}</td>
                  <td>{s.kind}</td><td className="pbr-mono">{hex(s.descriptor.location)} {s.descriptor.locationUnit}</td>
                  <td>{s.descriptor.limitWords}w</td><td>{s.binding?.status ?? "none"}</td></tr>)}</tbody></table>
                {!slots.length && <p className="pbr-muted">No slots match.</p>}</div>
            </div>
            {slot ? <SlotDetail slot={slot} ns={ns} /> : <div className="pbr-empty"><strong>Select a slot</strong><p>Raw descriptor, C-list rows, API, source and word comparisons appear here.</p></div>}
          </div>
        </> : <p className="pbr-muted">No namespaces in this record.</p>}
      </div>}

      {tab === "references" && <div className="pbr-card">
        <div className="pbr-words-bar">
          <input className="pbr-search" placeholder="Filter references: namespace, slot, row name, status, target" value={refFilter} onChange={e => setRefFilter(e.target.value)} />
          <label className="pbr-inline"><input type="checkbox" checked={unresolvedOnly} onChange={e => setUnresolvedOnly(e.target.checked)} /> unresolved NULL only</label>
          <span>{refs.length} rows</span>
        </div>
        <div className="pbr-scroll pbr-tall"><table className="pbr-table pbr-mono"><thead><tr><th>namespace</th><th>slot</th><th>row</th><th>name</th><th>perm</th><th>status</th><th>previous GT</th><th>new GT</th><th>target</th></tr></thead>
          <tbody>{refs.slice(0, 500).map(({n, s, r}) => <tr key={`${n.index}-${s.slot}-${r.index}`} className={r.newGT == null ? "pbr-unresolved" : undefined}>
            <td>{n.name}</td><td>{s.slot} {s.name}</td><td>{r.index}</td><td>{r.name}</td><td>{r.permissions}</td><td>{r.status}</td>
            <td>{hex(r.previousGT)}</td><td>{r.newGT == null ? <b className="pbr-null">NULL unresolved</b> : hex(r.newGT)}</td><td>{r.targetSlot ?? "NULL"}</td></tr>)}</tbody></table></div>
        {refs.length > 500 && <p className="pbr-muted">Showing 500 of {refs.length}; refine the filter.</p>}
      </div>}

      {tab === "threads" && <div className="pbr-grid">{review.threads.map((t, i) => <ThreadCard key={i} t={t} />)}
        {!review.threads.length && <p className="pbr-muted">No Threads recorded.</p>}</div>}

      {tab === "compilations" && <div className="pbr-card">{review.compilations.length
        ? review.compilations.map((c, i) => {
          const lump = c.kind === "lump";
          const origin = c.origin === "selected-saved-binary"
            ? `selected saved binary${c.revision == null ? "" : ` · revision ${c.revision}`}`
            : c.origin === "latest-source-current-compiler"
              ? `recompiled from saved source${c.revision == null ? "" : ` · source revision ${c.revision}`}`
              : String(c.origin ?? c.kind ?? "input");
          return <Json key={i} label={`${lump ? "LUMP" : String(c.kind ?? "input")} · NS[${c.slot ?? "?"}] ${c.name ?? ""} · ${origin}${typeof c.filename === "string" ? " · " + c.filename : ""}`} value={c} />;
        })
        : <p className="pbr-muted">No build inputs recorded.</p>}</div>}

      {tab === "image" && <div className="pbr-card"><Words title={`Image ${review.artifact.byteOrder}`} unit="byte" columns={[{label: "word", words: review.imageWords}]} /></div>}

      {tab === "evidence" && <div className="pbr-card"><Json label="evidence" value={review.evidence} /></div>}
    </>}
  </main>;
}
