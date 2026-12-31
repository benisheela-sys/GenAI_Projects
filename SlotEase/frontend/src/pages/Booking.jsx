import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api.js'
import { addDays, formatDay, formatTime, minutesOf, rupees, today, weekday } from '../dates.js'
import { Field, Problem, useLoad } from '../ui.jsx'

const PARTS = [
  ['Morning', 0, 12 * 60],
  ['Afternoon', 12 * 60, 17 * 60],
  ['Evening', 17 * 60, 24 * 60],
]

export default function Booking() {
  const { slug } = useParams()
  const base = `/public/${encodeURIComponent(slug)}`
  const page = useLoad(async () => {
    const [shop, services] = await Promise.all([api(base), api(`${base}/services`)])
    return { shop, services }
  }, [base])
  const [done, setDone] = useState(null)

  useEffect(() => {
    if (page.data) document.title = `Book at ${page.data.shop.name}`
    return () => { document.title = 'SlotEase' }
  }, [page.data])

  if (page.error) return <main className="mx-auto max-w-lg p-5 pt-16"><Problem>{page.error}</Problem></main>
  if (!page.data) return <p className="p-8 text-center text-soft">Loading…</p>
  const { shop, services } = page.data

  return (
    <div className="min-h-dvh pb-16">
      <header className="bg-ink text-white">
        <div className="mx-auto max-w-lg px-5 pb-6 pt-8">
          <h1 className="text-4xl">{shop.name}</h1>
          <p className="mt-1 text-white/80">
            Questions? Call <a className="underline" href={`tel:+91${shop.phone}`}>{shop.phone}</a>
          </p>
        </div>
      </header>
      <main className="mx-auto max-w-lg px-5">
        {done
          ? <Confirmed booking={done} shop={shop} onAgain={() => setDone(null)} />
          : services.length
            ? <Picker base={base} shop={shop} services={services} onDone={setDone} />
            : <p className="py-10">{shop.name} has not added any services yet. Please call to book.</p>}
      </main>
    </div>
  )
}

