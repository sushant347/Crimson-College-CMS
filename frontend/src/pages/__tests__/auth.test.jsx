/**
 * The authentication screens.
 *
 * These assert what a *user* experiences — what they see, what they can click,
 * what they are told when something fails. They deliberately do not reach into
 * component state: a test that passes while the screen is unusable is worse
 * than no test.
 */
import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiError, renderRoute, renderWithProviders } from '../../test/utils'

// The axios instance is mocked at the module boundary, so the components under
// test run their real code — including the interceptors' error shaping.
vi.mock('../../api/client', async () => {
  const actual = await vi.importActual('../../api/client')
  return {
    ...actual,
    default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() },
  }
})

const { default: api } = await import('../../api/client')
const { default: Login } = await import('../Login')
const { default: ForgotPassword } = await import('../ForgotPassword')
const { default: ResetPassword } = await import('../ResetPassword')

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
})

// ═══════════════════════════════════════════════════════════════════════════
describe('Login', () => {
  // Login calls useAuth, so it must be rendered inside the provider — the same
  // context it has in the real app.
  const renderLogin = () => renderWithProviders(<Login />)

  it('shows the sign-in form', () => {
    renderLogin()
    expect(screen.getByLabelText(/email address/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument()
  })

  it('does not store JWTs in browser storage after sign-in', async () => {
    api.post.mockResolvedValueOnce({
      data: {
        access_token: 'access-abc',
        refresh_token: 'refresh-xyz',
        token_type: 'bearer',
        expires_in: 3600,
        role: 'Student',
      },
    })
    api.get.mockResolvedValueOnce({ data: { user_id: 6, role: 'Student' } })

    const { user } = renderLogin()
    await user.type(screen.getByLabelText(/email address/i), 'student1@crimson.edu.np')
    await user.type(screen.getByLabelText(/password/i), 'Campus@123')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      '/auth/login',
      { email: 'student1@crimson.edu.np', password: 'Campus@123' },
    ))
    expect(localStorage.getItem('csh_token')).toBeNull()
    expect(localStorage.getItem('csh_refresh')).toBeNull()
  })

  it('shows the server message when credentials are wrong', async () => {
    api.post.mockRejectedValueOnce(apiError(401, 'Incorrect email or password'))

    const { user } = renderLogin()
    await user.type(screen.getByLabelText(/email address/i), 'wrong@test.np')
    await user.type(screen.getByLabelText(/password/i), 'Wrong@123')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/incorrect email or password/i)
    expect(localStorage.getItem('csh_token')).toBeNull()
  })

  it('surfaces a rate-limit message rather than a generic failure', async () => {
    api.post.mockRejectedValueOnce(
      apiError(429, 'Too many failed sign-in attempts. Try again in 15 minute(s).'),
    )

    const { user } = renderLogin()
    await user.type(screen.getByLabelText(/email address/i), 'locked@test.np')
    await user.type(screen.getByLabelText(/password/i), 'Campus@123')
    await user.click(screen.getByRole('button', { name: /sign in/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/too many failed/i)
  })

  it('offers a route to password recovery', () => {
    renderLogin()
    expect(screen.getByRole('link', { name: /forgotten your password/i }))
      .toHaveAttribute('href', '/forgot-password')
  })

  it('fills the form from a demo shortcut', async () => {
    const { user } = renderLogin()
    await user.click(screen.getAllByRole('button', { name: /^use$/i })[0])
    expect(screen.getByLabelText(/email address/i)).toHaveValue('admin@crimson.edu.np')
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('ForgotPassword', () => {
  it('confirms without claiming an email was sent', async () => {
    // The wording matters: the API answers identically for unknown addresses,
    // so the screen must not assert that a message went anywhere.
    api.post.mockResolvedValueOnce({
      data: { detail: 'If an account exists for that address, a reset link has been sent.' },
    })

    const { user } = renderRoute(<ForgotPassword />)
    await user.type(screen.getByLabelText(/email address/i), 'someone@test.np')
    await user.click(screen.getByRole('button', { name: /send reset link/i }))

    expect(await screen.findByText(/check your email/i)).toBeInTheDocument()
    expect(screen.getByText(/if an account exists/i)).toBeInTheDocument()
  })

  it('gives an unknown address the same confirmation as a known one', async () => {
    api.post.mockResolvedValue({ data: { detail: 'ok' } })

    // The screen echoes back whatever the user typed, which is not a leak — the
    // user already knows what they typed. What must not differ is the wording
    // around it, so the address is normalised out before comparing.
    const confirmationTemplate = async (email, rendered) => {
      await rendered.user.type(screen.getByLabelText(/email address/i), email)
      await rendered.user.click(screen.getByRole('button', { name: /send reset link/i }))
      const text = (await screen.findByText(/if an account exists/i)).textContent
      return text.replace(email, '<ADDRESS>')
    }

    const first = renderRoute(<ForgotPassword />)
    const known = await confirmationTemplate('real@test.np', first)
    first.unmount()

    const second = renderRoute(<ForgotPassword />)
    const unknown = await confirmationTemplate('ghost@test.np', second)

    // Identical wording — otherwise the screen is an account oracle.
    expect(unknown).toBe(known)
  })

  it('reports throttling, which is the one error worth showing', async () => {
    api.post.mockRejectedValueOnce(apiError(429, 'Too many failed sign-in attempts.'))

    const { user } = renderRoute(<ForgotPassword />)
    await user.type(screen.getByLabelText(/email address/i), 'spam@test.np')
    await user.click(screen.getByRole('button', { name: /send reset link/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/too many/i)
  })
})

// ═══════════════════════════════════════════════════════════════════════════
describe('ResetPassword', () => {
  const withToken = (ui) => renderRoute(ui, { route: '/reset-password?token=abc123token456' })

  it('explains itself when opened without a link', () => {
    renderRoute(<ResetPassword />, { route: '/reset-password' })
    expect(screen.getByText(/link missing/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /request a reset link/i })).toBeInTheDocument()
  })

  it('enforces the same password rule as the API', async () => {
    const { user } = withToken(<ResetPassword />)
    const field = screen.getByLabelText(/^new password$/i)

    await user.type(field, 'short')
    expect(screen.getByText(/at least 8 characters/i)).toBeInTheDocument()

    await user.clear(field)
    await user.type(field, 'alllettersonly')
    expect(screen.getByText(/must contain a digit/i)).toBeInTheDocument()

    await user.clear(field)
    await user.type(field, '123456789')
    expect(screen.getByText(/must contain a letter/i)).toBeInTheDocument()
  })

  it('refuses to submit when the confirmation does not match', async () => {
    const { user } = withToken(<ResetPassword />)
    await user.type(screen.getByLabelText(/^new password$/i), 'Valid@1234')
    await user.type(screen.getByLabelText(/confirm new password/i), 'Different@99')

    expect(screen.getByText(/do not match/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /set new password/i })).toBeDisabled()
    expect(api.post).not.toHaveBeenCalled()
  })

  it('sends the token from the query string', async () => {
    api.post.mockResolvedValueOnce({ data: { detail: 'Your password has been reset.' } })

    const { user } = withToken(<ResetPassword />)
    await user.type(screen.getByLabelText(/^new password$/i), 'Valid@1234')
    await user.type(screen.getByLabelText(/confirm new password/i), 'Valid@1234')
    await user.click(screen.getByRole('button', { name: /set new password/i }))

    await waitFor(() => {
      expect(api.post).toHaveBeenCalledWith('/auth/reset-password', {
        token: 'abc123token456',
        new_password: 'Valid@1234',
      })
    })
    expect(await screen.findByText(/password changed/i)).toBeInTheDocument()
  })

  it('reports a spent or expired link', async () => {
    api.post.mockRejectedValueOnce(
      apiError(400, 'This reset link is invalid or has expired. Please request a new one.'),
    )

    const { user } = withToken(<ResetPassword />)
    await user.type(screen.getByLabelText(/^new password$/i), 'Valid@1234')
    await user.type(screen.getByLabelText(/confirm new password/i), 'Valid@1234')
    await user.click(screen.getByRole('button', { name: /set new password/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/invalid or has expired/i)
  })
})
