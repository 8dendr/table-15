// All outputs are local render coordinates. No hardware command representation.
export const deg = 180 / Math.PI
export const lerp = (a, b, u) => a + (b - a) * u
export const clamp = u => Math.min(1, Math.max(0, u))
export const smooth = u => u * u * (3 - 2 * u)
export function angles(sample, limits) {
  const q = sample.q ?? sample.degrees.map(x => x / deg)
  return [...q, lerp(...limits[5], sample.opening)]
}
export function interpolate(from, to, u) {
  return from.map((v, i) => lerp(v, to[i], smooth(clamp(u))))
}
export function replay(frames, progress) {
  const n = clamp(progress) * (frames.length - 1)
  const i = Math.min(Math.floor(n), frames.length - 2)
  return { q: interpolate(frames[i], frames[i + 1], n - i), index: Math.round(n) }
}
// Hold endpoints briefly so a low frame rate cannot visually skip a stop.
export function sweep(reference, limits, progress, only = null) {
  const count = only == null ? limits.length : 1
  const p = clamp(progress) * count
  const i = Math.min(Math.floor(p), count - 1)
  const j = only ?? i
  const u = p - i
  const q = [...reference]
  const [lo, hi] = limits[j]
  if (u < .22) q[j] = lerp(reference[j], lo, smooth(clamp(u / .18)))
  else if (u < .82) q[j] = lerp(lo, hi, smooth(clamp((u - .22) / .56)))
  else q[j] = lerp(hi, reference[j], smooth(clamp((u - .82) / .18)))
  return {q, index:j}
}
