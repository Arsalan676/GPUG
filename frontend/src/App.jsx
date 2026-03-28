import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Nav from './components/Nav'
import Marketplace from './pages/Marketplace'
import Dashboard from './pages/Dashboard'
import Jobs from './pages/Jobs'
import Automation from './pages/Automation'

export default function App() {
  return (
    <BrowserRouter>
      <Nav />
      <main style={{ paddingTop: 52 }}>
        <Routes>
          <Route path="/" element={<Navigate to="/marketplace" replace />} />
          <Route path="/marketplace" element={<Marketplace />} />
          <Route path="/dashboard"   element={<Dashboard />} />
          <Route path="/jobs"        element={<Jobs />} />
          <Route path="/automation"  element={<Automation />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}
