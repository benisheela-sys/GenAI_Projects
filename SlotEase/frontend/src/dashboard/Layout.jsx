import { useState } from 'react'
import { NavLink, Navigate, Outlet } from 'react-router-dom'
import { api, auth } from '../api.js'
import { Problem, useLoad } from '../ui.jsx'

const TABS = [['/dashboard', 'Day'], ['/dashboard/week', 'Week'],
  ['/dashboard/services', 'Services'], ['/dashboard/hours', 'Hours']]

export default function Layout() {
  if (!auth.get()) return <Navigate to="/login" replace />
  return <Shell />
}

function Shell() {
  const { data: business, error } = useLoad(() => api('/me'), [])
  const [copied, setCopied] = useState(false)
  const url = business && `${window.location.origin}/${business.slug}`

  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      window.prompt('Copy your booking link', url)
    }
  }

  function logOut() {
    auth.clear()
    window.location.assign('/login')
  }

  return (
    <>
      <header className="bg-ink text-white">
        <div className="mx-auto max-w-6xl px-5 pt-5">
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
            <p className="text-2xl font-bold">{business?.name || 'SlotEase'}</p>
            {business && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
                <a href={url} target="_blank" rel="noreferrer" className="py-1 underline">Open booking page</a>
                <button onClick={copy} className="py-1 underline">{copied ? 'Link copied' : 'Copy booking link'}</button>
                <button onClick={logOut} className="py-1 underline">Log out</button>
              </div>
            )}
          </div>
          <nav className="mt-4 flex gap-1 overflow-x-auto">
            {TABS.map(([to, label]) => (
              <NavLink key={to} to={to} end className={({ isActive }) =>
                `shrink-0 rounded-t-md px-4 py-2.5 font-semibold -outline-offset-2 ${isActive ? 'bg-white text-ink' : 'text-white/80 hover:text-white'}`}>
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-5 pb-16 pt-7">
        <Problem>{error}</Problem>
        {business && <Outlet context={business} />}
      </main>
    </>
  )
}
