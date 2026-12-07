/**
 * Vitest setup, run once before every test file.
 *
 * Three jobs: load the DOM matchers, clean up between tests, and stub the
 * browser APIs jsdom does not implement.
 */
import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

afterEach(() => {
  // Unmount anything still rendered. Without this, a query in one test can
  // match an element left behind by a previous one.
  cleanup()
  localStorage.clear()
  document.cookie = 'csh_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
})

beforeEach(() => {
  // jsdom implements neither of these, and the app calls both:
  // createObjectURL in the PDF download path, matchMedia in Bootstrap.
  if (!window.URL.createObjectURL) {
    window.URL.createObjectURL = vi.fn(() => 'blob:mock')
    window.URL.revokeObjectURL = vi.fn()
  }
  if (!window.matchMedia) {
    window.matchMedia = vi.fn().mockImplementation((query) => ({
      matches: false, media: query, onchange: null,
      addListener: vi.fn(), removeListener: vi.fn(),
      addEventListener: vi.fn(), removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }))
  }
  // Canvas is unimplemented in jsdom; Chart.js and qrcode.react both need it.
  // Returning a stub context lets components that render charts mount without
  // the test having to care what was drawn.
  if (!HTMLCanvasElement.prototype.getContext) {
    HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
      fillRect: vi.fn(), clearRect: vi.fn(), getImageData: vi.fn(() => ({ data: [] })),
      putImageData: vi.fn(), createImageData: vi.fn(() => []), setTransform: vi.fn(),
      drawImage: vi.fn(), save: vi.fn(), restore: vi.fn(), beginPath: vi.fn(),
      moveTo: vi.fn(), lineTo: vi.fn(), closePath: vi.fn(), stroke: vi.fn(),
      fill: vi.fn(), measureText: vi.fn(() => ({ width: 0 })), transform: vi.fn(),
      rect: vi.fn(), clip: vi.fn(), translate: vi.fn(), scale: vi.fn(),
      arc: vi.fn(), setLineDash: vi.fn(), fillText: vi.fn(),
    }))
  }
  // Silence the jsdom "not implemented" navigation warning; the axios client
  // assigns window.location.href when a session ends.
  if (!window.scrollTo) window.scrollTo = vi.fn()
})
