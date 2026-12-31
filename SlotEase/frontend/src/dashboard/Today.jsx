import { useState } from 'react'
import { useOutletContext, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import { addDays, formatDay, formatTime, rupees, today } from '../dates.js'
import { Problem, useLoad } from '../ui.jsx'

const LABEL = { booked: 'Booked', completed: 'Completed', no_show: 'No-show', cancelled: 'Cancelled' }

export default function Today() {
  const business = useOutletContext()
  const [params, setParams] = useSearchParams()
  const asked = params.get('date')
  const day = /^\d{4}-\d\d-\d\d$/.test(asked) ? asked : today()
  const list = useLoad(() => api(`/appointments?date=${day}`), [day])
  const stats = useLoad(() => api(`/stats?month=${day.slice(0, 7)}`), [day.slice(0, 7)])
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')

  const go = (d) => setParams(d === today() ? {} : { date: d })
  const rows = list.data || []
  const live = rows.filter((r) => r.status !== 'cancelled')
  const missed = live.filter((r) => r.status === 'no_show')
  const revenue = live.reduce((sum, r) => sum + (r.status === 'no_show' ? 0 : r.price), 0)

  async function mark(row, status) {
    if (status === 'cancelled' && !window.confirm(
      `Cancel ${row.customer} at ${formatTime(row.start_time)}? The time becomes free for others.`)) return
    setBusyId(row.id)
    setError('')
    try {
      await api(`/appointments/${row.id}`, { method: 'PATCH', body: { status } })
    } catch (e) {
      setError(e.message)
    }
    await Promise.all([list.reload(), stats.reload()])
    setBusyId(null)
  }

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-4xl">{day === today() && 'Today, '}{formatDay(day)}</h1>
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-line" onClick={() => go(addDays(day, -1))}>Previous</button>
          {day !== today() && <button className="btn btn-line" onClick={() => go(today())}>Today</button>}
          <button className="btn btn-line" onClick={() => go(addDays(day, 1))}>Next</button>
          <input type="date" aria-label="Go to date" className="field w-auto" value={day}
            onChange={(e) => e.target.value && go(e.target.value)} />
        </div>
      </div>

      <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-1 text-lg">
        <Fact label={live.length === 1 ? 'booking' : 'bookings'} value={live.length} />
        <Fact label={missed.length === 1 ? 'no-show' : 'no-shows'} value={missed.length} />
        <Fact label="estimated" value={rupees(revenue)} />
      </dl>

      <div className="mt-5 space-y-3">
        <Problem>{error || list.error}</Problem>
      </div>

      {list.data && !rows.length && (
        <div className="mt-6 border-y border-rule py-10">
          <p className="text-xl font-semibold">No appointments on {formatDay(day)}</p>
          <p className="mt-1 text-soft">Share your booking link on WhatsApp, or add phone bookings yourself from{' '}
            <a className="text-leaf underline" href={`/${business.slug}`} target="_blank" rel="noreferrer">your booking page</a>.</p>
        </div>
      )}

      {rows.length > 0 && <ul className={`mt-5 border-t-2 border-ink ${list.loading && !busyId ? 'opacity-50' : ''}`}>
        {rows.map((r) => (
          <li key={r.id} className="grid grid-cols-[5.5rem_1fr] gap-x-3 gap-y-3 border-b border-rule py-3 md:grid-cols-[6rem_1fr_auto] md:items-center">
            <div>
              <p className="text-lg font-bold">{formatTime(r.start_time)}</p>
              <p className="text-sm text-soft">to {formatTime(r.end_time)}</p>
            </div>
            <div className={r.status === 'cancelled' ? 'text-soft line-through' : ''}>
              <p className="text-lg font-semibold">{r.customer}</p>
              <p className="text-soft">{r.service}, {rupees(r.price)}</p>
            </div>
            <div className="col-start-2 flex flex-wrap items-center gap-2 md:col-start-3">
              {r.status === 'booked' ? (
                <>
                  <a className="btn btn-line" href={r.whatsapp_url} target="_blank" rel="noreferrer"
                    aria-label={`WhatsApp ${r.customer}`}>WhatsApp</a>
                  <button className="btn btn-line" disabled={busyId === r.id} onClick={() => mark(r, 'cancelled')}>Cancel</button>
                  <button className="btn btn-line text-rose" disabled={busyId === r.id} onClick={() => mark(r, 'no_show')}>No-show</button>
                  <button className="btn btn-main" disabled={busyId === r.id} onClick={() => mark(r, 'completed')}>Complete</button>
                </>
              ) : (
                <>
                  <span className={`font-semibold ${{ completed: 'text-leaf', no_show: 'text-rose' }[r.status] || 'text-soft'}`}>{LABEL[r.status]}</span>
                  <button className="min-h-11 px-2 text-soft underline" disabled={busyId === r.id} onClick={() => mark(r, 'booked')}>Undo</button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>}

      {stats.data && (
        <section className="mt-10 bg-mist p-5">
          <h2 className="text-xl">{formatDay(`${stats.data.month}-01`, { month: 'long', year: 'numeric' })}</h2>
          <dl className="mt-2 flex flex-wrap gap-x-8 gap-y-1 text-lg">
            <Fact label="bookings" value={stats.data.bookings} />
            <Fact label="no-show rate" value={`${stats.data.no_show_rate}%`} />
            <Fact label="estimated" value={rupees(stats.data.revenue_estimate)} />
            {stats.data.busiest_day && <Fact label="is the busiest day" value={stats.data.busiest_day} />}
          </dl>
        </section>
      )}
    </>
  )
}

const Fact = ({ label, value }) => (
  <div className="flex flex-row-reverse gap-1.5"><dt className="text-soft">{label}</dt><dd className="font-bold">{value}</dd></div>
)
