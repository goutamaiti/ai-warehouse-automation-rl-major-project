/** 75 as "1:15", 4000 as "1:06:40". */
export function clock(seconds) {
  const whole = Math.max(0, Math.round(seconds));
  const [h, m, s] = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  const two = (n) => String(n).padStart(2, '0');
  return h ? `${h}:${two(m)}:${two(s)}` : `${m}:${two(s)}`;
}

/** 95 minutes as "1 h 35 min". */
export function duration(minutes) {
  const [h, m] = [Math.floor(minutes / 60), Math.round(minutes % 60)];
  return h ? `${h} h ${m} min` : `${m} min`;
}
