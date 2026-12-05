/**
 * Axios instance shared by the whole application.
 *
 * Responsibilities:
 *   · attach the access token to every outgoing request;
 *   · silently renew it when it expires, so a user is not thrown out mid-task;
 *   · normalise FastAPI's error shapes into one readable string.
 *
 * The refresh dance
 * -----------------
 * A dashboard fires several requests at once. When the access token expires,
 * *all* of them come back 401 simultaneously. Refreshing once per failure would
 * fire a burst of refresh calls, and with rotation enabled each one invalidates
 * the last — so most would fail and the user would be logged out anyway.
 *
 * Instead the first 401 starts a single refresh and every other failed request
 * subscribes to it. When it resolves they are replayed with the new token; if
 * it fails, they are all rejected once and the session ends cleanly.
 */
import axios from 'axios'

export const CSRF_COOKIE = 'csh_csrf'

const api = axios.create({
  baseURL: (import.meta.env.VITE_API_BASE_URL || '') + '/api',
  headers: { 'Content-Type': 'application/json' },
  timeout: 20000,
  withCredentials: true,
})

// ── Token storage ───────────────────────────────────────────────────────────
export const tokenStore = {
  access: () => null,
  refresh: () => null,
  set() {},
  clear() {},
}

function csrfToken() {
  return document.cookie.split('; ').find((part) => part.startsWith(`${CSRF_COOKIE}=`))?.split('=')[1]
}

api.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase()
  if (!['get', 'head', 'options'].includes(method)) {
    const csrf = csrfToken()
    if (csrf) config.headers['X-CSRF-Token'] = decodeURIComponent(csrf)
  }
  // FormData must set its own Content-Type so the browser can generate the
  // multipart boundary; an explicit undefined tells axios to omit ours.
  if (config.data instanceof FormData) delete config.headers['Content-Type']
  return config
})

// ── Single-flight refresh ───────────────────────────────────────────────────
let refreshInFlight = null
let queue = []

function flushQueue(error, token = null) {
  queue.forEach(({ resolve, reject }) => (error ? reject(error) : resolve(token)))
  queue = []
}

function endSession() {
  tokenStore.clear()
  if (!window.location.pathname.startsWith('/login')) {
    window.location.href = '/login'
  }
}

async function renewAccessToken() {
  // A bare axios call, not `api` — routing this through the instance would run
  // the interceptor again and recurse if the refresh itself returned 401.
  const { data } = await axios.post(
    (import.meta.env.VITE_API_BASE_URL || '') + '/api/auth/refresh',
    {},
    { headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': decodeURIComponent(csrfToken() || '') }, timeout: 15000, withCredentials: true },
  )
  return data
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const { response, config } = error
    if (!response || response.status !== 401 || !config) return Promise.reject(error)

    // A revoked session is terminal: the account's token version moved on, so
    // refreshing would mint another token that is equally invalid. End it
    // immediately rather than looping.
    const detail = response.data?.detail
    if (typeof detail === 'string' && detail.toLowerCase().includes('revoked')) {
      endSession()
      return Promise.reject(error)
    }

    // Never try to refresh the refresh call, the login call, or a request that
    // has already been retried once.
    const url = config.url || ''
    if (config._retried || url.includes('/auth/refresh') || url.includes('/auth/login')) {
      if (url.includes('/auth/refresh')) endSession()
      return Promise.reject(error)
    }
    config._retried = true

    // Subscribe to the refresh already in progress rather than starting another.
    if (refreshInFlight) {
      return new Promise((resolve, reject) => {
        queue.push({
          resolve: (token) => {
            resolve(api(config))
          },
          reject,
        })
      })
    }

    refreshInFlight = renewAccessToken()
    try {
      await refreshInFlight
      flushQueue(null)
      return api(config)
    } catch (refreshError) {
      flushQueue(refreshError)
      endSession()
      return Promise.reject(refreshError)
    } finally {
      refreshInFlight = null
    }
  },
)

// Plain-language fallback for a response that carries a status code but no
// usable `detail` — a proxy error page, a stripped 5xx, or a route the API
// itself doesn't recognise. Without this, the fallback used to be axios's own
// `error.message` ("Request failed with status code 500"), which is exactly
// the kind of wording a non-technical user cannot act on.
const MESSAGE_BY_STATUS = {
  400: 'That request could not be processed. Please check the details and try again.',
  401: 'Your session has expired. Please sign in again.',
  403: 'You do not have permission to do that.',
  404: 'That could not be found.',
  409: 'That conflicts with something that already exists.',
  413: 'That file is too large.',
  422: 'Some of the details entered are not valid. Please check the form and try again.',
  429: 'Too many attempts. Please wait a moment and try again.',
  500: 'Something went wrong on our end. Please try again.',
  502: 'The server is temporarily unavailable. Please try again shortly.',
  503: 'The service is temporarily unavailable. Please try again shortly.',
  504: 'The server took too long to respond. Please try again.',
}

/**
 * Turn any axios/FastAPI error into one displayable, human sentence.
 *
 * The API returns `{detail, request_id}` for every error, so the id is appended
 * when present — it is what a user can quote when reporting a problem. When
 * there is no usable `detail` — a network failure, a timeout, a proxy error —
 * this falls back to plain wording keyed by status code rather than surfacing
 * axios's own technical message (e.g. "Request failed with status code 500").
 */
export function errorMessage(error, fallback = 'Something went wrong. Please try again.') {
  const status = error?.response?.status
  const data = error?.response?.data
  const detail = data?.detail
  const reference = data?.request_id ? ` (ref: ${data.request_id})` : ''

  if (typeof detail === 'string' && detail.trim()) return detail + reference
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => d.msg || String(d)).join('; ') + reference
  }
  if (error?.code === 'ECONNABORTED') return 'The request timed out. Please try again.'
  if (error?.message === 'Network Error') return 'Cannot reach the server. Is the API running?'
  if (status && MESSAGE_BY_STATUS[status]) return MESSAGE_BY_STATUS[status] + reference
  return fallback + reference
}

export default api
