// ABOUTME: Entry point — sets the Nexus theme, then mounts the app with React Query
// ABOUTME: and toasts. Nexus fonts are self-hosted through index.css.
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './index.css'
import App from './App.tsx'
import { startTheme } from './theme'
import { ToastProvider } from './ui'

// Before the first render, so no screen paints in the wrong theme.
startTheme()

const queryClient: QueryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
  // Any change an officer makes can move a case's stages (a scope approved,
  // a letter sent, a task opened). Refresh the case header and stage rail
  // after every successful change, so a finished step shows as finished
  // without reloading the page.
  mutationCache: new MutationCache({
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['case-workspace-summary'] })
      void queryClient.invalidateQueries({ queryKey: ['case-closure-readiness'] })
    },
  }),
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <App />
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
)
