import type { PlanItem, Zone } from "./nb-plan";

export const BUILD_ZONES: Zone[] = ["namespaceA", "namespaceB", "lumpZone"];
export const ZONE_TITLES: Record<Zone, string> = {
  namespaceA: "A · table + Threads", namespaceB: "B · table + Threads", lumpZone: "Resident LUMPs",
};

/** Keep the full-image scale and addresses when expanding one selected zone. */
export function zoneGlassItems(items: PlanItem[], selected: Zone | null, names: {A?: string; B?: string} = {}): PlanItem[] {
  return BUILD_ZONES.flatMap((zone, index) => {
    const members = items.filter(item => item.zone === zone && item.start !== null && item.words !== null && !item.problem);
    if (!members.length) return [];
    if (selected === zone) return members;
    return [{
      side: zone === "namespaceB" ? "B" : "A", slot: -1 - index,
      name: (zone === "namespaceA" ? names.A : zone === "namespaceB" ? names.B : undefined) || ZONE_TITLES[zone], kind: "zone", zone,
      words: members.reduce((sum, item) => sum + item.words!, 0),
      start: Math.min(...members.map(item => item.start!)), sourceStart: null,
    }];
  });
}
