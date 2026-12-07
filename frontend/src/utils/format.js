/** Small display helpers shared across pages. */

export const ROLES = ['Student', 'Teacher', 'Faculty', 'Admin']

// The ten bachelor programmes the college runs, in the order it lists them.
// These strings are the values stored in every `department` column, so they
// must match `scripts/seed_data/curriculum.py` exactly — a mismatch shows up
// as a student whose department no dropdown can select.
export const DEPARTMENTS = [
  'BCSIT', 'BCA', 'BCS', 'BIT', 'BBA', 'B.Pharm',
  'B.Sc.MLT', 'B.Sc.Nursing', 'BPH', 'BNS',
]

// Full names, for headings and reports where the abbreviation is not enough.
export const DEPARTMENT_NAMES = {
  'BCSIT': 'Bachelor of Computer Systems & Information Technology',
  'BCA': 'Bachelor of Computer Applications',
  'BCS': 'Bachelor of Computer Science',
  'BIT': 'Bachelor of Information Technology',
  'BBA': 'Bachelor of Business Administration',
  'B.Pharm': 'Bachelor of Pharmacy',
  'B.Sc.MLT': 'B.Sc. Medical Laboratory Technology',
  'B.Sc.Nursing': 'B.Sc. Nursing',
  'BPH': 'Bachelor of Public Health',
  'BNS': 'Bachelor of Nursing Science (Oncology)',
}

// The school each programme sits under, for grouping in reports and headings.
export const FACULTY_OF_DEPARTMENT = {
  'BCSIT': 'Science & Technology',
  'BCA': 'Science & Technology',
  'BCS': 'Science & Technology',
  'BIT': 'Science & Technology',
  'BBA': 'Management',
  'B.Pharm': 'Health Sciences',
  'B.Sc.MLT': 'Health Sciences',
  'B.Sc.Nursing': 'Health Sciences',
  'BPH': 'Health Sciences',
  'BNS': 'Health Sciences',
}

// BNS is a three-year programme; every other one runs eight semesters. Forms
// build their semester dropdown from this, so a BNS student cannot be filed
// into a seventh semester that does not exist.
export const SEMESTERS_BY_DEPARTMENT = { BNS: 6 }
export const semestersFor = (dept) => SEMESTERS_BY_DEPARTMENT[dept] ?? 8
export const semesterOptions = (dept) =>
  Array.from({ length: semestersFor(dept) }, (_, i) => i + 1)
export const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
export const TIME_SLOTS = [
  '07:00 - 08:00', '08:00 - 09:00', '09:00 - 10:00',
  '10:15 - 11:15', '11:15 - 12:15', '12:15 - 13:15',
]
export const EXAM_TYPES = ['Internal 1', 'Internal 2', 'Practical', 'Semester']
export const COMPLAINT_CATEGORIES = [
  'Academic', 'Infrastructure', 'Hostel', 'Canteen', 'Library', 'Administration', 'Other',
]
export const COMPLAINT_STATUSES = ['Pending', 'In Progress', 'Resolved']
export const ATTENDANCE_THRESHOLD = 75

export function formatDate(value) {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function formatDateTime(value) {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleString('en-GB', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

/** YYYY-MM-DD, the shape the API expects for date fields. */
export function isoDate(date = new Date()) {
  return new Date(date).toISOString().slice(0, 10)
}

/** Value for a datetime-local input. */
export function isoDateTimeLocal(date = new Date()) {
  const d = new Date(date)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

export function initials(text = '') {
  return text.trim().slice(0, 2).toUpperCase() || '?'
}

/**
 * The colour a status wears, everywhere it appears.
 *
 * Semantic, not decorative — green means finished, amber means waiting, blue
 * means being worked on, crimson means refused or absent. The same mapping
 * drives the chart colours in `utils/palette.js`, so a bar and a pill for the
 * same status always agree.
 */
export function statusPillClass(status) {
  switch (status) {
    case 'Resolved':
    case 'Returned':
    case 'Present':
    case 'Published':
      return 'pill pill-ok'
    case 'In Progress':
    case 'Claimed':
      return 'pill pill-info'
    case 'Pending':
    case 'Open':
    case 'Draft':
      return 'pill pill-warn'
    case 'Absent':
    case 'Rejected':
      return 'pill pill-crimson'
    case 'Lost':
      return 'pill pill-amber'
    case 'Found':
      return 'pill pill-teal'
    case 'Closed':
      return 'pill pill-muted'
    default:
      return 'pill pill-muted'
  }
}

export function daysUntil(date) {
  const diff = Math.ceil((new Date(date) - new Date()) / 86400000)
  if (Number.isNaN(diff)) return ''
  if (diff < 0) return `${Math.abs(diff)}d overdue`
  if (diff === 0) return 'Due today'
  return `${diff}d left`
}
