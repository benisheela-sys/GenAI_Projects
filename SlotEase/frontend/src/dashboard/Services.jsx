import { useState } from 'react'
import { api } from '../api.js'
import { rupees } from '../dates.js'
import { Field, Problem, useLoad } from '../ui.jsx'

export default function Services() {
  const { data, error, reload } = useLoad(() => api('/services'), [])
  const [editing, setEditing] = useState(null) // a service, 'new', or null
  const [problem, setProblem] = useState('')

  async function remove(s) {
    if (!window.confirm(`Remove ${s.name}? Customers can no longer book it. Existing bookings stay.`)) return
    setProblem('')
    try {
      await api(`/services/${s.id}`, { method: 'DELETE' })
      if (editing?.id === s.id) setEditing(null)
      reload()
    } catch (e) { setProblem(e.message) }
  }
  const close = () => { setEditing(null); reload() }

  return (
    <div className="max-w-3xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-4xl">Services</h1>
        <button className="btn btn-main" onClick={() => setEditing('new')}>Add service</button>
      </div>
      <div className="mt-4"><Problem>{problem || error}</Problem></div>
      {editing === 'new' && <Form onClose={close} />}
      {data?.length === 0 && editing !== 'new' && (
        <p className="mt-6 border-y border-rule py-10">Add your first service. Customers can book as soon as you do.</p>
      )}
      <ul className="mt-5 border-t-2 border-ink">
        {data?.map((s) => (editing?.id === s.id
          ? <li key={s.id}><Form service={s} onClose={close} /></li>
          : (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-rule py-3">
              <div>
                <p className="text-lg font-semibold">{s.name}</p>
                <p className="text-soft">{s.duration_min} min, {rupees(s.price)}</p>
              </div>
              <div className="flex gap-2">
                <button className="btn btn-line" onClick={() => setEditing(s)}>Edit</button>
                <button className="btn btn-line text-rose" onClick={() => remove(s)}>Remove</button>
              </div>
            </li>
          )))}
      </ul>
    </div>
  )
}

function Form({ service, onClose }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(e) {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    try {
      await api(service ? `/services/${service.id}` : '/services', {
        method: service ? 'PUT' : 'POST',
        body: { name: f.name, duration_min: +f.duration_min, price: +f.price },
      })
      onClose()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={save} className="my-4 space-y-4 bg-mist p-5">
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
        <Field label="Service" name="name" defaultValue={service?.name} minLength={2} maxLength={80} autoFocus required />
        <Field label="Minutes" name="duration_min" type="number" min="5" max="480" defaultValue={service?.duration_min ?? 30} required />
        <Field label="Price (Rs)" name="price" type="number" min="0" max="1000000" defaultValue={service?.price} required />
      </div>
      <Problem>{error}</Problem>
      <div className="flex gap-2">
        <button className="btn btn-main" disabled={busy}>{service ? 'Save changes' : 'Save service'}</button>
        <button type="button" className="btn btn-line" onClick={onClose}>Close</button>
      </div>
    </form>
  )
}
