import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthGate } from './Auth'
import { StateProvider } from './state'
import './styles.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter>
    <AuthGate>{(user, signOut) => <StateProvider><App user={user} signOut={signOut} /></StateProvider>}</AuthGate>
  </BrowserRouter></StrictMode>,
)
