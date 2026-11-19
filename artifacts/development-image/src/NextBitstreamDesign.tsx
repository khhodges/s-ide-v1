import { Fragment, useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { request } from "./image-api";
import type { CatalogEntry } from "./image-api";
import { latestChoices } from "./latest-image";
import { parseWords, REGION_LABELS } from "./next-bitstream";
import type { DraftInputs } from "./next-bitstream";
import NamespacePicker from "./NamespacePicker";
import { readPlanningDraft, rememberPlanningDraft } from "./next-bitstream-draft";
import { associate, glassKeyFor, lumpMembers } from "./nb-association";
import type { LumpPick, Side } from "./nb-association";
import { hexWord } from "./nb-geometry";
import { planCoResidency } from "./nb-plan";
import type { PendingInput, PlanItem, Zone } from "./nb-plan";
import { useNamespaceInspection } from "./use-namespace-inspection";
import NbNamespaceTabs, { SIDE_COLORS } from "./NbNamespaceTabs";
import NbPlanGlass from "./NbPlanGlass";
import NbPlanInventory from "./NbPlanInventory";
import PlanningInfo from "./PlanningInfo";
import { BUILD_ZONES, ZONE_TITLES, zoneGlassItems } from "./nb-zone-view";

const ZONE_COLORS: Record<Zone, string> = {namespaceA: SIDE_COLORS.A, namespaceB: SIDE_COLORS.B, lumpZone: "#e9c46a"};
const EMPTY: DraftInputs = {total: "", namespaceA: "", namespaceB: "", lumpZone: ""};
const STATUS_TEXT = {
  incomplete: "Incomplete — selected input not loaded",
  empty: "No resident entries", unresolved: "Unresolved — no fit claim", overflow: "Invalid — address overflow",
  insufficient: "Known allocations exceed total", "required-only": "Known allocation span", fits: "Known allocations fit (arithmetic)",
};

type Props = {returnKey: string; hidden?: boolean; onReturned?: () => void; onPreview?: () => void};

export default function NextBitstreamDesign({returnKey, hidden, onReturned, onPreview}: Props) {
  const [entries, setEntries] = useState<CatalogEntry[]>([]);
  const [catalogError, setCatalogError] = useState("");
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogRefresh, setCatalogRefresh] = useState(0);
  const [initialDraft] = useState(readPlanningDraft);
  const [refA, setRefA] = useState(initialDraft.refA);
  const [refB, setRefB] = useState(initialDraft.refB);
  const [draft, setDraft] = useState<DraftInputs>(initialDraft.draft);
  useEffect(() => { rememberPlanningDraft({refA, refB, draft}); }, [refA, refB, draft]);
  const [error, setError] = useState("");
  const [pick, setPick] = useState<LumpPick | null>(null);
  const [selectedZone, setSelectedZone] = useState<Zone | null>(null);
  useEffect(() => { setSelectedZone(null); setPick(null); }, [refA, refB]);
  useEffect(() => { if (!hidden) { setSelectedZone(null); setPick(null); } }, [hidden]);
  const inspA = useNamespaceInspection(refA, entries, {planning: true, catalogLoading});
  const inspB = useNamespaceInspection(refB, entries, {planning: true, catalogLoading});
  useEffect(() => { setPick(prev => prev?.side === "A" ? null : prev); }, [refA]);
  useEffect(() => { setPick(prev => prev?.side === "B" ? null : prev); }, [refB]);

  useEffect(() => {
    const controller = new AbortController();
    setCatalogLoading(true); setCatalogError("");
    request<{entries: CatalogEntry[]}>("/api/development-image/catalog", {signal: controller.signal})
      .then(result => {
        const named = result.entries.map(entry => ({...entry, name: NamespaceSelection.name(entry.id, entry.name)}));
        setEntries(latestChoices(named).filter(entry => entry.selection_key));
      })
      .catch(cause => { if (!controller.signal.aborted) setCatalogError(cause.message); })
      .finally(() => { if (!controller.signal.aborted) setCatalogLoading(false); });
    return () => controller.abort();
  }, [catalogRefresh]);

  // Saved inspections are read-only inputs; the plan works on its own copies.
  const ready = (st: typeof inspA.state) => st.status === "ready" ? st.inspection : null;
  const inA = ready(inspA.state), inB = ready(inspB.state);
  const rowsA = inA ? (inA.layoutRows ?? inA.rows) : [], rowsB = inB ? (inB.layoutRows ?? inB.rows) : [];
  const members = {A: lumpMembers("A", rowsA), B: lumpMembers("B", rowsB)};
  const lumpItems = associate(members.A, members.B);
  const glassKey = glassKeyFor(lumpItems, pick);
  const relation = lumpItems.find(item => item.key === glassKey);

  const parsedTotal = parseWords(draft.total);
  const totalError = typeof parsedTotal === "string" ? `Proposed total memory ${parsedTotal}.` : "";
  const total = typeof parsedTotal === "number" ? parsedTotal : null;
  const pending: PendingInput[] = ([["A", inspA.state], ["B", inspB.state]] as const).flatMap<PendingInput>(([side, st]) =>
    st.status === "loading" ? [{side, state: "loading" as const}] : st.status === "error" ? [{side, state: "error" as const, message: st.message}] : []);
  if (inA && inB && inA.planningManifestSha256 !== inB.planningManifestSha256)
    pending.push({side: "B", state: "error", message: "A and B were read from different library snapshots (planning manifest differs). Reload both."});
  const planningNote = inA?.planningNote ?? inB?.planningNote;
  const plan = planCoResidency([
    ...(inA ? [{side: "A" as Side, rows: rowsA, layoutSource: inA.layoutSource}] : []),
    ...(inB ? [{side: "B" as Side, rows: rowsB, layoutSource: inB.layoutSource}] : []),
  ], total, pending);
  const knownLazy = plan.notProvisioned.filter(item => !item.problem && item.plannedWords !== null);
  const lazyScale = knownLazy.reduce((n, i) => Math.max(n, i.plannedWords ?? 0, i.binaryWords ?? 0), 0);
  const placed = plan.items.filter(i => i.start !== null);
  const scale = Math.max(total ?? 0, plan.requiredWords ?? placed.reduce((n, i) => Math.max(n, i.start! + i.words!), 0));
  const scaleLabel = plan.status === "fits" ? `${scale.toLocaleString()}-word proposed total`
    : plan.status === "insufficient" ? `${scale.toLocaleString()}-word required span (exceeds proposed total)`
    : plan.status === "required-only" ? `${scale.toLocaleString()}-word known layout — not hardware capacity`
    : total ? `${scale.toLocaleString()}-word displayed span · unresolved layout; blank space is not proven free`
    : scale ? `${scale.toLocaleString()} words of known allocations` : "Nothing placed";

  const nameOf = (key: string) => entries.find(entry => entry.selection_key === key)?.name;
  const sameRef = refA && refA === refB;
  const isRelated = (item: PlanItem) => !!relation && relation.members.some(m => m.side === item.side && m.slot === item.slot);
  const colorFor = (item: PlanItem) => item.kind === "zone" ? ZONE_COLORS[item.zone] : SIDE_COLORS[item.side];
  const findItem = (p: LumpPick | null) => p ? [...plan.items, ...plan.external].find(i => i.side === p.side && i.slot === p.slot) : undefined;
  const picked = findItem(pick);
  const detailItems = relation && relation.members.length > 1
    ? relation.members.map(m => findItem({side: m.side, slot: m.slot})).filter((i): i is PlanItem => !!i)
    : picked ? [picked] : [];
  const toggleZone = (zone: Zone) => { setSelectedZone(current => current === zone ? null : zone); setPick(null); };
  const selectItem = (item: PlanItem) => {
    if (item.kind === "zone") { toggleZone(item.zone); return; }
    if (item.start !== null) setSelectedZone(item.zone);
    setPick({side: item.side, slot: item.slot});
  };
  const glassItems = zoneGlassItems(plan.items, selectedZone, {A: nameOf(refA), B: nameOf(refB)});
  const zoneMembers = selectedZone ? placed.filter(item => item.zone === selectedZone) : [];
  const inventory = [...plan.items, ...plan.external]
    .filter(item => !selectedZone || item.zone === selectedZone)
    .sort((a, b) => a.side.localeCompare(b.side) || a.slot - b.slot);
  const offGlass = [...plan.items.filter(i => i.start === null)];
  const zoneLabel = (zone: Zone) => zone === "lumpZone" ? "LL LUMPs — known runtime space" :
    `${zone === "namespaceA" ? "A" : "B"}: ${nameOf(zone === "namespaceA" ? refA : refB) ?? REGION_LABELS[zone]} — table + Threads + resident LUMPs`;

  async function switchToDesigner() {
    try {
      const host = window.parent as Window & {DevelopmentImageView?: {openDesigner(key: string): Promise<void>}};
      if (!returnKey || host === window || !host.DevelopmentImageView?.openDesigner)
        throw Error("Select a saved Namespace in Image Development inside the IDE to return to its designer.");
      await host.DevelopmentImageView.openDesigner(returnKey);
      setError("");
      onReturned?.();
    } catch (cause) { setError(cause instanceof Error ? cause.message : String(cause)); }
  }

  const glassHeight = 420, glassTop = 42, glassBottom = glassTop + glassHeight;
  const shape = `M60 ${glassTop} H180 V${glassBottom} H60 Z`;
  const bad = plan.status === "incomplete" || plan.status === "unresolved" || plan.status === "overflow" || plan.status === "insufficient" || !!totalError;

  return (
    <main className="kiss-workbench" style={{minHeight: 0}} hidden={hidden}>
      <div className="kiss-heading nb-design-toolbar">
        <div className="kiss-heading-controls nb-heading-controls">
          <div className="kiss-selector kiss-heading-selector">
            <label htmlFor="nb-ref-a">A</label>
            <NamespacePicker id="nb-ref-a" label="Namespace A" value={refA} onChange={setRefA}
              loading={catalogLoading} options={entries.map(entry => ({value: entry.selection_key!, label: entry.name}))} />
          </div>
          <div className="kiss-selector kiss-heading-selector">
            <label htmlFor="nb-ref-b">B</label>
            <NamespacePicker id="nb-ref-b" label="Namespace B" value={refB} onChange={setRefB}
              loading={catalogLoading} options={entries.map(entry => ({value: entry.selection_key!, label: entry.name}))} />
          </div>
        </div>
        <button type="button" className="kiss-primary" onClick={() => void switchToDesigner()} disabled={!returnKey}
          aria-label="Switch to Namespace Designer" title="Return to the shared Namespace designer; this draft stays here">Switch → Namespace Designer</button>
        <button type="button" onClick={onPreview}>Fixed target preview</button>
      </div>
      {error && <p className="kiss-api-error" role="alert">{error} No saved data was changed.</p>}
      {catalogError && <p className="kiss-api-error" role="alert">{catalogError} References are read-only. <button type="button" onClick={() => setCatalogRefresh(v => v + 1)}>Retry catalog</button></p>}
      {catalogLoading && <p className="kiss-api-message" role="status">Reading saved Namespace references…</p>}
      {pending.length > 0 && <div className="nb-check" role="status" aria-label="Selected input status">
        {pending.map(p => <p key={p.side} className={p.state === "error" ? "nb-error" : undefined}>
          Namespace {p.side}: {p.state === "loading" ? "reading latest verified LUMP sizes (read-only)…" : `${p.message} Not treated as zero; no fit is claimed.`}
          {p.state === "error" && <> <button type="button" onClick={() => (p.side === "A" ? inspA : inspB).retry()}>Retry {p.side}</button></>}
        </p>)}
      </div>}
      {sameRef && <p className="kiss-api-message" role="status">Namespace A and B reference the same saved Namespace. They are planned as two separate resident copies with disjoint memory.</p>}

      <div className="kiss-layout kiss-layout-single">
        <section className="kiss-panel" aria-labelledby="nb-title">
          <div className="kiss-slot-visual-row">
            <div className="kiss-slot-column">
              <div className="kiss-panel-head"><h2 id="nb-title"><span className="kiss-step">01</span>Co-resident memory plan</h2>
                <PlanningInfo title="Memory planning">
                  <p>Two-Namespace planning only — nothing is bound, built, saved, or sent.</p>
                  <p>Planning sizes come from the latest verified <b>saved</b> compilation of each LUMP (read-only), not fresh compiler output. Compilation and binding may change the final layout.{planningNote ? ` ${planningNote}` : ""}</p>
                  <p>Zones sum only known allocations from the latest verified saved compilations. Unknown or unfinished entries do not reserve space or stop placement. Peer references point to existing tables, not extra copies. These totals describe the known layout, not a complete executable image. Only the proposed total is yours to set (decimal or 0x hex words).</p>
                </PlanningInfo>
                <span className="kiss-status">Unapproved draft</span></div>
              <div className="kiss-table-scroll" role="region" aria-label="Planned zones">
                <table>
                  <thead><tr><th scope="col">Zone</th><th scope="col">Contents</th><th scope="col">Words</th><th scope="col">Proposed start</th></tr></thead>
                  <tbody>
                    <tr>
                      <td>ALL</td><td className="kiss-kind">Proposed total memory</td>
                      <td><input className="nb-input" aria-label="Proposed total memory in words" placeholder="unspecified" value={draft.total} onChange={e => setDraft(prev => ({...prev, total: e.target.value}))} /></td>
                      <td className="kiss-kind">0x00000000</td>
                    </tr>
                    {BUILD_ZONES.map((zone, i) => {
                      const first = plan.items.find(item => item.zone === zone && item.start !== null);
                      return <tr key={zone} className="nb-zone-row" tabIndex={0}
                        aria-label={`Select ${ZONE_TITLES[zone]} zone`} aria-selected={selectedZone === zone}
                        onClick={() => toggleZone(zone)} onKeyDown={event => {
                          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); toggleZone(zone); }
                        }}>
                        <td>{String(i + 1).padStart(2, "0")}</td>
                        <td><span className="kiss-slot-color" style={{"--kiss-lump-color": ZONE_COLORS[zone]} as CSSProperties} aria-hidden="true" />{zoneLabel(zone)}<span className="kiss-tag">derived</span></td>
                        <td className="kiss-kind">{pending.some(p => zone === "lumpZone" || zone === (p.side === "A" ? "namespaceA" : "namespaceB")) ? "Not loaded" : plan.zoneWords[zone] === null ? "Missing artifact — see details" : plan.zoneWords[zone]!.toLocaleString()}</td>
                        <td className="kiss-kind">{first?.start == null ? "—" : hexWord(first.start)}</td>
                      </tr>;
                    })}
                  </tbody>
                </table>
              </div>
              <section className="nb-zone-details" aria-label="Zone details">
                <strong>{selectedZone ? ZONE_TITLES[selectedZone] : "Known bitstream layout"}</strong>
                {selectedZone ? <>
                  <button type="button" onClick={() => { setSelectedZone(null); setPick(null); }}>Show all zones</button>
                  <p>{plan.zoneWords[selectedZone]?.toLocaleString() ?? "Not loaded"} known words · {zoneMembers.length} allocations · addresses in build order.</p>
                </> : <p>{plan.requiredWords?.toLocaleString() ?? "Not loaded"} known words.
                  Build order: A table, Threads and resident LUMPs → B table, Threads and resident LUMPs → LL LUMPs.
                  The three glass sections use that order from word 0 upward, on one proportional scale.
                  Select a zone to see each of its allocations.</p>}
                <p>Zone 3 reserves known LL runtime space; these LUMPs are not loaded at startup.</p>
                <p>{inventory.length} known slots · {inventory.filter(i => i.lazy).length} lazy entries · {inventory.filter(i => i.problem && i.kind !== "namespace-reference").length} unresolved rows. Unknown sizes are excluded from allocated totals.</p>
                <NbPlanInventory items={inventory} onSelect={selectItem} />
              </section>
              <div className="nb-check" aria-live="polite">
                {totalError && <p className="nb-error">{totalError}</p>}
                {plan.messages.map(msg => <p key={msg} className={bad ? "nb-error" : undefined}>{msg}</p>)}
                <dl>
                  <dt>Plan status</dt><dd>{STATUS_TEXT[plan.status]}</dd>
                  <dt>Known layout size</dt><dd>{plan.requiredWords === null ? "Unresolved" : `${plan.requiredWords.toLocaleString()} words`}</dd>
                  <dt>Proposed total</dt><dd>{total === null ? "Unspecified" : `${total.toLocaleString()} words`}</dd>
                  <dt>Unallocated</dt><dd>{plan.status === "fits" ? `${(total! - plan.requiredWords!).toLocaleString()} words (arithmetic only)` : "Not assessed"}</dd>
                  <dt>Known resident</dt><dd>{plan.knownResidentWords.toLocaleString()} words with established sizes</dd>
                  <dt>LL zone</dt><dd>{plan.lazyWords.toLocaleString()} runtime words reserved (not startup resident)</dd>
                  <dt>App RAM target</dt><dd>{plan.appTargetWords.toLocaleString()} words / 128 KiB provisional — {plan.targetStatus === "fits" ? "required span fits" : plan.targetStatus === "exceeds" ? "required span exceeds" : "not assessed"}</dd>
                  <dt>Staging</dt><dd>{plan.stagingWords.toLocaleString()} words / 16 KiB reviewed reservation, outside application RAM</dd>
                  <dt>External MMIO</dt><dd>{plan.external.length} (outside RAM plan)</dd>
                </dl>
                <div className="kiss-dialog-actions" style={{justifyContent: "flex-start", marginTop: 8}}>
                  <button type="button" onClick={() => { inspA.retry(); inspB.retry(); setCatalogRefresh(v => v + 1); }}>Refresh sizes</button>
                  <button type="button" onClick={() => setDraft(EMPTY)}>Clear total</button>
                </div>
              </div>
              <div className="kiss-panel-head nb-alt-head"><h2><span className="kiss-step">02</span>Co-resident Namespaces</h2><span className="kiss-status">Read-only saved LUMPs</span></div>
              <NbNamespaceTabs
                names={{A: refA ? nameOf(refA) ?? "" : "", B: refB ? nameOf(refB) ?? "" : ""}}
                states={{A: inspA.state, B: inspB.state}} onRetry={side => (side === "A" ? inspA : inspB).retry()}
                members={members} items={lumpItems} pick={pick} glassKey={glassKey} onPick={next => {
                  const item = findItem(next);
                  if (item) selectItem(item); else setPick(next);
                }} />
            </div>

            <section className="kiss-water-map" aria-labelledby="nb-glass-title">
              <div className="kiss-water-heading">
                <div><span className="kiss-step">PROPOSED CO-RESIDENT LAYOUT</span><h4 id="nb-glass-title">Next bitstream memory glass</h4></div>
                <PlanningInfo title="Memory glass">
                  <p>A and B stay resident together and run sequentially with no memory replacement, so every Namespace table, Thread and LUMP copy has its own non-overlapping proposed range, sized from its saved allocation. Proposed addresses only — executables are not rebound or relocated, and no image is generated.</p>
                  <p>Exact memory scale: block height = planned words ÷ displayed words × glass height. A and B include their startup resident LUMPs. Zone 3 is known LL runtime space, not startup-loaded content. Unknown sizes stay off-glass.</p>
                </PlanningInfo>
                <span className="kiss-water-caveat">{placed.length} known allocations</span>
              </div>
              <div className="nb-legend" aria-label="Legend">
                <span><i style={{background: SIDE_COLORS.A}} />A</span><span><i style={{background: SIDE_COLORS.B}} />B</span><span><i style={{background: ZONE_COLORS.lumpZone}} />LL LUMPs</span>
              </div>
              <div className="kiss-glass-layout">
                <div className="kiss-glass-figure">
                  <div className="kiss-glass-capacity">{scaleLabel}</div>
                  <svg className="kiss-water-svg" viewBox="0 0 240 500" role="group" aria-label={`Proposed co-resident layout, ${scaleLabel}`}>
                    <defs>
                      <linearGradient id="nb-empty-glass" x1="0" x2="1">
                        <stop offset="0" stopColor="#b9eee2" stopOpacity=".13" />
                        <stop offset=".16" stopColor="#b9eee2" stopOpacity=".035" />
                        <stop offset=".84" stopColor="#b9eee2" stopOpacity=".035" />
                        <stop offset="1" stopColor="#b9eee2" stopOpacity=".13" />
                      </linearGradient>
                      <clipPath id="nb-location-clip"><path d={shape} /></clipPath>
                    </defs>
                    <path d={shape} fill="url(#nb-empty-glass)" stroke={bad ? "#ee9b70" : "#b9eee2"} strokeOpacity=".84" strokeWidth="2" />
                    {scale > 0 && <g clipPath="url(#nb-location-clip)">
                      <NbPlanGlass items={glassItems} scaleWords={scale} capacityWords={plan.status === "insufficient" ? total : null}
                        freeStart={plan.status === "fits" ? plan.requiredWords : null}
                        top={glassTop} height={glassHeight} colorFor={colorFor} pick={pick} related={isRelated} onSelect={selectItem} />
                    </g>}
                    {scale > 0 && [0, .25, .5, .75, 1].map((fraction, index) => {
                      const y = glassTop + fraction * glassHeight;
                      return <g key={index}>
                        <line x1="38" x2={index === 0 || index === 4 ? 61 : 70} y1={y} y2={y} stroke="#b9eee2" strokeOpacity=".7" />
                        <text x="32" y={y + 4} textAnchor="end" className="kiss-glass-tick">{Math.round(scale * (1 - fraction)).toLocaleString()}</text>
                      </g>;
                    })}
                    {placed.length === 0 && <>
                      <text x="120" y="248" textAnchor="middle" className="kiss-glass-empty">{plan.status === "empty" ? "NO ENTRIES" : plan.status === "incomplete" ? "INCOMPLETE" : "UNRESOLVED"}</text>
                      <text x="120" y="269" textAnchor="middle" className="kiss-glass-empty-note">{plan.status === "incomplete" ? "Selected input not loaded" : refA || refB ? "First resident entry has no established size" : "Choose Namespace A or B"}</text>
                    </>}
                  </svg>
                  <div className="kiss-glass-zero">word 0 · {STATUS_TEXT[plan.status]}</div>
                  {(offGlass.length > 0 || plan.external.length > 0) &&
                    <ul className="nb-unplaced" aria-label="Entries not placed">
                      {[...offGlass, ...plan.external].map(item => <li key={`${item.side}:${item.slot}`}>
                        <button type="button" className="kiss-slot-button" aria-pressed={pick?.side === item.side && pick.slot === item.slot}
                          style={{"--kiss-lump-color": SIDE_COLORS[item.side]} as CSSProperties} onClick={() => selectItem(item)}>{item.side} · {item.name}</button>
                        <span>{item.kind === "mmio" ? "external MMIO"
                    : item.lazy ? (item.problem ? "LL · not resident" : `lazy — ${item.plannedWords!.toLocaleString()} runtime words, not resident`)
                    : item.problem ? "Reference / unfinished entry · not allocated" : `${item.words!.toLocaleString()} words known — address overflow`}</span>
                      </li>)}
                    </ul>}
                  {knownLazy.length > 0 && <div className="nb-lazy" aria-label="Lazy LUMP demand, not resident">
                    <span className="kiss-step">LAZY DEMAND · NOT RESIDENT</span>
                    <svg viewBox={`0 0 240 ${knownLazy.length * 14 + 4}`} className="kiss-water-svg" role="group" aria-label="Lazy runtime words compared to binary words">
                      {knownLazy.map((item, i) => {
                        const y = 2 + i * 14, full = 150;
                        const bw = lazyScale && item.binaryWords ? item.binaryWords / lazyScale * full : 0;
                        const rw = lazyScale && item.plannedWords && !item.problem ? item.plannedWords / lazyScale * full : 0;
                        return <g key={`${item.side}:${item.slot}`} role="button" tabIndex={0} onClick={() => selectItem(item)}
                          onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectItem(item); } }}
                          aria-label={`${item.side} ${item.name}: ${item.problem ?? `${item.plannedWords} runtime words`}`}>
                          <rect x="84" y={y} width={Math.max(bw, 0)} height="10" fill="none" stroke={SIDE_COLORS[item.side]} strokeDasharray="2 2" />
                          <rect x="84" y={y} width={rw} height="10" fill={SIDE_COLORS[item.side]} opacity=".7" />
                          <text x="80" y={y + 8} textAnchor="end" className="kiss-glass-tick">{item.side} {item.name.slice(0, 12)}</text>
                          {item.problem && <text x="86" y={y + 8} className="kiss-glass-tick" style={{fill: "#ee9b70"}}>unresolved</text>}
                        </g>;
                      })}
                    </svg>
                    <p className="kiss-meta">Filled: compact runtime words. Dashed: full binary words. Proportional to the largest lazy LUMP; never placed in resident memory.</p>
                  </div>}
                </div>
                <aside className="kiss-device-card" aria-label="Selected entry details">
                  {picked ? <>
                    <span className="kiss-device-kicker">{picked.kind.toUpperCase()} · NAMESPACE {picked.side}{detailItems.length > 1 ? " · SAME IDENTITY IN A+B" : ""}</span>
                    <strong style={{color: SIDE_COLORS[picked.side]}}>{picked.name}</strong>
                    {relation && <span className="kiss-device-type">{relation.identity ? `Identity ${relation.identity}. Copies are allocated separately; no state is shared.` : "No exact artifact identity recorded."}</span>}
                    <dl className="kiss-inline-details">
                      {detailItems.map(item => <Fragment key={item.side}>
                        <dt>{item.side} slot</dt><dd>{item.slot}</dd>
                        <dt>{item.side} proposed</dt><dd>{item.start === null || item.words === null ? "Not placed" : `${hexWord(item.start)}–${hexWord(item.start + item.words - 1)}`}</dd>
                        <dt>{item.side} {item.lazy ? "runtime (lazy)" : "resident"}</dt><dd>{item.lazy ? (item.plannedWords == null ? "Not resolved" : `${item.plannedWords.toLocaleString()} words, not resident`) : item.words === null ? "Not resolved" : `${item.words.toLocaleString()} words`}</dd>
                        <dt>{item.side} binary</dt><dd>{item.binaryWords == null ? "Not resolved" : `${item.binaryWords.toLocaleString()} words`}</dd>
                        <dt>{item.side} saved at</dt><dd>{item.sourceStart === null ? "Not recorded" : `${hexWord(item.sourceStart)} (source)`}</dd>
                        {item.problem && <><dt>{item.side} issue</dt><dd>{item.problem}</dd></>}
                      </Fragment>)}
                      <dt>Binary</dt><dd>Not relocated or rebound</dd>
                    </dl>
                  </> : <>
                    <span className="kiss-device-kicker">NEXT BITSTREAM</span>
                    <strong>{selectedZone ? ZONE_TITLES[selectedZone] : "A + B known layout"}</strong>
                    <span className="kiss-device-type">A: {nameOf(refA) || "Unassigned"}<br />B: {nameOf(refB) || "Unassigned"}</span>
                    <dl className="kiss-inline-details">
                      <dt>Known resident</dt><dd>{plan.knownResidentWords.toLocaleString()} words</dd>
                      <dt>Known lazy demand</dt><dd>{plan.lazyWords.toLocaleString()} words · not resident</dd>
                      <dt>Displayed slots</dt><dd>{inventory.length}</dd>
                      <dt>Unresolved rows</dt><dd>{inventory.filter(i => i.problem && i.kind !== "namespace-reference").length}</dd>
                    </dl>
                    <span className="kiss-device-type">Known slots and sizes are listed below the zone rows. Select an entry for its source address and resolution details.</span>
                  </>}
                </aside>
              </div>
            </section>
          </div>
        </section>
      </div>
    </main>
  );
}
