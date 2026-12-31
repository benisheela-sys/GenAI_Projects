import { useCallback, useEffect, useRef, useState } from 'react'

export function Problem({ children }) {
  if (!children) return null
  return (
    <p role="alert" className="border-l-4 border-rose bg-rose/5 px-3 py-2 text-rose">{children}</p>
  )
}

export function Field({ label, hint, ...input }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">
        {label} {hint && <span className="font-normal text-soft">({hint})</span>}
      </span>
      <input className="field" {...input} />
    </label>
  )
}

/** Runs an async loader when deps change, and ignores answers that arrive too late. */
export function useLoad(loader, deps) {
  const [state, setState] = useState({ data: null, error: '', loading: true })
  const latest = useRef(0)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(async () => {
    const run = ++latest.current
    setState((s) => ({ ...s, error: '', loading: true }))
    try {
      const data = await loader()
      if (run === latest.current) setState({ data, error: '', loading: false })
    } catch (e) {
      if (run === latest.current) setState({ data: null, error: e.message, loading: false })
    }
  }, deps)
  useEffect(() => { load() }, [load])
  return { ...state, reload: load }
}
