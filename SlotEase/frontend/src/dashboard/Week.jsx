import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api.js'
import { addDays, dayOf, formatDay, formatTime, minutesOf, today, weekday } from '../dates.js'
import { Problem, useLoad } from '../ui.jsx'

const PX = 1.5 // height of one minute
const LOOK = {
  booked: 'bg-marigold text-ink',
  completed: 'bg-leaf text-white',
  no_show: 'border border-rose bg-white text-rose',
}

export default function Week() {
  const [monday, setMonday] = useState(() => addDays(today(), -weekday(today())))
  const days = Array.from({ length: 7 }, (_, i) => addDays(monday, i))
  const { data, error, loading } = useLoad(() => api(`/appointments?date=${monday}&days=7`), [monday])
  const hours = useLoad(() => api('/working-hours'), [])

  const rows = (data || []).filter((r) => r.status !== 'cancelled')
  const clock = (t) => +t.slice(0, 2) * 60 + +t.slice(3, 5)
  // Show the working day, stretched if an appointment falls outside it.
  const starts = [...(hours.data || []).map((h) => clock(h.open_time)), ...rows.map((r) => minutesOf(r.start_time))]
  const ends = [...(hours.data || []).map((h) => clock(h.close_time)), ...rows.map((r) => minutesOf(r.end_time))]
  const from = Math.floor((starts.length ? Math.min(...starts) : 600) / 60)
  const to = Math.ceil((ends.length ? Math.max(...ends) : 1140) / 60)
  const lines = Array.from({ length: to - from }, (_, i) => from + i)

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-4xl">{formatDay(monday, { day: 'numeric', month: 'short' })} to {formatDay(days[6], { day: 'numeric', month: 'short' })}</h1>
        <div className="flex gap-2">
          <button className="btn btn-line" onClick={() => setMonday(addDays(monday, -7))}>Previous</button>
          <button className="btn btn-line" onClick={() => setMonday(addDays(today(), -weekday(today())))}>This week</button>
          <button className="btn btn-line" onClick={() => setMonday(addDays(monday, 7))}>Next</button>
        </div>
      </div>
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1">
        {[['booked', 'Booked'], ['completed', 'Completed'], ['no_show', 'No-show']].map(([k, label]) => (
          <span key={k} className="flex items-center gap-2"><i className={`size-4 ${LOOK[k]}`} />{label}</span>
        ))}
      </p>
      <Problem>{error}</Problem>

      <div className={`mt-4 overflow-x-auto ${loading ? 'opacity-50' : ''}`}>
        <div className="grid min-w-240 grid-cols-[3.5rem_repeat(7,1fr)]">
          <span className="border-b-2 border-ink" />
          {days.map((d) => (
            <Link key={d} to={`/dashboard?date=${d}`}
              className={`border-b-2 border-ink px-2 py-1.5 font-semibold -outline-offset-2 hover:underline ${d === today() ? 'bg-ink text-white' : ''}`}>
              {formatDay(d, { weekday: 'short', day: 'numeric' })}
            </Link>
          ))}
          <div>
            {lines.map((h) => (
              <div key={h} style={{ height: 60 * PX }} className="pt-1 text-sm text-soft">{h % 12 || 12} {h < 12 ? 'am' : 'pm'}</div>
            ))}
          </div>
          {days.map((d) => (
            <div key={d} className="relative border-l border-rule">
              {lines.map((h) => <div key={h} style={{ height: 60 * PX }} className="border-b border-rule/70" />)}
              {rows.filter((r) => dayOf(r.start_time) === d).map((r) => {
                const start = minutesOf(r.start_time)
                const length = (new Date(r.end_time) - new Date(r.start_time)) / 60000
                return (
                  <div key={r.id} title={`${formatTime(r.start_time)} ${r.customer}, ${r.service}`}
                    style={{ top: (start - from * 60) * PX + 1, height: length * PX - 2 }}
                    className={`absolute inset-x-1 overflow-hidden px-1.5 pt-0.5 text-sm leading-tight ${LOOK[r.status]}`}>
                    <b className="block truncate font-semibold">{r.customer}</b>
                    {length >= 30 && <span className="block truncate">{r.service}</span>}
                  </div>
                )
              })}
            </div>
          ))}
        </div>
      </div>
    </>
  )
}
