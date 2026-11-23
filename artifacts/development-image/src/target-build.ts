// Target-build model: approved planning requirements for the next bitstream.
// Requirements authority is the tracked review JSON; saved inspections are size evidence only.
import review from "../../../docs/phase-2/sr-inspection-binding-review.json";

export const PLANNING_WORDS = 32768; // 128 KiB planning target, not measured device capacity
export const PLANNING_BYTES = PLANNING_WORDS * 4;
export const REVIEW = review;
const T = review.approvedTarget;

export type NsKey = "boot" | "app" | "common";
export type Residency = "resident" | "lazy" | "baseline" | "external" | "view" | "support";
export type Requirement = {
  id: string; ns: NsKey; name: string; kind: "table" | "thread" | "lump" | "hardware" | "view" | "support";
  residency: Residency; shared?: boolean;
  /** Exact words from tracked requirement, or null when unknown. */
  fixedWords: number | null;
  /** Whether sized evidence may be taken from a saved row of exactly this name. */
  evidenceName?: string;
  slot?: number | null; note: string;
};
export type SizedRequirement = Requirement & {words: number | null; sizeSource: "tracked" | "latest-verified-saved" | "unresolved"; sizeIssue?: string};
export type Region = SizedRequirement & {order: number; start: number | null};

export const BOOT = T.bootNamespace;            // "Boot.Services"
export const APP = T.peerNamespace;             // "AliceMallory.Application"
export const BOOT_TABLE_WORDS = T.bootSlotCount * 4; // 32 slots -> 128 words
export const OBSOLETE = ["Mint", "ide.Mint", "MintCleaner", "ide.MintCleaner", "PkVerify", "ide.PkVerify"];

const lazyServices = review.bootSlotBudgetLowerBound.services.filter(s =>
  s !== "ide.Amoeba" && s !== "ide.SecurityRegulator" && s !== "ide.PhysicalMemoryManager");

export function targetRequirements(): Requirement[] {
  const pmm = T.physicalMemoryManager;
  const local = (ns: NsKey) => [
    {id: `${ns}:amoeba`, ns, name: "ide.Amoeba", kind: "lump" as const, residency: "resident" as const, fixedWords: null, evidenceName: "ide.Amoeba",
      slot: null, note: "Local resident copy owned by this Namespace; slot unassigned. Binary and binding unselected."},
    {id: `${ns}:sr`, ns, name: "ide.SecurityRegulator", kind: "lump" as const, residency: "resident" as const, fixedWords: null, evidenceName: "ide.SecurityRegulator",
      slot: null, note: "Local resident copy owned by this Namespace; slot unassigned. Read-only inspection owner for both Namespaces."},
  ];
  const reciprocal = (ns: NsKey, peer: string) => ({id: `${ns}:recip`, ns, name: `view ${peer} Namespace`, kind: "view" as const, residency: "view" as const,
    fixedWords: 0, slot: null, note: "Required reciprocal Namespace reference. No duplicate body; native representation, slot and binding unresolved."});
  const support = review.bootSupportViewPlanningAllowance.views.map((v, i) => ({id: `boot:support:${i}`, ns: "boot" as NsKey, name: `${v.name} (${v.permissions})`,
    kind: "support" as const, residency: "support" as const, fixedWords: null, slot: null, evidenceName: v.name,
    note: "Tracked private support view allowance. Not an extra executable; backing storage, extent and binding unresolved."}));
  const baselineThreads = review.baselineThreadMembershipToReconcile.filter(t => t.namespace === APP);
  return [
    {id: "common:pmm", ns: "common", name: pmm.name, kind: "lump", residency: "resident", shared: true, fixedWords: null, evidenceName: pmm.name,
      slot: null, note: `${pmm.instances} shared instance; ${pmm.placementRule}. Used by both Namespaces, never copied.`},
    {id: "boot:table", ns: "boot", name: `${BOOT} table`, kind: "table", residency: "resident", fixedWords: BOOT_TABLE_WORDS,
      slot: 1, note: `Namespace self-entry slot 1 (metadata is slot ${T.metadataSlot}, separate). ${T.bootSlotCount} slots x 4 words. Planning budget only; no saved or live Namespace resized.`},
    {id: "boot:thread", ns: "boot", name: T.bootStarter.name, kind: "thread", residency: "resident", fixedWords: T.bootStarter.words,
      slot: T.bootStarter.slot, note: "Starter Thread, fixed object slot 2."},
    ...local("boot"),
    ...lazyServices.map(name => ({id: `boot:${name}`, ns: "boot" as NsKey, name, kind: "lump" as const, residency: "lazy" as const, fixedWords: null, evidenceName: name,
      slot: null, note: name === "ide.consolidatedMint" ? "Consolidated Mint replaces old Mint and MintCleaner. Lazy; not resident."
        : name === "ide.Tunnel" ? "Lazy dependency; loaded on demand, not resident." : "Lazy executable dependency; not resident."})),
    {id: "boot:artix7", ns: "boot", name: `${T.hardwareGroup} hardware`, kind: "hardware", residency: "external", fixedWords: 0, slot: null,
      note: `Grouped MMIO: ${T.hardwareMembers.join(", ")}. SD uses offsets 0x300–0x33F within the same Artix7 GT, not a separate Namespace entry. Device registers, outside RAM plan. Exact views unreconciled.`},
    reciprocal("boot", APP), ...support,
    ...review.peerThreadBindingRequirements.filter(p => p.inspectionNamespace === BOOT).map(p => ({
      id: `boot:peer:${p.thread}`, ns: "boot" as NsKey, name: `view ${APP}/${p.thread}`, kind: "view" as const, residency: "view" as const,
      fixedWords: 0, slot: p.localSlot, note: `Read-only (${p.permissions}) table entry onto the owner's Thread. No body duplicated; local slot unassigned.`})),
    {id: "app:table", ns: "app", name: `${APP} table`, kind: "table", residency: "resident", fixedWords: T.peerTargetSlotCount === null ? null : T.peerTargetSlotCount * 4,
      slot: 1, note: "Namespace self-entry slot 1; metadata slot 0 separate. Target slot count UNKNOWN. Saved 64-slot table is not the approved size."},
    ...baselineThreads.map(t => ({id: `app:thread:${t.name}`, ns: "app" as NsKey, name: t.name, kind: "thread" as const, residency: "baseline" as const,
      fixedWords: t.words, slot: t.slot, note: `Saved baseline membership (${t.words} words), unverified; to reconcile before positioning.`})),
    ...local("app"),
    {id: "app:AppSystem", ns: "app", name: "AppSystem", kind: "lump", residency: "lazy", fixedWords: null, slot: null, evidenceName: "AppSystem",
      note: "Separate application SYSTEM entry (not a method in shared Amoeba). Lazy; Boot-side Amoeba loads it before first dispatch. Size and binding unresolved."},
    reciprocal("app", BOOT),
    ...review.peerThreadBindingRequirements.filter(p => p.inspectionNamespace === APP).map(p => ({
      id: `app:peer:${p.thread}`, ns: "app" as NsKey, name: `view ${BOOT}/${p.thread}`, kind: "view" as const, residency: "view" as const,
      fixedWords: 0, slot: p.localSlot, note: `Read-only (${p.permissions}) table entry. No body duplicated; local slot unassigned.`})),
  ];
}

