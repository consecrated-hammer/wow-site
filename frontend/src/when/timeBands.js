import { getPosition } from 'suncalc';

const SOLAR_COLOURS = {
  daylight: 'var(--solar-daylight)',
  twilight: 'var(--solar-twilight)',
  night: 'var(--solar-night)',
};

export function workdayState(hour) {
  if (hour >= 8 && hour < 18) return 'day';
  if ((hour >= 6 && hour < 8) || (hour >= 18 && hour < 22)) return 'transition';
  return 'night';
}

export function solarState(instant, location) {
  const altitude = getPosition(instant, location.latitude, location.longitude).altitude;
  if (altitude >= 0) return 'daylight';
  if (altitude >= -6) return 'twilight';
  return 'night';
}

// Sample at one-minute resolution so sunrise and twilight transitions can begin
// within an hour/half-hour cell instead of being rounded to its edge.
export function solarBackground(slotStart, intervalMinutes, location) {
  const states = Array.from({ length: intervalMinutes }, (_, minute) =>
    solarState(new Date(slotStart.getTime() + (minute + 0.5) * 60_000), location));

  const runs = [];
  states.forEach((state, index) => {
    const previous = runs.at(-1);
    if (previous?.state === state) previous.end = index + 1;
    else runs.push({ state, start: index, end: index + 1 });
  });

  if (runs.length === 1) return `linear-gradient(${SOLAR_COLOURS[runs[0].state]}, ${SOLAR_COLOURS[runs[0].state]})`;

  const stops = runs.flatMap((run) => {
    const start = (run.start / intervalMinutes) * 100;
    const end = (run.end / intervalMinutes) * 100;
    return [`${SOLAR_COLOURS[run.state]} ${start}%`, `${SOLAR_COLOURS[run.state]} ${end}%`];
  });
  return `linear-gradient(to right, ${stops.join(', ')})`;
}
