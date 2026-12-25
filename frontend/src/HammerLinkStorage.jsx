import { useEffect, useState } from "react";
import { ChevronDown } from "lucide-react";

const storageNames = { bank: "Character bank", warbandBank: "Warband Bank", guildBank: "Guild bank", voidStorage: "Void storage" };
const tabStates = { observed: "Observed", cached: "Saved earlier", partial: "Partly observed", unavailable: "Unavailable", unobserved: "Not visited", not_viewable: "No view permission" };
const stamp = (value) => value ? new Date(value * 1000).toLocaleString() : "Unknown";

function StorageSection({ snapshot, query, storageKey, title }) {
    const [shown, setShown] = useState(100);
    useEffect(() => { setShown(100); }, [query]);
    const key = storageKey;
    const needle = query.trim().toLowerCase();
    const section = snapshot[key];
    const excluded = snapshot.exportOptions?.[key] === false;
    const available = section?.available === true && Array.isArray(section.entries) && Array.isArray(section.tabs);
    const rows = (Array.isArray(section?.entries) ? section.entries : []).filter((item) => item && typeof item === "object")
      .filter((item) => !needle || [item.name, item.link, item.itemID, item.battlePetSpeciesID].some((value) => String(value ?? "").toLowerCase().includes(needle)));
    return <details className="hammerlink-section" key={key}>
      <summary><div><span>SAVED STORAGE</span><h3>{title}</h3></div><span><small>{available ? `${rows.length} / ${section.entries.length} saved stacks` : excluded ? "Excluded" : "Not observed"}</small><ChevronDown size={16} aria-hidden="true" /></span></summary>
      <div className="hammerlink-section-body">
      {!available ? <p className="hammerlink-empty-row">{excluded ? `${title} was excluded from this export.` : section?.reason || "No storage observation was included. Its contents are unknown."}</p> : <>
        <p className="hammerlink-scope-note">Last observation: {stamp(section.capturedAt)}. {key === "warbandBank" ? "Shared account storage." : key === "guildBank" ? "Shared guild storage; view permission does not establish withdrawal rights." : "Character storage."} This is a saved observation; missing items remain unknown.</p>
        {section.guildName && <p>Guild: {section.guildName}</p>}
        {section.partial && <p className="hammerlink-scope-note">Some tabs or slots are unobserved or unavailable. This is a partial observation.</p>}
        {Array.isArray(section.tabs) && section.tabs.length > 0 && <ul className="hammerlink-scope-note">{section.tabs.filter((tab) => tab && typeof tab === "object").map((tab) => <li key={tab.id}>{tab.name || `Tab/bag ${tab.id}`}: {tabStates[tab.status] || tab.status}{tab.capturedAt ? ` · ${stamp(tab.capturedAt)}` : ""}</li>)}</ul>}
        <div className="hammerlink-table-wrap"><table className="hammerlink-table"><thead><tr><th>Location</th><th>Item</th><th>Quantity</th></tr></thead>
          <tbody>{rows.slice(0, shown).map((item) => <tr key={`${item.bag ?? item.tab}:${item.slot}`}><td>Tab/bag {item.bag ?? item.tab}, slot {item.slot}</td><td>{item.name || item.link?.match(/\[([^\]]+)\]/)?.[1] || (item.itemID ? `Item ${item.itemID}` : item.battlePetSpeciesID ? `Pet species ${item.battlePetSpeciesID}` : "Unknown item")}<small> {item.itemID ? `Item #${item.itemID}` : `Pet species #${item.battlePetSpeciesID}`}</small></td><td>{typeof item.stackCount === "number" ? item.stackCount.toLocaleString() : "Unknown"}</td></tr>)}</tbody>
        </table></div>
        {rows.length > shown && <button type="button" onClick={() => setShown((count) => count + 100)}>Show 100 more items</button>}
        {!rows.length && <p className="hammerlink-empty-row">{needle ? "No observed items match this search." : "No item stacks were recorded. Unobserved tabs and missing items remain unknown."}</p>}
      </>}
      </div>
    </details>;
}

export default function HammerLinkStorage({ snapshot, query = "" }) {
  return Object.entries(storageNames).map(([key, title]) => <StorageSection key={key} storageKey={key} title={title} snapshot={snapshot} query={query} />);
}
