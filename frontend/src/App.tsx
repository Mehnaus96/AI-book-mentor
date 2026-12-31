import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { Layout } from './components/Layout'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'
import { LibraryPage } from './pages/LibraryPage'
import { AssistantPage } from './pages/AssistantPage'
import { TeachMePage } from './pages/TeachMePage'
import { SummariesPage } from './pages/SummariesPage'
import { RecommendationsPage } from './pages/RecommendationsPage'
import { KnowledgeExplorerPage } from './pages/KnowledgeExplorerPage'
import { AnalyticsPage } from './pages/AnalyticsPage'
import { SecurityLabPage } from './pages/SecurityLabPage'
import { SettingsPage } from './pages/SettingsPage'

function AppRoutes() {
  const { user, loading } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen bg-[#FAF8F4] flex items-center justify-center">
        <div className="font-editorial text-xl text-[#172033]">Loading BookMentor AI...</div>
      </div>
    )
  }

  if (!user) return <AuthPage />

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/teach" element={<TeachMePage />} />
        <Route path="/summaries" element={<SummariesPage />} />
        <Route path="/recommendations" element={<RecommendationsPage />} />
        <Route path="/knowledge" element={<KnowledgeExplorerPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/security-lab" element={<SecurityLabPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  )
}
