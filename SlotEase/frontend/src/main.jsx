import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import './index.css'
import Hours from './dashboard/Hours.jsx'
import Layout from './dashboard/Layout.jsx'
import Services from './dashboard/Services.jsx'
import Today from './dashboard/Today.jsx'
import Week from './dashboard/Week.jsx'
import { Login, Register } from './pages/Auth.jsx'
import Booking from './pages/Booking.jsx'
import Home from './pages/Home.jsx'

createRoot(document.getElementById('root')).render(
  <BrowserRouter>
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/dashboard" element={<Layout />}>
        <Route index element={<Today />} />
        <Route path="week" element={<Week />} />
        <Route path="services" element={<Services />} />
        <Route path="hours" element={<Hours />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
      {/* Anything else is a business link, e.g. /glow-salon */}
      <Route path="/:slug" element={<Booking />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </BrowserRouter>,
)
