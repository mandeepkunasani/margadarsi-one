import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthProvider } from './auth'
import { ConfirmProvider, ToastProvider } from './components/ui'
import SearchableSelects from './components/SearchableSelects'
import './index.css'
import './theme-dark.css'
import { applyTheme } from './pages/Extras'

applyTheme()

const qc = new QueryClient({ defaultOptions: { queries: { retry: (n, e: any) => n < 1 && (!e?.status || e.status >= 500), refetchOnWindowFocus: false } } })

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <AuthProvider>
          <ToastProvider>
            <ConfirmProvider>
              <App />
              <SearchableSelects />
            </ConfirmProvider>
          </ToastProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
)

// Installable app: the service worker keeps no copies, so updates always show straight away.
if ('serviceWorker' in navigator && location.protocol === 'https:') {
  window.addEventListener('load', () => { navigator.serviceWorker.register('/sw.js').catch(() => {}) })
}
