import { useEffect, useMemo, useRef, useState } from 'react';
import { getTimeZones } from '@vvo/tzdb';
import { ArrowDownAZ, ArrowUpDown, Check, ChevronLeft, ChevronRight, Clock3, Copy, GripVertical, Home, MapPin, Pencil, RotateCcw, Settings2, X } from 'lucide-react';
import { Shell } from '../App.jsx';
import cityLocations from './city-locations.json';
import { solarBackground, solarState, workdayState } from './timeBands.js';
import { partsAt, shiftIsoDate, zonedDateTimeToInstant } from './timeConversion.js';
import './when.css';

const TIME_ZONES = getTimeZones({ includeUtc: true });
const ZONES = [...new Set(TIME_ZONES.flatMap((zone) => [zone.name, ...zone.group]))];
const ZONE_DETAILS = new Map(TIME_ZONES.flatMap((zone) => [zone.name, ...zone.group].map((name) => [name, zone])));
const DEFAULT_DISPLAY = { showLabel: true, showRegion: true, showCountry: true, showAbbreviation: true, showIanaZone: false, showUtcOffset: true, showCurrentTime: true, showCurrentDate: true };

function detectedZone() {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return ZONES.includes(zone) ? zone : 'UTC';
}

function defaultPreferences() {
  const homeZone = detectedZone();
  return { homeZone, zones: [...new Set([homeZone, 'UTC', 'America/Los_Angeles', 'America/New_York', 'Europe/London', 'Pacific/Auckland'])], intervalMinutes: 60, bandMode: 'daylight', placeByZone: {}, customLabels: {}, display: { ...DEFAULT_DISPLAY } };
}

// Wall-clock offset from UTC, in minutes, at a given instant. Used only to
// order rows by how far ahead of or behind the home zone they currently are;
// zonedDateTimeToInstant's own reverse conversion is unnecessary here since we
// just need the gap between two zones' wall clocks at the same instant.
function offsetMinutes(instant, zone) {
  const value = partsAt(instant, zone);
  const asUtc = Date.UTC(Number(value.year), Number(value.month) - 1, Number(value.day), Number(value.hour), Number(value.minute));
  return (asUtc - instant.getTime()) / 60000;
}

function inputValue(instant, timeZone) {
  const value = partsAt(instant, timeZone);
  return `${value.year}-${value.month}-${value.day}T${value.hour}:${value.minute}`;
}

function timelineStartFor(instant, homeZone, intervalMinutes, displayedMinutes) {
  const value = partsAt(instant, homeZone);
  const roundedMinute = Math.floor(Number(value.minute) / intervalMinutes) * intervalMinutes;
  const rounded = zonedDateTimeToInstant(`${value.year}-${value.month}-${value.day}T${value.hour}:${String(roundedMinute).padStart(2, '0')}`, homeZone);
  return new Date(rounded.getTime() - (displayedMinutes / 4) * 60000);
}

function timeText(instant, zone) {
  return new Intl.DateTimeFormat('en-AU', { timeZone: zone, hour: 'numeric', minute: '2-digit', hourCycle: 'h23' }).format(instant);
}

function dateText(instant, zone) {
  return new Intl.DateTimeFormat('en-AU', { timeZone: zone, weekday: 'short', day: 'numeric', month: 'short' }).format(instant);
}

function zoneAbbreviation(instant, zone) {
  const countryCode = ZONE_DETAILS.get(zone)?.countryCode;
  const locale = ({ AU: 'en-AU', NZ: 'en-NZ', ZA: 'en-ZA', GB: 'en-GB', US: 'en-US' })[countryCode] ?? 'en-US';
  return new Intl.DateTimeFormat(locale, { timeZone: zone, timeZoneName: 'short' }).formatToParts(instant).find(({ type }) => type === 'timeZoneName')?.value ?? zone;
}

function zoneAbbreviationPair(instant, zone) {
  const year = instant.getUTCFullYear();
  return [...new Set([
    zoneAbbreviation(instant, zone),
    zoneAbbreviation(new Date(Date.UTC(year, 0, 1, 12)), zone),
    zoneAbbreviation(new Date(Date.UTC(year, 6, 1, 12)), zone),
  ])].join(' / ');
}

