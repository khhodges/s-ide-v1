/** Read-only retained build evidence. Never accepted by preparation/send APIs. */
export type ReviewCheck = {
  name: string;
  state: "passed" | "failed" | "not-run" | "baseline-failure";
  detail: string;
};
export type ReviewBindingRow = {
  index: number; name: string; permissions: string; status: string;
  previousGT: number | null; newGT: number | null; targetSlot: number | null;
};
export type ReviewSlot = {
  slot: number; name: string; kind: string; policy: string; sequence: number;
  boot: boolean; resident: boolean; preparedThread: Record<string, unknown> | null;
  descriptor: {
    words: number[]; storedWordOffset: number; location: number;
    byteAddress: number | null; limitWords: number; sequence: number;
    sealValid: boolean; empty: boolean; cacheToken: number;
    locationUnit: "byte" | "word";
  };
  binding: {
    status: string; reason: string; rows: ReviewBindingRow[];
    calls: Array<Record<string, unknown>>; derivativeHash: string | null;
  } | null;
  lump: {
    filename: string; binaryHash: string; canonicalWordCount: number;
    codeWordCount: number; clistRowCount: number; api: Record<string, unknown>;
    embeddedSource: string | null; sourceNote: string;
    compilation: Record<string, unknown> | null;
    canonicalWords: number[]; boundWords: number[]; runtimeWords: number[];
  } | null;
};
export type ReviewNamespace = {
  index: number; name: string; identity: {profile: string; designId: string};
  fingerprint: string; sourceDesignSha256: string; baseWord: number;
  capacityWords: number; tableWords: number; slotCount: number;
  slots: ReviewSlot[];
};
export type ReviewThread = {
  namespaceIndex: number; namespaceName: string; slot: number; name: string;
  sizeWords: number; stackWords: number; entryName: string; entrySlot: number;
  /** Decoded active stored frame NIA; 0x7fff is a poison root, not a boot PC. */
  entryNia: number; actorName: string | null; actorSlot: number | null;
  bodySha256: string; expectedSha256: string | null; exactTemplateMatch: boolean | null;
  capabilityRegisters: number[]; dataRegisters: number[];
  protectedStoWord: number; resumeFrame: number[]; rootFrame: number[];
  poisonRootPreserved: boolean;
};
export type ReviewCatalogEntry = {
  id: string; label: string; createdAt: string; imageFormat: string;
  imageSize: number; genesisCompatible: boolean; namespaceNames: string[];
  unresolvedReferences: number;
};
export type PrivateBuildReview = {
  schema: "church.private-build-review/v1";
  id: string; label: string; createdAt: string;
  status: {
    phase: string; summary: string; imagePrepared: boolean;
    genesisCompatible: boolean; v2BuildStatus: "not-built" | "validated" | "failed";
    installed: false; started: false; physicalExecutionVerified: false;
  };
  artifact: {
    sha256: string; sizeBytes: number; imageFormat: string;
    byteOrder: "little-endian"; headerWords: number[];
    genesisError: string | null; expectedGenesisHeaderTag: number;
  };
  preservation: {savedInputsUnchanged: boolean; liveHierarchyUnchanged: boolean};
  checks: ReviewCheck[];
  namespaces: ReviewNamespace[];
  threads: ReviewThread[];
  compilations: Array<Record<string, unknown>>;
  bindingSummary: {
    boundReferences: number; unresolvedReferences: number; totalReferences: number;
    boundLumps: number; unresolvedLumps: number;
  };
  warnings: string[];
  imageWords: number[];
  evidence: Record<string, unknown>;
};