export type EvidenceRow = {name: string; allocationWords: number | null; plannedWords?: number | null; unresolved?: boolean; resolutionError?: string;
  resolutionSource?: string; selection?: {filename?: string; revision?: number; token?: string; binaryHash?: string}};
/** Verified latest evidence: latest-verified-compilation with an actual selected artifact identity. */
export const verifiedRow = (row: EvidenceRow) => row.resolutionSource === "latest-verified-compilation" && !row.unresolved && !row.resolutionError
  && typeof row.selection?.binaryHash === "string" && row.selection.binaryHash.length > 0 && typeof row.selection.filename === "string" && row.selection.filename.length > 0;

/** Exact-name size evidence only. Conflicting or missing evidence stays unresolved. */
export function sizeRequirements(reqs: Requirement[], evidence: {boot?: EvidenceRow[] | null; app?: EvidenceRow[] | null}): SizedRequirement[] {
  return reqs.map(r => {
    if (r.fixedWords !== null) return {...r, words: r.fixedWords, sizeSource: "tracked"};
    if (!r.evidenceName) return {...r, words: null, sizeSource: "unresolved"};
    const pools = r.ns === "common" ? [evidence.boot, evidence.app] : [r.ns === "boot" ? evidence.boot : evidence.app];
    const sizes = new Set<number>();
    for (const rows of pools) for (const row of rows ?? []) {
      if (row.name !== r.evidenceName || !verifiedRow(row)) continue;
      const w = row.plannedWords ?? row.allocationWords;
      if (typeof w === "number" && Number.isInteger(w) && w > 0) sizes.add(w);
    }
    if (sizes.size === 1) return {...r, words: [...sizes][0], sizeSource: "latest-verified-saved"};
    return {...r, words: null, sizeSource: "unresolved", sizeIssue: sizes.size > 1 ? "Conflicting saved sizes" : "No exact-name verified size"};
  });
}

/** Conceptual order: Boot table+Thread, App table+baseline Threads, common zone (PMM first), then local copies. */
const ORDER = ["boot:table", "boot:thread", "app:table", "app:thread:", "common:pmm", "boot:amoeba", "boot:sr", "app:amoeba", "app:sr"];
const rank = (id: string) => ORDER.findIndex(o => o.endsWith(":") ? id.startsWith(o) : id === o);
export function buildTarget(evidence: {boot?: EvidenceRow[] | null; app?: EvidenceRow[] | null} = {}) {
  const sized = sizeRequirements(targetRequirements(), evidence);
  const allocating = sized.filter(r => r.residency === "resident" || r.residency === "baseline").sort((a, b) => rank(a.id) - rank(b.id));
  let cursor: number | null = 0;
  const regions: Region[] = allocating.map((r, order) => {
    // A baseline (unreconciled) or unknown-size entry blocks every later address.
    const start: number | null = cursor !== null && r.words !== null && r.residency === "resident" ? cursor : null;
    cursor = start === null ? null : start + r.words!;
    return {...r, order, start};
  });
  const positioned = regions.filter(r => r.start !== null);
  const positionedEnd = positioned.reduce((n, r) => Math.max(n, r.start! + r.words!), 0);
  const unresolved = regions.filter(r => r.start === null);
  return {
    sized, regions, positioned, unresolved, positionedEnd,
    lazy: sized.filter(r => r.residency === "lazy"), external: sized.filter(r => r.residency === "external"),
    views: sized.filter(r => r.residency === "view"), support: sized.filter(r => r.residency === "support"),
    bound: false as const, buildReady: false as const,
    /** Remainder is never claimed free while anything is unresolved. */
    freeWords: unresolved.length || !review.bootSupportViewPlanningAllowance.completeInventory ||
      sized.some(r => r.residency === "support" && r.words === null) || positionedEnd > PLANNING_WORDS
      ? null : PLANNING_WORDS - positionedEnd,
    overflow: positionedEnd > PLANNING_WORDS,
  };
}
export type TargetModel = ReturnType<typeof buildTarget>;

export const fraction = (words: number) => words / PLANNING_WORDS;
export const hex = (w: number) => "0x" + w.toString(16).toUpperCase().padStart(4, "0");