function zoneName(zone) {
  const details = ZONE_DETAILS.get(zone);
  if (!details) return zone.replace(/_/g, ' ').replace('/', ' · ');
  const city = cityLocation(zone)?.name ?? details.mainCities?.[0];
  return city ? `${city} · ${details.countryName}` : details.alternativeName;
}

function placeName(place) {
  return [place.name, [place.region, place.country].filter(Boolean).join(', ')].filter(Boolean).join(' · ');
}

function locationName(zone, place) {
  return place ? placeName(place) : zoneName(zone);
}

function rowName(zone, place, customLabel) {
  return customLabel || locationName(zone, place);
}

function primaryLocationName(zone, place) {
  if (place) return place.name;
  return cityLocation(zone)?.name ?? ZONE_DETAILS.get(zone)?.alternativeName ?? zone.replaceAll('_', ' ');
}

function locationContext(zone, place, display) {
  const details = ZONE_DETAILS.get(zone);
  return [display.showRegion ? place?.region : '', display.showCountry ? (place?.country ?? details?.countryName) : ''].filter(Boolean).join(', ');
}

function cityLocation(zone) {
  const details = ZONE_DETAILS.get(zone);
  const equivalentZones = [zone, details?.name, ...(details?.group ?? [])];
  const matchedZone = equivalentZones.find((name) => name && cityLocations[name]);
  return matchedZone ? cityLocations[matchedZone] : null;
}

function zoneSearchResults(query, excludedZones) {
  const needle = query.trim().toLocaleLowerCase();
  if (!needle) return [];
  const excludedGroups = new Set(excludedZones.map((zone) => ZONE_DETAILS.get(zone)?.name ?? zone));
  const uniqueZones = [...new Map(ZONES.map((zone) => {
    const canonical = ZONE_DETAILS.get(zone)?.name ?? zone;
    return [canonical, canonical === 'Etc/UTC' ? 'UTC' : canonical];
  })).values()];
  return uniqueZones.filter((zone) => !excludedGroups.has(ZONE_DETAILS.get(zone)?.name ?? zone)).map((zone) => {
    const details = ZONE_DETAILS.get(zone);
    const city = cityLocation(zone)?.name ?? details?.mainCities?.[0] ?? '';
    const country = details?.countryName ?? '';
    const values = [city, country, zoneName(zone), zone.replaceAll('_', ' '), details?.alternativeName ?? '', details?.abbreviation ?? '', ...(details?.mainCities ?? []), ...(details?.group ?? [])].map((value) => value.toLocaleLowerCase());
    const startsAt = values.findIndex((value) => value.startsWith(needle));
    const contains = values.some((value) => value.includes(needle));
    const exact = values.some((value) => value === needle);
    return contains ? { key: `zone:${zone}`, kind: 'timezone', zone, place: null, title: zoneName(zone), detail: `${zoneAbbreviationPair(new Date(), zone)} · ${zone}`, exact, score: startsAt >= 0 ? startsAt : values.length } : null;
  }).filter(Boolean).sort((left, right) => Number(right.exact) - Number(left.exact) || left.score - right.score || left.title.localeCompare(right.title)).slice(0, 8);
}

