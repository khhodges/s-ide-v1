import { useEffect, useState } from "react";
import { request } from "./image-api";
import { APP, BOOT, buildTarget, fraction, hex, PLANNING_BYTES, PLANNING_WORDS, REVIEW, targetRequirements } from "./target-build";
import type { EvidenceRow, Region, SizedRequirement } from "./target-build";

type Ev = {status: "loading"} | {status: "error"; message: string} | {status: "ready"; rows: EvidenceRow[] | null; note: string};
const NS_COLOR = {common: "#e9c46a", boot: "#7cc6d9", app: "#e59a7a"} as const;
const NS_TITLE = {common: "Common zone", boot: BOOT, app: APP} as const;

function useEvidence(tick: number): Ev {
  const [ev, setEv] = useState<Ev>({status: "loading"});
  useEffect(() => {
    const c = new AbortController();
    setEv({status: "loading"});
    const names = [...new Set(targetRequirements().flatMap(r => r.evidenceName ? [r.evidenceName] : []))];
    const query = new URLSearchParams(names.map(name => ["name", name]));
    request<{rows: EvidenceRow[]}>(`/api/development-image/lump-sizes?${query}`, {signal: c.signal})
      .then(i => { if (!c.signal.aborted) setEv({status: "ready", rows: i.rows, note: "Size evidence: latest verified LUMPs in the library, regardless of Namespace assignment. Size does not establish binding."}); })
      .catch(e => { if (!c.signal.aborted) setEv({status: "error", message: e.message}); });
    return () => c.abort();
  }, [tick]);
  return ev;
}

const words = (r: SizedRequirement) => r.residency === "external" ? "0 words (MMIO)" : r.words === null ? "size unresolved" : r.words === 0 ? "no body (view)" : `${r.words.toLocaleString()} words`;
const RES_TEXT = {resident: "resident", lazy: "lazy", baseline: "baseline, unreconciled", external: "external MMIO", view: "view, binding unresolved", support: "support view, storage unresolved"};

