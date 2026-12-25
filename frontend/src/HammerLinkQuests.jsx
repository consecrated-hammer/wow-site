import { useState } from "react";

const count = value => typeof value === "number" ? value.toLocaleString("en-US") : "unknown";

export default function HammerLinkQuests({ section, query = "" }) {
  const [page, setPage] = useState(0);
  const [viewedAt] = useState(() => Date.now());
  if (!section) return <p className="hammerlink-empty-row">Quest history wasn’t included in this export. Select Quest history in HammerLink and import a new HL1 code.</p>;
  const term = query.trim().toLocaleLowerCase();
  const rows = section.entries.filter(entry => !term || `${entry.questID} ${entry.title || ""}`.toLocaleLowerCase().includes(term)).sort((a, b) => a.questID - b.questID);
  const pages = Math.max(1, Math.ceil(rows.length / 50));
  const current = Math.min(page, pages - 1);
  const captured = new Date(section.capturedAt * 1000);
  return <div className="hammerlink-achievements">
    <p><strong>{count(section.summary.exported)} completed quest flags · {count(section.summary.titlesExported)} cached names</strong><br />Captured <time dateTime={captured.toISOString()}>{captured.toLocaleString()}</time></p>
    <p>These are positive completion flags reported by the client, not a lifetime quest history. Missing quest IDs remain unknown. Completion dates and repeat counts aren’t available. Account-related and resettable flags may be included.</p>
    {!section.available && <p role="status">{section.reason || "The client couldn’t read completed quests."}</p>}
    {section.truncated && <p role="status">This export reached a collection limit. Missing quest IDs remain unknown.</p>}
    {section.changedDuringCollection && <p role="status">Quest data changed during collection. Export again for a consistent capture.</p>}
    {viewedAt - captured.getTime() > 31 * 86400000 && <p role="status">This capture is over 31 days old. Import again before using it as current progress.</p>}
    <p>{count(section.summary.titlesUnavailable)} names unavailable.{section.titlePolicy ? " Names were omitted for size; quest IDs and completion flags were retained." : ""} {count(rows.length)} matching quests.</p>
    <div className="hammerlink-quest-list">{rows.slice(current * 50, current * 50 + 50).map(entry => <article key={entry.questID}><header><div><strong>{entry.title || `Quest #${entry.questID}`}</strong><small>Quest #{entry.questID}</small></div><span>Completed flag</span></header></article>)}</div>
    {!rows.length && <p>No exported completion flags match this search. Other quests remain unknown.</p>}
    <div className="hammerlink-achievement-pagination"><button type="button" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</button><span>Page {count(current + 1)} of {count(pages)}</span><button type="button" disabled={current + 1 >= pages} onClick={() => setPage(current + 1)}>Next</button></div>
  </div>;
}
