import type { PlanItem } from "./nb-plan";
import { hexWord } from "./nb-geometry";

/** Includes unresolved and nonresident rows without inventing allocations. */
export default function NbPlanInventory({items, onSelect}: {
  items: PlanItem[]; onSelect: (item: PlanItem) => void;
}) {
  return <div className="kiss-table-scroll" role="region" aria-label="Known slots and LUMP sizes">
    <table>
      <thead><tr><th>Slot</th><th>Entry</th><th>Runtime words</th><th>Binary words</th><th>Placement</th></tr></thead>
      <tbody>{items.map(item => <tr key={`${item.side}:${item.slot}`}>
        <td>{item.side}:{item.slot}</td>
        <td><button type="button" className="kiss-slot-button" onClick={() => onSelect(item)}>{item.name}</button>
          <div className="kiss-meta">{item.kind}</div></td>
        <td>{item.kind === "mmio" || item.kind === "namespace-reference" ? "0 additional RAM"
          : (item.lazy ? item.plannedWords : item.words)?.toLocaleString() ?? "Unknown"}
          {item.lazy && <div className="kiss-meta">LL · not resident</div>}</td>
        <td>{item.binaryWords?.toLocaleString() ??
          (item.binaryStatus === "not-applicable" || item.kind === "mmio" || item.kind === "namespace-reference"
            ? "Not applicable" : "Unresolved")}
          {item.binaryWords == null && item.binaryReason &&
            <div className="kiss-meta">{item.binaryReason}</div>}
        </td>
        <td>{item.kind === "mmio" ? "External MMIO"
          : item.kind === "namespace-reference" ? "Existing table reference"
          : item.problem ? "Unresolved"
          : item.lazy ? (item.start === null ? "LL · not placed" : `LL reservation · ${hexWord(item.start)}–${hexWord(item.start + item.words! - 1)}`)
          : item.start === null ? "Not placed"
          : `${hexWord(item.start)}–${hexWord(item.start + item.words! - 1)}`}
          {item.problem && <details><summary>Details</summary>{item.problem}</details>}
        </td>
      </tr>)}</tbody>
    </table>
    {!items.length && <p className="kiss-meta">No rows loaded for this selection.</p>}
  </div>;
}