export default function TargetBuildPreview({hidden, onSavedLayout, onReturn, canReturn}: {hidden?: boolean; onSavedLayout: () => void; onReturn: () => void; canReturn: boolean}) {
  const [tick, setTick] = useState(0);
  const evidence = useEvidence(tick);
  const evBoot = evidence, evApp = evidence;
  const rows = (e: Ev) => e.status === "ready" ? e.rows : null;
  const model = buildTarget({boot: rows(evBoot), app: rows(evApp)});
  const [pick, setPick] = useState<string | null>(null);
  const picked = model.sized.find(r => r.id === pick);

  // Glass geometry: exact proportional heights, no minimum height.
  const H = 640, top = 24, gx = 70, gw = 110, labelX = 230;
  const y = (w: number) => top + H - fraction(w) * H;
  const placed = model.positioned;
  const labels: {r: Region; anchor: number; ly: number}[] = [];
  let lastLy = Infinity;
  for (const r of placed) {
    const anchor = y(r.start! + r.words! / 2);
    const ly = Math.min(anchor, lastLy - 34);
    labels.push({r, anchor, ly}); lastLy = ly;
  }
  const end = model.positionedEnd;

  const nsCard = (ns: "boot" | "app") => {
    const list = model.sized.filter(r => r.ns === ns);
    const ev = ns === "boot" ? evBoot : evApp;
    return <section className="tb-ns" style={{borderColor: NS_COLOR[ns]}} aria-label={`${NS_TITLE[ns]} requirements`}>
      <header><span className="kiss-step" style={{color: NS_COLOR[ns]}}>{ns === "boot" ? "NAMESPACE A · ABOVE" : "NAMESPACE B · BELOW"}</span>
        <h3>{NS_TITLE[ns]}</h3>
        <span className="tb-flag">{ns === "boot" ? `${REVIEW.approvedTarget.bootSlotCount}-slot table · ${model.sized.find(r => r.id === "boot:table")!.words} words` : "Table slot count UNKNOWN"}</span>
      </header>
      <p className="tb-ev">{ev.status === "loading" ? "Reading saved size evidence (read-only)..." : ev.status === "error"
        ? <>Size evidence failed: {ev.message} <button type="button" onClick={() => setTick(t => t + 1)}>Retry read-only</button></> : ev.note}</p>
      {ns === "app" && <p className="tb-ev"><b>Service membership incomplete:</b> only tracked requirements are listed; this is not a full application inventory. Thread membership below is the saved baseline to reconcile, not verified target membership. Saved 64-slot count is not reused.</p>}
      <table><thead><tr><th>Requirement</th><th>Residency</th><th>Size</th><th>Planning offset</th></tr></thead><tbody>
        {list.map(r => { const reg = model.regions.find(g => g.id === r.id);
          return <tr key={r.id} className={pick === r.id ? "tb-sel" : undefined} onClick={() => setPick(r.id)}>
            <td><button type="button" className="tb-link" onClick={() => setPick(r.id)}>{r.name}</button>{r.slot != null && <span className="tb-slot">slot {r.slot}</span>}</td>
            <td>{RES_TEXT[r.residency]}</td>
            <td className={r.words === null ? "tb-unk" : undefined}>{words(r)}</td>
            <td>{reg ? reg.start === null ? `order ${reg.order + 1} · address unresolved` : `${hex(reg.start)}-${hex(reg.start + reg.words! - 1)} (planned)` : r.residency === "support" ? "storage unresolved" : "not in RAM"}</td>
          </tr>; })}
      </tbody></table>
    </section>;
  };

  return <main className="kiss-workbench tb" hidden={hidden}>
    <header className="kiss-top kiss-top-embedded">
      <p className="kiss-preview">Target build preview — approved planning requirements. Read-only: nothing is bound, built, saved, loaded or sent.</p>
    </header>
    <div className="kiss-heading tb-actions">
      <div><span className="kiss-step">NEXT BITSTREAM · TARGET</span><h2 className="tb-title">Two Namespaces, one 128 KiB planning glass</h2></div>
      <div className="tb-btns">
        <button type="button" onClick={() => setTick(t => t + 1)} disabled={evidence.status === "loading"}>Refresh LUMP sizes</button>
        <button type="button" onClick={onSavedLayout}>Saved-layout inspection</button>
        <button type="button" className="kiss-primary" disabled={!canReturn} onClick={onReturn}>Switch → Namespace Designer</button>
      </div>
    </div>
    <p className="kiss-api-error tb-status" role="status">Status: NOT BOUND · NOT BUILD-READY. {REVIEW.status}; {model.unresolved.length} allocations without a resolved address, {model.sized.filter(r => r.words === null).length} unknown sizes.</p>

    <div className="tb-grid">
      <div className="tb-stack">{nsCard("boot")}{nsCard("app")}
        <section className="tb-ns" style={{borderColor: NS_COLOR.common}}>
          <header><span className="kiss-step">OUTSIDE RESIDENT RAM</span><h3>Lazy, hardware and views</h3></header>
          <p className="tb-ev">Lazy executables load on demand and are not placed. Read-only peer views and private support views are table entries, not extra bodies. Not target executables: old Mint, MintCleaner, PkVerify. No passkeys.</p>
          <p className="tb-ev">Boot support-view allowance: {REVIEW.bootSupportViewPlanningAllowance.provisionalAccountedEntries} of {REVIEW.bootSlotBudgetLowerBound.targetEntries} entries provisionally accounted; {REVIEW.bootSupportViewPlanningAllowance.uncommittedContingencyEntries} contingency entries are not declared free.</p>
        </section>
        <section className="tb-ns tb-unres" aria-label="Unresolved requirements">
          <header><span className="kiss-step">TRACKED · UNRESOLVED</span><h3>Open requirements ({REVIEW.unresolved.length})</h3></header>
          <ul>{REVIEW.unresolved.map(u => <li key={u}>{u}</li>)}</ul>
          <ul>{REVIEW.bootSupportViewPlanningAllowance.remainingReconciliation.map(u => <li key={u}>{u}</li>)}</ul>
        </section>
      </div>

      <section className="tb-glass" aria-label="Planning memory glass">
        <p className="kiss-water-intro">Fixed scale: {PLANNING_WORDS.toLocaleString()} words ({PLANNING_BYTES / 1024} KiB). This is the planning target, not measured device capacity. Height = words / 32,768 exactly; no minimum height. Offsets are packed planning positions, not physical bindings; alignment still needs qualification.</p>
        <svg viewBox={`0 0 520 ${H + 60}`} role="group" aria-label="Fixed 32768-word planning glass">
          <defs><pattern id="tb-hatch" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="#ee9b70" strokeOpacity=".45" strokeWidth="3" /></pattern></defs>
          <rect x={gx} y={top} width={gw} height={H} fill="#b9eee2" fillOpacity=".04" stroke="#b9eee2" strokeOpacity=".8" strokeWidth="2" />
          {[0, 8192, 16384, 24576, 32768].map(w => <g key={w}>
            <line x1={gx - 8} x2={gx} y1={y(w)} y2={y(w)} stroke="#b9eee2" />
            <text x={gx - 12} y={y(w) + 4} textAnchor="end" className="tb-tick">{w.toLocaleString()}</text></g>)}
          {model.unresolved.length > 0 && end < PLANNING_WORDS &&
            <rect x={gx} y={top} width={gw} height={y(end) - top} fill="url(#tb-hatch)" aria-label="Unresolved extent, not free" />}
          {model.unresolved.length > 0 && <text x={gx + gw / 2} y={top + H * 0.35} textAnchor="middle" className="tb-glass-note">
            <tspan x={gx + gw / 2}>UNRESOLVED</tspan><tspan x={gx + gw / 2} dy="18">not free</tspan></text>}
          {placed.map(r => <rect key={r.id} x={gx} y={y(r.start! + r.words!)} width={gw} height={fraction(r.words!) * H}
            fill={NS_COLOR[r.ns]} opacity={pick && pick !== r.id ? .7 : 1} onClick={() => setPick(r.id)} style={{cursor: "pointer"}}>
            <title>{`${r.name}: ${r.words} words, ${(fraction(r.words!) * 100).toFixed(3)}% of planning scale`}</title></rect>)}
          {labels.map(({r, anchor, ly}) => <g key={r.id} onClick={() => setPick(r.id)} style={{cursor: "pointer"}}>
            <polyline points={`${gx + gw},${anchor} ${labelX - 14},${ly} ${labelX - 4},${ly}`} fill="none" stroke={NS_COLOR[r.ns]} />
            <text x={labelX} y={ly - 2} className="tb-label">{r.name}</text>
            <text x={labelX} y={ly + 13} className="tb-sub">{hex(r.start!)} · {r.words!.toLocaleString()} w · {(fraction(r.words!) * 100).toFixed(3)}%</text>
          </g>)}
          <text x={gx} y={H + top + 26} className="tb-sub">word 0 · positioned {end.toLocaleString()} words · remainder not assessed</text>
        </svg>
        <div className="tb-order" aria-label="Logical required order">
          <span className="kiss-step">LOGICAL REQUIRED ORDER (not physical addresses)</span>
          <ol>{model.regions.map(r => <li key={r.id} style={{borderLeftColor: NS_COLOR[r.ns]}}>
            <button type="button" className="tb-link" onClick={() => setPick(r.id)}>{NS_TITLE[r.ns]} · {r.name}</button>
            <span>{r.start === null ? `${words(r)} · address unresolved${r.residency === "baseline" ? " (baseline)" : ""}` : `${hex(r.start)} · ${words(r)}`}</span>
          </li>)}</ol>
        </div>
        <aside className="kiss-device-card">
          {picked ? <><span className="kiss-device-kicker">{NS_TITLE[picked.ns]} · {RES_TEXT[picked.residency]}{picked.shared ? " · SHARED" : ""}</span>
            <strong style={{color: NS_COLOR[picked.ns]}}>{picked.name}</strong>
            <span className="kiss-device-type">{picked.note}</span>
            <span className="kiss-device-type">Size: {words(picked)} ({picked.sizeSource}{picked.sizeIssue ? ` — ${picked.sizeIssue}` : ""}).</span></>
            : <span className="kiss-device-type">Select a requirement or glass block for its tracked source and evidence.</span>}
        </aside>
      </section>
    </div>
  </main>;
}
