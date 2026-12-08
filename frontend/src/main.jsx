import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'

import 'bootstrap/dist/css/bootstrap.min.css'
import './styles/theme.css'   // loaded after Bootstrap so the flat theme wins

import { AppearanceProvider } from './context/AppearanceContext'
import App from './App'
import { ConfirmProvider } from './components/Common'
import ErrorBoundary from './components/ErrorBoundary'
import { AuthProvider } from './context/AuthContext'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {/* Outermost boundary: catches anything that escapes a page-level one,
        including a failure inside the auth provider itself. */}
    <ErrorBoundary scope="application">
      <BrowserRouter>
        <AuthProvider>
          <ConfirmProvider>
            <AppearanceProvider><App /></AppearanceProvider>
          </ConfirmProvider>
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
)
