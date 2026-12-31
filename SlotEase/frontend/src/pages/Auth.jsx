import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { api, auth } from '../api.js'
import { Field, Problem } from '../ui.jsx'

function AuthForm({ title, path, button, goTo, children, footer }) {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (auth.get() && !busy) return <Navigate to="/dashboard" replace />

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = Object.fromEntries(new FormData(e.currentTarget))
      const { token } = await api(path, { method: 'POST', body })
      auth.set(token)
      navigate(goTo)
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto max-w-sm px-5 py-10">
      <Link to="/" className="text-xl font-bold">SlotEase</Link>
      <h1 className="mb-6 mt-10 text-3xl">{title}</h1>
      <form onSubmit={submit} className="space-y-4">
        {children}
        <Problem>{error}</Problem>
        <button className="btn btn-main w-full" disabled={busy}>{button}</button>
      </form>
      <p className="mt-6 text-soft">{footer}</p>
    </main>
  )
}

const link = 'font-semibold text-leaf underline'

export const Login = () => (
  <AuthForm title="Log in" path="/auth/login" button="Log in" goTo="/dashboard"
    footer={<>New here? <Link className={link} to="/register">Create a booking page</Link></>}>
    <Field label="Email" name="email" type="email" autoComplete="email" required />
    <Field label="Password" name="password" type="password" autoComplete="current-password" required />
  </AuthForm>
)

export const Register = () => (
  <AuthForm title="Create your booking page" path="/auth/register" button="Create booking page"
    goTo="/dashboard/services"
    footer={<>Already have one? <Link className={link} to="/login">Log in</Link></>}>
    <Field label="Business name" name="business_name" minLength={2} maxLength={80} required />
    <Field label="Mobile number" hint="customers will see this" name="phone" type="tel" autoComplete="tel" required />
    <Field label="Email" name="email" type="email" autoComplete="email" required />
    <Field label="Password" hint="8 or more characters" name="password" type="password"
      minLength={8} autoComplete="new-password" required />
  </AuthForm>
)
