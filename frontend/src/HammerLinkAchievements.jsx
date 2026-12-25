import { useState } from "react";
import "./hammerlink-achievements.css";

const number = value => typeof value === "number" ? value.toLocaleString("en-US") : "unknown";
const stateLabel = (value) => value === "complete" ? "Complete" : value === "incomplete" ? "Incomplete" : "Unknown";
const scopes = { all: "All client-enumerable achievements", dungeons: "Dungeons & Raids", currentExpansion: "Selected expansion categories", incomplete: "Incomplete achievements", selected: "Selected categories" };

export default function HammerLinkAchievements({ section, query = "" }) {
  const [completion, setCompletion] = useState("incomplete");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(0);
  const [viewedAt] = useState(() => Date.now());
  if (!section) return <p className="hammerlink-empty-row">Achievements weren’t included in this export. Select Achievements in HammerLink, then import a new HL1 code.</p>;
  const terms = query.trim().toLocaleLowerCase();
  const rows = section.entries.filter((entry) => {
    if (completion !== "all" && entry.completionState !== completion) return false;
    if (category && !entry.categoryPath.some((item) => item.id === Number(category)) && entry.categoryID !== Number(category)) return false;
    return !terms || [entry.achievementID, entry.name, entry.description, entry.categoryName, entry.parentCategoryName, ...entry.criteria.map((item) => item.description)].join(" ").toLocaleLowerCase().includes(terms);
  });
  const pages = Math.max(1, Math.ceil(rows.length / 50));
  const currentPage = Math.min(page, pages - 1);
  const date = new Date(section.capturedAt * 1000);
  const stale = viewedAt - date.getTime() > 31 * 86400000;
  const count = section.summary;
  return <div className="hammerlink-achievements">
    <p><strong>{number(count.exported)} exported · {number(count.complete)} complete · {number(count.incomplete)} incomplete · {number(count.unknown)} unknown</strong><br />
      Captured <time dateTime={date.toISOString()}>{date.toLocaleString()}</time> · {scopes[section.filters.scope]} · Schema {section.schemaVersion}</p>
    <p>Missing achievements are unknown, never completed. Completion below is the client’s account view; completion by this character is shown separately. Criteria may include account progress.</p>
    {stale && <p role="status">This capture is over 31 days old. Import again before using it as current progress.</p>}
    {!section.available && <p role="status">{section.reason || "The client couldn’t enumerate achievements."}</p>}
    {section.truncated && <p role="status">Export truncated: {Object.keys(section.truncationReasons).join(", ") || "client limit"}. {number(count.omittedForPayloadSize ?? 0)} rows omitted for payload size. Missing rows remain unknown.</p>}
    {section.changedDuringCollection && <p role="status">Achievement data changed during collection. Export again for a consistent capture.</p>}
    <p>Coverage: {section.coverage}. Hidden achievement coverage: {section.hiddenCoverage}. {number(count.achievementFailures ?? 0)} achievement reads and {number(count.criteriaFailures ?? 0)} criteria reads failed.</p>
    {!!section.failedCategories.length && <details><summary>Categories the client couldn’t enumerate ({number(section.failedCategories.length)})</summary><ul>{section.failedCategories.map((item, index) => <li key={index}>Category {item.categoryID}: {item.reason}{item.index != null ? ` (index ${item.index})` : ""}</li>)}</ul></details>}
    <div className="hammerlink-achievement-filters">
      <label>Completion <select value={completion} onChange={(event) => { setCompletion(event.target.value); setPage(0); }}><option value="incomplete">Incomplete</option><option value="all">All exported states</option><option value="complete">Complete</option><option value="unknown">Unknown</option></select></label>
      <label>Category <select value={category} onChange={(event) => { setCategory(event.target.value); setPage(0); }}><option value="">All exported categories</option>{section.categories.map((item) => <option key={item.id} value={item.id}>{item.name || "Unknown category"} ({item.id})</option>)}</select></label>
    </div>
    <p>{number(rows.length)} matching achievements. Active export roots: {[...section.filters.categoryIDs, ...section.filters.expansionCategoryIDs].join(", ") || (section.filters.scope === "dungeons" ? "168" : "All")}. The export’s scope limits what can appear here.</p>
    {rows.slice(currentPage * 50, currentPage * 50 + 50).map((entry) => <details key={entry.achievementID} className="hammerlink-achievement-row">
      <summary><strong>{entry.name}</strong> (#{entry.achievementID}) · {stateLabel(entry.completionState)}</summary>
      <p>{entry.description}</p>
      <p>Category {entry.categoryName || "Unknown"} ({entry.categoryID}) · Parent {entry.parentCategoryName || "Unknown"} ({entry.parentCategoryID ?? "unknown"})<br />{[...entry.categoryPath].reverse().map((item) => `${item.name || "Unknown"} (${item.id})`).join(" / ")}</p>
      <p>By this character: {stateLabel(entry.characterCompletionState)} · Ownership: {entry.ownership === "account_wide_warband" ? "Account-wide / Warband" : entry.ownership === "character_specific" ? "Character-specific" : "Unknown"}<br />
        {entry.completionDate ? `Completion date: ${2000 + entry.completionDate.year}-${String(entry.completionDate.month).padStart(2, "0")}-${String(entry.completionDate.day).padStart(2, "0")} (client date)` : "Completion date unavailable"}<br />
        Legacy: {entry.legacy == null ? "Unknown" : entry.legacy ? "Yes" : "No"} · Hidden when incomplete: {entry.hiddenWhenIncomplete == null ? "Unknown" : entry.hiddenWhenIncomplete ? "Yes" : "No"} · Feat of Strength: {entry.featOfStrength == null ? "Unknown" : entry.featOfStrength ? "Yes" : "No"}</p>
      {!entry.criteriaAvailable && <p>Criteria unavailable; missing criteria remain unknown.</p>}
      {entry.criteriaTruncated && <p>Criteria truncated: {number(entry.criteria.length)} of {number(entry.criteriaTotal ?? "unknown")} exported.</p>}
      <ul>{entry.criteria.map((item) => <li key={item.index}>{item.description || "Description unavailable"} · Criterion {item.criteriaID ?? "unknown"} · {stateLabel(item.completionState)} · {number(item.current ?? "unknown")} / {number(item.required ?? "unknown")}{item.progressText ? ` · ${item.progressText}` : ""}</li>)}</ul>
    </details>)}
    {!rows.length && <p>No exported rows match these filters. This does not imply that other achievements are complete.</p>}
    <div className="hammerlink-achievement-pagination"><button type="button" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Previous</button><span>Page {number(currentPage + 1)} of {number(pages)}</span><button type="button" disabled={currentPage + 1 >= pages} onClick={() => setPage(currentPage + 1)}>Next</button></div>
  </div>;
}