function ZoneSearch({ id, value, onChange, onSelect, excludedZones = [], placeholder, label, addMark = false }) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [places, setPlaces] = useState([]);
  const [loading, setLoading] = useState(false);
  const zoneResults = useMemo(() => zoneSearchResults(value, excludedZones), [value, excludedZones]);
  useEffect(() => {
    const query = value.trim();
    if (query.length < 2) {
      setPlaces([]);
      setLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    setLoading(true);
    const timer = window.setTimeout(() => {
      fetch(`/api/when/places?q=${encodeURIComponent(query)}`, { signal: controller.signal })
        .then((response) => response.ok ? response.json() : { places: [] })
        .then((result) => setPlaces(result.places ?? []))
        .catch((error) => { if (error.name !== 'AbortError') setPlaces([]); })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, 150);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value]);
  const results = useMemo(() => {
    const placeResults = places.map((place) => ({
      key: `place:${place.geonameId}`,
      kind: 'place',
      zone: place.zone,
      place,
      title: placeName(place),
      detail: `${zoneAbbreviationPair(new Date(), place.zone)} · ${place.zone}`,
    }));
    const exactZones = zoneResults.filter((result) => result.exact);
    const otherZones = zoneResults.filter((result) => !result.exact && !placeResults.some((place) => place.zone === result.zone && place.title.startsWith(result.title.split(' · ')[0])));
    return [...exactZones, ...placeResults, ...otherZones].slice(0, 8);
  }, [places, zoneResults]);

  function choose(result) {
    onSelect(result);
    setOpen(false);
    setActiveIndex(0);
  }
  function handleKey(event) {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setOpen(true);
      setActiveIndex((current) => Math.min(current + 1, Math.max(0, results.length - 1)));
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActiveIndex((current) => Math.max(0, current - 1));
    } else if (event.key === 'Enter' && results.length) {
      event.preventDefault();
      choose(results[activeIndex] ?? results[0]);
    } else if (event.key === 'Escape') {
      setOpen(false);
    }
  }

  return <div className={`zone-combobox${addMark ? ' has-add-mark' : ''}`}>
    {addMark && <span className="zone-add-mark" aria-hidden="true">+</span>}
    <input id={id} value={value} onChange={(event) => { onChange(event.target.value); setOpen(true); setActiveIndex(0); }} onFocus={() => value && setOpen(true)} onBlur={() => setOpen(false)} onKeyDown={handleKey} placeholder={placeholder} role="combobox" aria-label={label} aria-autocomplete="list" aria-expanded={open && Boolean(value)} aria-controls={`${id}-results`} aria-activedescendant={open && results.length ? `${id}-result-${activeIndex}` : undefined} autoComplete="off" />
    {open && value && <div className="zone-results" id={`${id}-results`} role="listbox">{results.length ? results.map((result, index) => <button type="button" key={result.key} id={`${id}-result-${index}`} className={activeIndex === index ? 'is-active' : ''} role="option" aria-selected={activeIndex === index} onMouseEnter={() => setActiveIndex(index)} onMouseDown={(event) => { event.preventDefault(); choose(result); }}><span className={`zone-result-icon is-${result.kind}`} title={result.kind === 'place' ? 'Place' : 'Timezone'} aria-hidden="true">{result.kind === 'place' ? <MapPin size={14} /> : <Clock3 size={14} />}</span><span className="zone-result-copy"><strong>{result.title}</strong><span>{result.detail}</span></span></button>) : !loading && <span className="zone-no-results">No matching place or timezone</span>}</div>}
  </div>;
}

function offsetText(instant, zone) {
  const offset = new Intl.DateTimeFormat('en-US', { timeZone: zone, timeZoneName: 'longOffset' }).formatToParts(instant).find(({ type }) => type === 'timeZoneName')?.value ?? 'GMT';
  return offset.replace('GMT', 'UTC');
}

function Slot({ instant, zone, active, current, locked, bandMode, bandBackground, bandState, onHover, onClick }) {
  const local = partsAt(instant, zone);
  const hour = local.hour;
  const minute = local.minute;
  const workday = bandMode === 'workday' ? ` band-${workdayState(Number(hour))}` : '';
  const style = bandBackground ? { '--slot-band-bg': bandBackground } : undefined;
  const solar = bandState ? ` band-solar-${bandState}` : '';
  return <button className={`slot${workday}${solar}${current ? ' is-current' : ''}${active ? ' is-active' : ''}${locked ? ' is-locked' : ''}`} style={style} onMouseEnter={onHover} onFocus={onHover} onClick={onClick} aria-label={`Select ${hour}:${minute} in ${zone}`}>
    <span>{hour}</span>{minute !== '00' && <small>{minute}</small>}
  </button>;
}

