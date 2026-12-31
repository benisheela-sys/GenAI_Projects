import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { WEEKDAYS } from '../dates.js'
import { Problem, useLoad } from '../ui.jsx'

export default function Hours() {
  const { data, error } = useLoad(() => api('/working-hours'), [])
  const [week, setWeek] = useState(null)
  const [message, setMessage] = useState({})
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!data) return
    setWeek(WEEKDAYS.map((_, i) => {
      const row = data.find((r) => r.weekday === i)
      return { open: !!row, from: row?.open_time.slice(0, 5) || '10:00', to: row?.close_time.slice(0, 5) || '19:00' }
    }))
  }, [data])

  const edit = (i, change) => {
    setMessage({})
    setWeek(week.map((d, n) => (n === i ? { ...d, ...change } : d)))
  }

  async function save(e) {
    e.preventDefault()
    const bad = week.findIndex((d) => d.open && d.from >= d.to)
    if (bad >= 0) return setMessage({ error: `${WEEKDAYS[bad]}: closing time must be after opening time.` })
    setBusy(true)
    try {
      await api('/working-hours', {
        method: 'PUT',
        body: week.flatMap((d, i) => (d.open ? [{ weekday: i, open_time: d.from, close_time: d.to }] : [])),
      })
      setMessage({ ok: 'Hours saved. Your booking page shows the new times.' })
    } catch (err) { setMessage({ error: err.message }) }
    setBusy(false)
  }

  return (
    <form onSubmit={save} className="max-w-2xl">
      <h1 className="text-4xl">Working hours</h1>
      <p className="mt-2 text-soft">Existing bookings stay even if you change these.</p>
      <div className="mt-4"><Problem>{error}</Problem></div>
      <ul className="mt-5 border-t-2 border-ink">
        {week?.map((d, i) => (
          <li key={i} className="flex min-h-17 flex-wrap items-center gap-x-4 gap-y-2 border-b border-rule py-2">
            <label className="flex min-h-11 w-40 items-center gap-3 text-lg font-semibold">
              <input type="checkbox" className="size-5 accent-leaf" checked={d.open} onChange={(e) => edit(i, { open: e.target.checked })} />
              {WEEKDAYS[i]}
            </label>
            {d.open ? (
              <span className="flex items-center gap-2">
                <input type="time" required aria-label={`${WEEKDAYS[i]} opens`} className="field w-auto" value={d.from} onChange={(e) => edit(i, { from: e.target.value })} />
                to
                <input type="time" required aria-label={`${WEEKDAYS[i]} closes`} className="field w-auto" value={d.to} onChange={(e) => edit(i, { to: e.target.value })} />
              </span>
            ) : <span className="text-soft">Closed</span>}
          </li>
        ))}
      </ul>
      <div className="mt-5 space-y-4">
        <Problem>{message.error}</Problem>
        {message.ok && <p role="status" className="font-semibold text-leaf">{message.ok}</p>}
        <button className="btn btn-main" disabled={busy || !week}>Save hours</button>
      </div>
    </form>
  )
}