function Picker({ base, shop, services, onDone }) {
  const days = Array.from({ length: Math.min(28, shop.max_days_ahead) }, (_, i) => addDays(today(), i))
  const isOpen = (d) => shop.open_weekdays.includes(weekday(d))
  const [service, setService] = useState(null)
  const [day, setDay] = useState(days.find(isOpen))
  const [slot, setSlot] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const formRef = useRef(null)

  const free = useLoad(
    async () => (service && day
      ? (await api(`${base}/slots?service_id=${service.id}&date=${day}`)).slots : null),
    [base, service, day])

  useEffect(() => {
    if (slot) formRef.current?.scrollIntoView({ block: 'nearest' })
  }, [slot])

  function change(setter, value) {
    setter(value)
    setSlot(null)
    setError('')
  }

  async function submit(e) {
    e.preventDefault()
    const { name, phone, email } = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    setError('')
    try {
      onDone(await api(`${base}/bookings`, {
        method: 'POST',
        body: { service_id: service.id, start_time: slot, name, phone, email: email || null },
      }))
      window.scrollTo(0, 0)
    } catch (err) {
      setError(err.message)
      setBusy(false)
      if (['SLOT_TAKEN', 'SLOT_NOT_OFFERED'].includes(err.code)) {
        setSlot(null)
        free.reload()
      }
    }
  }

  if (!day) return <p className="py-10">Online booking is closed right now. Please call to book.</p>

  return (
    <>
      <section className="pt-7">
        <h2 className="mb-2 text-xl">Choose a service</h2>
        <div className="border-t border-rule">
          {services.map((s) => (
            <button key={s.id} aria-pressed={service?.id === s.id} onClick={() => change(setService, s)}
              className="flex min-h-14 w-full items-center justify-between gap-4 border-b border-rule px-3 text-left hover:bg-mist aria-pressed:bg-marigold">
              <span><b className="font-semibold">{s.name}</b> <span className="opacity-75">{s.duration_min} min</span></span>
              <span className="shrink-0">{rupees(s.price)}</span>
            </button>
          ))}
        </div>
      </section>

      {service && (
        <section className="pt-8">
          <h2 className="mb-2 text-xl">Choose a day</h2>
          <div className="-mx-5 flex gap-2 overflow-x-auto px-5 pb-3 pt-1">
            {days.map((d) => (
              <button key={d} disabled={!isOpen(d)} aria-pressed={d === day} onClick={() => change(setDay, d)}
                aria-label={formatDay(d) + (isOpen(d) ? '' : ', closed')}
                className="w-15 shrink-0 overflow-hidden rounded-md border border-rule text-center leading-tight hover:border-ink aria-pressed:border-ink aria-pressed:bg-marigold disabled:opacity-40">
                <span className="block bg-mist py-1 text-sm">{formatDay(d, { weekday: 'short' })}</span>
                <span className="block pt-1.5 text-2xl font-bold">{+d.slice(8)}</span>
                <span className="block pb-1.5 text-sm">{formatDay(d, { month: 'short' })}</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {service && (
        <section className="pt-6" aria-busy={free.loading}>
          <h2 className="mb-2 text-xl">Choose a time</h2>
          <div className="space-y-3">
            <Problem>{!slot && error}</Problem>
            <Problem>{free.error}</Problem>
          </div>
          {!free.data && free.loading && <p className="text-soft">Finding free times…</p>}
          {free.data?.length === 0 && <p>No free times on {formatDay(day)}. Try another day.</p>}
          <div className={free.loading ? 'opacity-50' : ''}>
            {PARTS.map(([label, from, to]) => {
              const times = (free.data || []).filter((t) => minutesOf(t) >= from && minutesOf(t) < to)
              return times.length > 0 && (
                <div key={label} className="border-t border-rule py-3 first:mt-1">
                  <h3 className="mb-2 font-medium text-soft">{label}</h3>
                  <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
                    {times.map((t) => (
                      <button key={t} disabled={free.loading} aria-pressed={t === slot} onClick={() => { setSlot(t); setError('') }}
                        className="min-h-11 rounded-md border border-rule font-medium hover:border-ink aria-pressed:border-ink aria-pressed:bg-marigold">
                        {formatTime(t)}
                      </button>
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {service && (
        // Stays in the page while hidden, so a "slot taken" error does not wipe the details typed.
        <form ref={formRef} onSubmit={submit} hidden={!slot} className="space-y-4 border-t-2 border-ink pb-4 pt-5">
          <h2 className="text-xl">Your details</h2>
          <Field label="Name" name="name" autoComplete="name" minLength={2} maxLength={80} required />
          <Field label="Mobile number" name="phone" type="tel" autoComplete="tel" required />
          <Field label="Email" hint="optional, for a confirmation" name="email" type="email" autoComplete="email" />
          <Problem>{slot && error}</Problem>
          <button className="btn btn-main min-h-13 w-full text-lg" disabled={busy}>
            {busy ? 'Booking…' : slot && `Book ${formatDay(day)}, ${formatTime(slot)}`}
          </button>
        </form>
      )}
    </>
  )
}

function Confirmed({ booking, shop, onAgain }) {
  return (
    <section className="pt-8" role="status">
      <h2 className="text-3xl">You are booked</h2>
      <div className="mt-5 bg-marigold p-5">
        <p className="text-3xl font-bold leading-tight">
          {formatDay(booking.start_time.slice(0, 10), { weekday: 'long', day: 'numeric', month: 'long' })}
        </p>
        <p className="text-2xl">{formatTime(booking.start_time)} to {formatTime(booking.end_time)}</p>
        <p className="mt-3">{booking.service} at {shop.name}</p>
        <p>Reference {booking.booking_id}</p>
      </div>
      <p className="mt-4">Take a screenshot to keep these details. To change the booking, call {shop.phone}.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <a className="btn btn-main" href={booking.whatsapp_url} target="_blank" rel="noreferrer">Send to {shop.name} on WhatsApp</a>
        <button className="btn btn-line" onClick={onAgain}>Book another</button>
      </div>
    </section>
  )
}
