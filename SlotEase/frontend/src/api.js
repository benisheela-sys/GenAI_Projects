const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const KEY = 'slotease_token'

export const auth = {
  get: () => localStorage.getItem(KEY),
  set: (token) => localStorage.setItem(KEY, token),
  clear: () => localStorage.removeItem(KEY),
}

/** Calls the backend. Failures throw an Error with .code (e.g. SLOT_TAKEN) and .status. */
export async function api(path, { method = 'GET', body } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  // Public pages never need the owner's token.
  const token = path.startsWith('/public/') ? null : auth.get()
  if (token) headers.Authorization = `Bearer ${token}`

  let res
  try {
    res = await fetch(BASE + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw Object.assign(new Error('Cannot reach the server. Check your connection and try again.'),
      { code: 'OFFLINE' })
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (res.ok) return data
  if (res.status === 401 && token) {
    auth.clear()
    window.location.assign('/login')
  }
  throw Object.assign(new Error(data?.message || 'Something went wrong. Please try again.'),
    { code: data?.error, status: res.status })
}
