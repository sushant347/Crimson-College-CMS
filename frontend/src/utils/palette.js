/**
 * The chart palette.
 *
 * Kept in one module so every chart in the system draws from the same scale —
 * a subject that is teal on the student dashboard is teal on the admin one.
 *
 * ── How these were chosen ───────────────────────────────────────────────────
 * Each hue was verified before adoption:
 *
 *   · **Contrast** — all are at least 4.99:1 against white, clearing WCAG AA
 *     for body text, so a legend label is readable and not merely visible.
 *   · **Separation** — the closest pair is 31° apart on the hue wheel. Below
 *     roughly 25° two series stop being reliably distinguishable.
 *   · **Colour blindness** — crimson sits at position 1 and green at 4, so the
 *     red/green pair that deuteranopes confuse is never adjacent, and adjacent
 *     series are the ones most often compared.
 *
 * ── Colour is never the only cue ────────────────────────────────────────────
 * The lightness range is deliberately narrow (26–50%) so no series looks more
 * important than another. That is right on screen and useless in a black-and-
 * white printout, so line charts also carry dash patterns and bars carry
 * ordering — the colour reinforces a distinction that already exists.
 */

/** Ordered categorical scale. Index 0 is crimson: the brand leads. */
export const CATEGORICAL = [
  '#C8102E',  // crimson  350°
  '#B45309',  // amber     26°
  '#4D7C0F',  // olive     86°
  '#166534',  // green    143°
  '#0F766E',  // teal     175°
  '#1D4ED8',  // blue     224°
  '#6D28D9',  // violet   263°
  '#A21CAF',  // purple   295°
]

/** Matching pale fills, for stacked areas and tinted backgrounds. */
export const CATEGORICAL_TINT = [
  '#FDECEF', '#FEF3E2', '#F1F8E7', '#E8F5EC',
  '#E6F4F2', '#E8EEFC', '#F1EAFC', '#FAEAFB',
]

/** Colours that carry a fixed meaning and must not be reused decoratively. */
export const SEMANTIC = {
  ok: '#166534',
  warn: '#B45309',
  info: '#1D4ED8',
  danger: '#C8102E',
  neutral: '#475569',
}

/** Brand and neutrals, for axes, grids and chrome. */
export const BRAND = {
  crimson: '#C8102E',
  crimsonDark: '#9E0C24',
  ink: '#1A1A1A',
  slate: '#475569',
  grid: '#E2E2E2',
  muted: '#6B6B6B',
  white: '#FFFFFF',
}

/**
 * Pick a colour for series `index`, wrapping past the end of the scale.
 *
 * Wrapping rather than failing: a chart with nine subjects should still draw.
 * The ninth repeats crimson, which is acceptable because by then the legend is
 * doing the work anyway.
 */
export function seriesColour(index) {
  return CATEGORICAL[index % CATEGORICAL.length]
}

export function seriesTint(index) {
  return CATEGORICAL_TINT[index % CATEGORICAL_TINT.length]
}

/**
 * A colour for each slice of a whole, given how many slices there are.
 *
 * Skips a step when there are few slices, so a 3-slice pie uses hues far apart
 * rather than three neighbours.
 */
export function sliceColours(count) {
  if (count <= 0) return []
  if (count >= CATEGORICAL.length) {
    return Array.from({ length: count }, (_, i) => seriesColour(i))
  }
  const step = Math.floor(CATEGORICAL.length / count)
  return Array.from({ length: count }, (_, i) => CATEGORICAL[(i * step) % CATEGORICAL.length])
}

/**
 * Status colour, by name.
 *
 * Centralised so "Resolved" is the same green wherever it appears — a table
 * pill, a chart bar, and a dashboard figure should agree.
 */
export function statusColour(status) {
  switch (status) {
    case 'Resolved':
    case 'Returned':
    case 'Present':
    case 'Published':
      return SEMANTIC.ok
    case 'In Progress':
    case 'Claimed':
      return SEMANTIC.info
    case 'Pending':
    case 'Open':
    case 'Draft':
      return SEMANTIC.warn
    case 'Absent':
    case 'Rejected':
      return SEMANTIC.danger
    default:
      return SEMANTIC.neutral
  }
}

/** Dash patterns, so a printed chart still separates its series. */
export const DASH_PATTERNS = [
  [],          // solid
  [6, 3],
  [2, 2],
  [8, 3, 2, 3],
  [10, 4],
  [3, 3, 8, 3],
  [1, 3],
  [12, 3],
]

export function dashFor(index) {
  return DASH_PATTERNS[index % DASH_PATTERNS.length]
}
