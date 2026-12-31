// Days travel as "2026-10-10" strings. All times are shown in Indian time,
// whatever the phone's own time zone is.
const TZ = 'Asia/Kolkata'

export const today = () => new Date().toLocaleDateString('en-CA', { timeZone: TZ })

export function addDays(day, n) {
  const d = new Date(`${day}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

/** 0 = Monday ... 6 = Sunday, same as the backend */
export const weekday = (day) => (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export const formatDay = (day, options = { weekday: 'short', day: 'numeric', month: 'short' }) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString('en-IN', { timeZone: 'UTC', ...options })

export const formatTime = (iso) =>
  new Date(iso).toLocaleTimeString('en-IN', { timeZone: TZ, hour: 'numeric', minute: '2-digit' })

/** Minutes since midnight, Indian time */
export function minutesOf(iso) {
  const [h, m] = new Date(iso)
    .toLocaleTimeString('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit' }).split(':')
  return h * 60 + +m
}

export const dayOf = (iso) => new Date(iso).toLocaleDateString('en-CA', { timeZone: TZ })
export const rupees = (n) => `Rs ${n.toLocaleString('en-IN')}`
