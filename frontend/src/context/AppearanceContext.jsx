import { createContext, useContext, useEffect, useState } from 'react'
import api from '../api/client'

export const defaultAppearance = {
  site_name: 'Campus Service Hub', institution: 'Crimson College of Technology', mark: 'CS',
  accent: '#C8102E', navigation_layout: 'left', density: 'comfortable',
  login_message: 'One platform for academics, complaints, events, lost & found and notices.', announcement: '',
}
const AppearanceContext = createContext(defaultAppearance)
export const useAppearance = () => useContext(AppearanceContext)

export function themeVariables(accent) {
  return {
    '--crimson': accent, '--crimson-dark': `color-mix(in srgb, ${accent} 80%, black)`,
    '--crimson-darker': `color-mix(in srgb, ${accent} 62%, black)`,
    '--crimson-tint': `color-mix(in srgb, ${accent} 8%, white)`,
    '--crimson-tint-2': `color-mix(in srgb, ${accent} 15%, white)`,
    '--mod-home': accent,
  }
}

export function AppearanceProvider({ children }) {
  const [appearance, setAppearance] = useState(defaultAppearance)
  useEffect(() => {
    let controller
    const load = () => {
      controller?.abort()
      controller = new AbortController()
      const { signal } = controller
      api.get('/cms/appearance', { signal }).then(({ data }) => {
        if (!signal.aborted) setAppearance({ ...defaultAppearance, ...data })
      }).catch(() => {}) // Keep the last published appearance during a temporary outage.
    }
    load()
    const timer = window.setInterval(() => { if (!document.hidden) load() }, 60000)
    window.addEventListener('campus-published', load)
    window.addEventListener('focus', load)
    return () => {
      controller?.abort(); window.clearInterval(timer)
      window.removeEventListener('campus-published', load); window.removeEventListener('focus', load)
    }
  }, [])
  useEffect(() => {
    const root = document.documentElement
    const variables = themeVariables(appearance.accent)
    Object.entries(variables).forEach(([key, value]) => root.style.setProperty(key, value))
    const originalTitle = document.title
    document.title = appearance.site_name
    return () => {
      Object.keys(variables).forEach(key => root.style.removeProperty(key))
      document.title = originalTitle
    }
  }, [appearance])
  return <AppearanceContext.Provider value={appearance}>{children}</AppearanceContext.Provider>
}