function ZoneRow({ zone, place, customLabel, display, isHome, displayInstant, clockInstant, slots, intervalMinutes, bandMode, activeIndex, currentIndex, lockedIndex, dragging, onHover, onLeave, onLock, onHome, onRemove, onRename, onDragStart, onDragEnd, onDragOver, onDrop }) {
  const location = useMemo(() => place ? { name: place.name, latitude: place.latitude, longitude: place.longitude } : null, [place]);
  const [editingLabel, setEditingLabel] = useState(false);
  const [labelDraft, setLabelDraft] = useState('');
  const context = locationContext(zone, place, display);
  const technicalDetails = [display.showIanaZone ? zone : '', display.showUtcOffset ? offsetText(displayInstant, zone) : ''].filter(Boolean).join(' · ');
  const showClock = display.showCurrentTime || display.showCurrentDate;
  const solarBands = useMemo(() => bandMode === 'daylight' && location
    ? slots.map((slot) => ({ background: solarBackground(slot, intervalMinutes, location), state: solarState(new Date(slot.getTime() + intervalMinutes * 30_000), location) }))
    : [], [bandMode, intervalMinutes, location, slots]);
  function startRenaming() {
    setLabelDraft(customLabel ?? '');
    setEditingLabel(true);
  }
  function saveLabel(event) {
    event.preventDefault();
    onRename(labelDraft);
    setEditingLabel(false);
  }
  return <article className={`zone-row${isHome ? ' is-home' : ''}${showClock ? '' : ' no-clock'}${dragging ? ' is-dragging' : ''}`} onDragOver={(event) => { event.preventDefault(); onDragOver(); }} onDrop={(event) => { event.preventDefault(); onDrop(); }}>
    <div className="zone-meta">
      <div className="zone-title"><button className="icon-button drag-handle" draggable onDragStart={onDragStart} onDragEnd={onDragEnd} aria-label={`Drag to reorder ${locationName(zone, place)}`} title="Drag to reorder"><GripVertical size={14} /></button><button className="icon-button home-button" onClick={onHome} title={isHome ? 'Home time zone' : 'Set as home time zone'}>{isHome ? <Home size={15} fill="currentColor" /> : <Home size={15} />}</button>{display.showLabel && (editingLabel ? <form className="label-editor" onSubmit={saveLabel}><input autoFocus type="text" maxLength="60" value={labelDraft} onChange={(event) => setLabelDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Escape') setEditingLabel(false); }} placeholder={primaryLocationName(zone, place)} aria-label={`Custom label for ${locationName(zone, place)}`} /><button className="icon-button" type="submit" aria-label="Save custom label"><Check size={14} /></button><button className="icon-button" type="button" onClick={() => setEditingLabel(false)} aria-label="Cancel label edit"><X size={14} /></button></form> : <><strong title={locationName(zone, place)}>{customLabel || primaryLocationName(zone, place)}</strong><button className="icon-button edit-label" type="button" onClick={startRenaming} aria-label={`Edit label for ${locationName(zone, place)}`} title="Edit label"><Pencil size={12} /></button></>)}{display.showAbbreviation && !editingLabel && <span className="zone-code">{zoneAbbreviationPair(displayInstant, zone)}</span>}</div>
      {context && <span>{context}</span>}
      {(technicalDetails || (bandMode === 'daylight' && !location)) && <span>{technicalDetails}{technicalDetails && bandMode === 'daylight' && !location ? ' · ' : ''}{bandMode === 'daylight' && !location ? 'Daylight requires a city' : ''}</span>}
    </div>
    {showClock && <div className="zone-now">{display.showCurrentTime && <strong>{timeText(clockInstant, zone)}</strong>}{display.showCurrentDate && <span>{dateText(clockInstant, zone)}</span>}</div>}
    <div className="zone-grid" style={{ '--slots': slots.length }} onMouseLeave={onLeave}>
      {slots.map((slot, index) => <Slot key={slot.toISOString()} instant={slot} zone={zone} bandMode={bandMode} bandBackground={solarBands[index]?.background} bandState={solarBands[index]?.state} active={activeIndex === index} current={currentIndex === index} locked={lockedIndex === index} onHover={() => onHover(index)} onClick={() => onLock(index)} />)}
    </div>
    <button className="icon-button remove-zone" onClick={onRemove} aria-label={`Remove ${locationName(zone, place)}`}><X size={15} /></button>
  </article>;
}

export default function When() {
  const [preferences, setPreferences] = useState(defaultPreferences);
  const [ready, setReady] = useState(false);
  const [now, setNow] = useState(() => new Date());
  const [viewInstant, setViewInstant] = useState(() => new Date());
  const [followingNow, setFollowingNow] = useState(true);
  const [sourceZone, setSourceZone] = useState(detectedZone);
  const [viewSourceZone, setViewSourceZone] = useState(detectedZone);
  const [sourcePlace, setSourcePlace] = useState(null);
  const [viewSourcePlace, setViewSourcePlace] = useState(null);
  const [sourceQuery, setSourceQuery] = useState(() => zoneName(detectedZone()));
  const [sourceDate, setSourceDate] = useState(() => inputValue(new Date(), detectedZone()).split('T')[0]);
  const [sourceTime, setSourceTime] = useState(() => inputValue(new Date(), detectedZone()).split('T')[1]);
  const [hoverIndex, setHoverIndex] = useState(null);
  const [lockedIndex, setLockedIndex] = useState(null);
  const [zoneQuery, setZoneQuery] = useState('');
  const [copied, setCopied] = useState(false);
  const [draggedZone, setDraggedZone] = useState(null);
  const [displayDraft, setDisplayDraft] = useState({ ...DEFAULT_DISPLAY });
  const comparisonDialog = useRef(null);
  const displayDialog = useRef(null);

  useEffect(() => {
    fetch('/api/when/preferences').then((response) => response.ok ? response.json() : null).then((result) => {
      if (result?.preferences) setPreferences((defaults) => ({ ...defaults, ...result.preferences, display: { ...defaults.display, ...result.preferences.display }, customLabels: result.preferences.customLabels ?? {} }));
    }).catch(() => {}).finally(() => setReady(true));
  }, []);

  useEffect(() => {
    if (!ready) return;
    const timer = window.setTimeout(() => {
      fetch('/api/when/preferences', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(preferences) }).catch(() => {});
    }, 350);
    return () => window.clearTimeout(timer);
  }, [preferences, ready]);

  useEffect(() => {
    let timer;
    const updateAtNextMinute = () => {
      const delay = 60_000 - (Date.now() % 60_000) + 50;
      timer = window.setTimeout(() => {
        const next = new Date();
        setNow(next);
        if (followingNow) setViewInstant(next);
        updateAtNextMinute();
      }, delay);
    };
    updateAtNextMinute();
    return () => window.clearTimeout(timer);
  }, [followingNow]);

  const displayedMinutes = preferences.intervalMinutes === 30 ? 720 : 1440;
  const timelineStart = useMemo(() => timelineStartFor(viewInstant, preferences.homeZone, preferences.intervalMinutes, displayedMinutes), [viewInstant, preferences.homeZone, preferences.intervalMinutes, displayedMinutes]);
  const slots = useMemo(() => Array.from({ length: displayedMinutes / preferences.intervalMinutes }, (_, index) => new Date(timelineStart.getTime() + index * preferences.intervalMinutes * 60000)), [timelineStart, preferences.intervalMinutes, displayedMinutes]);
  const calculatedActive = useMemo(() => slots.findIndex((slot, index) => viewInstant >= slot && viewInstant < (slots[index + 1] ?? new Date(slot.getTime() + preferences.intervalMinutes * 60000))), [slots, viewInstant, preferences.intervalMinutes]);
  const currentIndex = useMemo(() => {
    return slots.findIndex((slot, index) => now >= slot && now < (slots[index + 1] ?? new Date(slot.getTime() + preferences.intervalMinutes * 60000)));
  }, [slots, preferences.intervalMinutes, now]);
  const defaultIndex = followingNow && currentIndex >= 0 ? currentIndex : calculatedActive;
  const activeIndex = lockedIndex ?? hoverIndex ?? defaultIndex;
  const inspectedIndex = lockedIndex ?? hoverIndex;
  const activeInstant = inspectedIndex === null ? (followingNow ? now : viewInstant) : (slots[Math.max(0, inspectedIndex)] ?? viewInstant);
  const isLive = followingNow;

  function setHomeZone(homeZone) {
    setPreferences((current) => ({ ...current, homeZone, zones: [homeZone, ...current.zones.filter((zone) => zone !== homeZone)] }));
  }
  function removeZone(zone) {
    if (preferences.zones.length === 1) return;
    setPreferences((current) => {
      const zones = current.zones.filter((item) => item !== zone);
      const placeByZone = { ...current.placeByZone };
      const customLabels = { ...current.customLabels };
      delete placeByZone[zone];
      delete customLabels[zone];
      return { ...current, zones, placeByZone, customLabels, homeZone: zone === current.homeZone ? zones[0] : current.homeZone };
    });
  }
  function addZone(result) {
    if (!result?.zone) return;
    setPreferences((current) => ({
      ...current,
      zones: current.zones.includes(result.zone) ? current.zones : [...current.zones, result.zone],
      placeByZone: result.place ? { ...current.placeByZone, [result.zone]: result.place } : current.placeByZone,
    }));
    setZoneQuery('');
  }
  function applySourceTime(zone = sourceZone, date = sourceDate, time = sourceTime, place = sourcePlace) {
    if (!zone || !date || !time) return;
    const instant = zonedDateTimeToInstant(`${date}T${time}`, zone);
    setViewInstant(instant);
    setViewSourceZone(zone);
    setViewSourcePlace(place);
    setFollowingNow(false);
    setLockedIndex(null);
    setHoverIndex(null);
  }
  function selectSourceZone(result) {
    setSourceZone(result.zone);
    setSourcePlace(result.place);
    setSourceQuery(locationName(result.zone, result.place));
  }
  function changeSourceDate(date) {
    setSourceDate(date);
  }
  function changeSourceTime(time) {
    setSourceTime(time);
  }
  function openComparison() {
    if (followingNow) {
      setSourceZone(preferences.homeZone);
      setSourcePlace(null);
      setSourceQuery('');
      setSourceDate('');
      setSourceTime('');
    } else {
      const value = inputValue(viewInstant, viewSourceZone);
      setSourceZone(viewSourceZone);
      setSourcePlace(viewSourcePlace);
      setSourceQuery(locationName(viewSourceZone, viewSourcePlace));
      setSourceDate(value.split('T')[0]);
      setSourceTime(value.split('T')[1]);
    }
    comparisonDialog.current?.showModal();
  }
  function submitComparison(event) {
    event.preventDefault();
    if (sourceQuery !== locationName(sourceZone, sourcePlace)) return;
    applySourceTime();
    comparisonDialog.current?.close();
  }
  function goLive() {
    const now = new Date();
    setViewInstant(now);
    setNow(now);
    setFollowingNow(true);
    setSourceZone(preferences.homeZone);
    setViewSourceZone(preferences.homeZone);
    setSourcePlace(null);
    setViewSourcePlace(null);
    setSourceQuery('');
    setSourceDate('');
    setSourceTime('');
    setLockedIndex(null);
  }
  function changeDay(direction) {
    const currentValue = inputValue(viewInstant, viewSourceZone);
    const date = shiftIsoDate(currentValue.split('T')[0], direction);
    const time = currentValue.split('T')[1];
    setSourceZone(viewSourceZone);
    setSourcePlace(viewSourcePlace);
    setSourceQuery(locationName(viewSourceZone, viewSourcePlace));
    setSourceDate(date);
    setSourceTime(time);
    applySourceTime(viewSourceZone, date, time, viewSourcePlace);
  }
  function openDisplaySettings() {
    setDisplayDraft({ ...preferences.display });
    displayDialog.current?.showModal();
  }
  function submitDisplaySettings(event) {
    event.preventDefault();
    setPreferences((current) => ({ ...current, display: { ...displayDraft } }));
    displayDialog.current?.close();
  }
  function toggleDisplaySetting(setting) {
    setDisplayDraft((current) => ({ ...current, [setting]: !current[setting] }));
  }
  function reorderZone(sourceZone, targetZone) {
    if (sourceZone === targetZone) return;
    setPreferences((current) => {
      const zones = [...current.zones];
      const from = zones.indexOf(sourceZone);
      const to = zones.indexOf(targetZone);
      if (from === -1 || to === -1) return current;
      zones.splice(from, 1);
      zones.splice(to, 0, sourceZone);
      return { ...current, zones };
    });
  }
  function sortByLabel() {
    setPreferences((current) => ({
      ...current,
      zones: [...current.zones].sort((left, right) => rowName(left, current.placeByZone[left], current.customLabels[left]).localeCompare(rowName(right, current.placeByZone[right], current.customLabels[right]))),
    }));
  }
  function sortByTime() {
    const reference = followingNow ? now : viewInstant;
    setPreferences((current) => {
      const homeOffset = offsetMinutes(reference, current.homeZone);
      return {
        ...current,
        zones: [...current.zones].sort((left, right) => (offsetMinutes(reference, left) - homeOffset) - (offsetMinutes(reference, right) - homeOffset)),
      };
    });
  }
  function renameZone(zone, label) {
    setPreferences((current) => {
      const customLabels = { ...current.customLabels };
      const cleaned = label.trim();
      if (cleaned) customLabels[zone] = cleaned;
      else delete customLabels[zone];
      return { ...current, customLabels };
    });
  }
  async function copySelection() {
    const heading = followingNow ? '' : `Chosen time: ${dateText(viewInstant, viewSourceZone)}, ${timeText(viewInstant, viewSourceZone)} ${zoneAbbreviation(viewInstant, viewSourceZone)} · ${locationName(viewSourceZone, viewSourcePlace)}\n`;
    const text = heading + preferences.zones.map((zone) => `${rowName(zone, preferences.placeByZone[zone], preferences.customLabels[zone])}: ${dateText(activeInstant, zone)}, ${timeText(activeInstant, zone)} ${zoneAbbreviation(activeInstant, zone)}`).join('\n');
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  return <Shell><main className="when-page">
    <dialog className="comparison-dialog" ref={comparisonDialog} onClick={(event) => event.target === event.currentTarget && comparisonDialog.current?.close()}>
      <form className="comparison-form" onSubmit={submitComparison}>
        <header><div><span>Time comparison</span><h2>Choose a time to compare</h2></div><button className="icon-button" type="button" onClick={() => comparisonDialog.current?.close()} aria-label="Close time comparison"><X size={17} /></button></header>
        <div className="comparison-fields"><label className="source-location"><span>Location or time zone</span><ZoneSearch id="source-zone" value={sourceQuery} onChange={setSourceQuery} onSelect={selectSourceZone} placeholder="City or time zone" label="Comparison location or time zone" /></label><label><span>Time</span><input type="time" value={sourceTime} onChange={(event) => changeSourceTime(event.target.value)} aria-label="Comparison time" required /></label><label><span>Date</span><input type="date" value={sourceDate} onChange={(event) => changeSourceDate(event.target.value)} aria-label="Comparison date" required /></label></div>
        <footer><button className="button ghost" type="button" onClick={() => comparisonDialog.current?.close()}>Cancel</button><button className="button primary" type="submit" disabled={!sourceDate || !sourceTime || sourceQuery !== locationName(sourceZone, sourcePlace)}>Compare time</button></footer>
      </form>
    </dialog>
    <dialog className="display-dialog" ref={displayDialog} onClick={(event) => event.target === event.currentTarget && displayDialog.current?.close()}>
      <form className="display-form" onSubmit={submitDisplaySettings}>
        <header><div><span>Display settings</span><h2>Choose what each row shows</h2></div><button className="icon-button" type="button" onClick={() => displayDialog.current?.close()} aria-label="Close display settings"><X size={17} /></button></header>
        <div className="display-form-body">
          <fieldset><legend>Row information</legend><div className="display-options">
            {[['showLabel', 'Place or custom label'], ['showRegion', 'Region or state'], ['showCountry', 'Country'], ['showAbbreviation', 'Timezone abbreviation'], ['showIanaZone', 'IANA timezone'], ['showUtcOffset', 'UTC offset'], ['showCurrentTime', 'Current local time'], ['showCurrentDate', 'Current local date']].map(([setting, text]) => <label key={setting}><input type="checkbox" checked={displayDraft[setting]} onChange={() => toggleDisplaySetting(setting)} /><span>{text}</span></label>)}
          </div></fieldset>
        </div>
        <footer><button className="button ghost" type="button" onClick={() => displayDialog.current?.close()}>Cancel</button><button className="button primary" type="submit">Save display settings</button></footer>
      </form>
    </dialog>
    <section className="toolbar" aria-label="Timeline controls">
      <button className="comparison-trigger" type="button" onClick={openComparison}><Clock3 size={15} />{followingNow ? 'Choose a time to compare' : 'Edit comparison time'}</button>
      <div className="toolbar-actions"><div className="segment" aria-label="Timeline banding"><button className={preferences.bandMode === 'workday' ? 'is-active' : ''} onClick={() => setPreferences((current) => ({ ...current, bandMode: 'workday' }))}>Workday</button><button className={preferences.bandMode === 'daylight' ? 'is-active' : ''} onClick={() => setPreferences((current) => ({ ...current, bandMode: 'daylight' }))}>Daylight</button></div><div className="segment" aria-label="Timeline increments"><button className={preferences.intervalMinutes === 30 ? 'is-active' : ''} onClick={() => setPreferences((current) => ({ ...current, intervalMinutes: 30 }))}>30 min</button><button className={preferences.intervalMinutes === 60 ? 'is-active' : ''} onClick={() => setPreferences((current) => ({ ...current, intervalMinutes: 60 }))}>60 min</button></div><button className="button ghost" onClick={goLive}><RotateCcw size={14} /> Now</button></div>
    </section>
    <section className="view-banner" aria-live="polite"><Clock3 size={15} /><strong>{isLive ? 'Live view' : 'Viewing chosen time'}</strong><span>{dateText(viewInstant, isLive ? preferences.homeZone : viewSourceZone)}, {timeText(viewInstant, isLive ? preferences.homeZone : viewSourceZone)} {zoneAbbreviation(viewInstant, isLive ? preferences.homeZone : viewSourceZone)} · {isLive ? rowName(preferences.homeZone, preferences.placeByZone[preferences.homeZone], preferences.customLabels[preferences.homeZone]) : locationName(viewSourceZone, viewSourcePlace)}</span>{!isLive && <button onClick={goLive}>Back to now</button>}</section>
    <section className="planner-panel">
      <div className="planner-topbar"><div className="zone-add"><ZoneSearch id="add-zone" value={zoneQuery} onChange={setZoneQuery} onSelect={addZone} excludedZones={preferences.zones} placeholder="Place or timezone" label="Add a place or timezone" addMark /></div><div className="date-stepper"><button className="icon-button" onClick={() => changeDay(-1)} aria-label="Previous day"><ChevronLeft size={17} /></button><strong>{dateText(viewInstant, preferences.homeZone)}</strong><button className="icon-button" onClick={() => changeDay(1)} aria-label="Next day"><ChevronRight size={17} /></button></div><div className="topbar-right"><div className="segment" aria-label="Sort rows"><button type="button" onClick={sortByLabel} title="Sort rows alphabetically"><ArrowDownAZ size={14} /> A–Z</button><button type="button" onClick={sortByTime} title="Sort rows by how far ahead or behind the home zone they are"><ArrowUpDown size={14} /> By time</button></div><button className="settings-button" onClick={openDisplaySettings}><Settings2 size={15} /> Display settings</button></div></div>
      <div className="zone-list">{(!followingNow || hoverIndex !== null || lockedIndex !== null) && <div className="comparison-band" style={{ '--band-index': activeIndex, '--slots': slots.length }} aria-hidden="true" />}{preferences.zones.map((zone) => <ZoneRow key={zone} zone={zone} place={preferences.placeByZone[zone]} customLabel={preferences.customLabels[zone]} display={preferences.display} isHome={zone === preferences.homeZone} displayInstant={activeInstant} clockInstant={now} slots={slots} intervalMinutes={preferences.intervalMinutes} bandMode={preferences.bandMode} activeIndex={activeIndex} currentIndex={currentIndex} lockedIndex={lockedIndex} dragging={draggedZone === zone} onHover={setHoverIndex} onLeave={() => setHoverIndex(null)} onLock={(index) => setLockedIndex((current) => current === index ? null : index)} onHome={() => setHomeZone(zone)} onRemove={() => removeZone(zone)} onRename={(label) => renameZone(zone, label)} onDragStart={(event) => { event.dataTransfer.effectAllowed = 'move'; setDraggedZone(zone); }} onDragEnd={() => setDraggedZone(null)} onDragOver={() => {}} onDrop={() => { if (draggedZone) reorderZone(draggedZone, zone); setDraggedZone(null); }} />)}</div>
      <footer className="planner-footer"><div className="footer-context"><span className="footer-hint">{lockedIndex === null ? 'Hover a time to compare · click to lock' : 'Selection locked across every row'}</span><div className="grid-legend" aria-label="Timeline colour key">{preferences.bandMode === 'workday' ? <><span><i className="legend-workday" />Workday</span><span><i className="legend-transition" />Morning / evening</span><span><i className="legend-night" />Night</span></> : <><span><i className="legend-daylight" />Daylight</span><span><i className="legend-twilight" />Civil twilight</span><span><i className="legend-solar-night" />Night</span><span><i className="legend-unavailable" />No location</span></>}<span><i className="legend-current" />Now</span></div></div><button className="copy-button" onClick={copySelection}><Copy size={14} /> {copied ? 'Copied' : 'Copy selected times'}</button></footer>
    </section>
  </main></Shell>;
}
