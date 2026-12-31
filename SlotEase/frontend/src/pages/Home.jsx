import { Link } from 'react-router-dom'

const PAGE = [
  ['5:00', null],
  ['5:30', 'Karthik S, Haircut + Beard'],
  ['6:15', null],
  ['6:30', 'Meena V, Hair Spa'],
]

export default function Home() {
  return (
    <main className="min-h-dvh bg-ink text-white">
      <div className="mx-auto grid max-w-5xl gap-12 px-5 py-8 md:grid-cols-2 md:items-center md:py-24">
        <div>
          <p className="text-xl font-bold">SlotEase</p>
          <h1 className="mt-10 text-5xl leading-[1.02] md:text-6xl">
            Your appointment book, minus the phone calls
          </h1>
          <p className="mt-5 max-w-md text-xl text-white/80">
            Customers pick a free time from your link. Two people can never get the same one.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/register" className="btn bg-marigold text-ink hover:bg-white">Create your booking page</Link>
            <Link to="/login" className="btn border border-white/40 hover:border-white">Log in</Link>
          </div>
          <p className="mt-6 text-white/70">For clinics, salons and physiotherapy centres. Rs 499 per month.</p>
        </div>
        <div aria-hidden="true" className="bg-white px-5 pb-6 pt-4 text-ink">
          <p className="border-b-2 border-ink pb-2 text-2xl font-bold">Saturday, 10 October</p>
          {PAGE.map(([time, who]) => (
            <div key={time} className="flex min-h-16 items-stretch border-b border-rule">
              <span className="w-16 py-3 text-soft">{time}</span>
              {who
                ? <span className="my-1.5 flex flex-1 items-center bg-marigold px-3 font-semibold">{who}</span>
                : <span className="flex flex-1 items-center px-3 text-soft">Free</span>}
            </div>
          ))}
        </div>
      </div>
    </main>
  )
}
