/** Small presentational building blocks shared by every page. */
import {
  Children, cloneElement, createContext, isValidElement, useCallback, useContext,
  useEffect, useId, useState,
} from 'react'
import { statusPillClass } from '../utils/format'

export function PageHead({ title, subtitle, actions }) {
  return (
    <div className="page-head d-flex justify-content-between align-items-start flex-wrap gap-2">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="d-flex gap-2 flex-wrap">{actions}</div>}
    </div>
  )
}

export function Card({ title, actions, children, className = '' }) {
  return (
    <div className={`card-flat ${className}`}>
      {(title || actions) && (
        <div className="card-head">
          <span>{title}</span>
          {actions}
        </div>
      )}
      <div className="card-body">{children}</div>
    </div>
  )
}

export function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  )
}

export function Pill({ status, children }) {
  return <span className={statusPillClass(status)}>{children ?? status}</span>
}

export function Empty({ children = 'Nothing to show yet.' }) {
  return <div className="empty">{children}</div>
}

export function Loader({ label = 'Loading…' }) {
  // role="status" so a screen reader announces the change without stealing focus.
  return <div className="loader" role="status" aria-live="polite">{label}</div>
}

export function Alert({ kind = 'error', children, onClose }) {
  if (!children) return null
  return (
    <div className={kind === 'ok' ? 'alert-flat alert-flat-ok' : 'alert-flat'}
         style={{ marginBottom: 14 }}
         role={kind === 'ok' ? 'status' : 'alert'}
         aria-live={kind === 'ok' ? 'polite' : 'assertive'}>
      <div className="d-flex justify-content-between align-items-start gap-2">
        <div>{children}</div>
        {onClose && (
          <button type="button" className="btn btn-sm p-0 border-0 bg-transparent"
                  style={{ lineHeight: 1, color: 'inherit' }}
                  aria-label="Dismiss message" onClick={onClose}>×</button>
        )}
      </div>
    </div>
  )
}

export function ProgressBar({ percent }) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0))
  return (
    <div className="bar-track" title={`${value}%`}>
      <div className={`bar-fill ${value < 75 ? 'low' : ''}`} style={{ width: `${value}%` }} />
    </div>
  )
}

export function QrPanel({ image, token, caption }) {
  if (!image) return null
  return (
    <div className="qr-frame">
      <img src={image} alt="QR code" />
      {token && <div className="qr-token">{token}</div>}
      {caption && <div className="small-muted mt-1">{caption}</div>}
    </div>
  )
}

/** Bootstrap-markup modal without any JS dependency on Bootstrap's bundle. */
const modalStack = []

export function Modal({ open, title, onClose, children, footer, size = '' }) {
  const titleId = useId()
  useEffect(() => {
    if (!open) return undefined
    const token = Symbol('modal')
    modalStack.push(token)
    const closeOnEscape = (event) => {
      if (event.key === 'Escape' && modalStack.at(-1) === token) onClose?.()
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => {
      const index = modalStack.indexOf(token)
      if (index >= 0) modalStack.splice(index, 1)
      window.removeEventListener('keydown', closeOnEscape)
    }
  }, [open, onClose])

  if (!open) return null
  return (
    <>
      <div className="modal d-block" tabIndex="-1" role="dialog"
           aria-modal="true" aria-labelledby={titleId}
           onClick={(event) => {
             if (event.target === event.currentTarget) onClose?.()
           }}>
        <div className={`modal-dialog ${size} modal-dialog-centered`} role="document">
          <div className="modal-content">
            <div className="modal-header">
              <h5 className="modal-title" id={titleId}>{title}</h5>
              <button type="button" className="btn-close" onClick={onClose} aria-label="Close" />
            </div>
            <div className="modal-body">{children}</div>
            {footer && <div className="modal-footer">{footer}</div>}
          </div>
        </div>
      </div>
      <div className="modal-backdrop show" onClick={onClose} />
    </>
  )
}

/* ── In-app confirmations ───────────────────────────────────────────────── */
const ConfirmContext = createContext(null)

/**
 * Replaces blocking browser `window.confirm` dialogs with an accessible modal
 * that shares the application's visual language and works on mobile browsers.
 */
export function ConfirmProvider({ children }) {
  const [pending, setPending] = useState(null)

  const confirm = useCallback((options) => new Promise((resolve) => {
    const request = typeof options === 'string' ? { message: options } : options
    setPending({
      title: request.title || 'Confirm action',
      message: request.message,
      confirmLabel: request.confirmLabel || 'Confirm',
      resolve,
    })
  }), [])

  const settle = useCallback((approved) => {
    setPending((current) => {
      current?.resolve(approved)
      return null
    })
  }, [])

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <Modal
        open={Boolean(pending)}
        title={pending?.title || 'Confirm action'}
        onClose={() => settle(false)}
        footer={
          <>
            <button type="button" className="btn btn-ghost" onClick={() => settle(false)}>
              Cancel
            </button>
            <button type="button" className="btn btn-crimson" onClick={() => settle(true)}>
              {pending?.confirmLabel || 'Confirm'}
            </button>
          </>
        }
      >
        <p className="mb-0" style={{ whiteSpace: 'pre-line' }}>{pending?.message}</p>
      </Modal>
    </ConfirmContext.Provider>
  )
}

export function useConfirm() {
  const confirm = useContext(ConfirmContext)
  if (!confirm) throw new Error('useConfirm must be used within ConfirmProvider')
  return confirm
}

/**
 * A labelled form field.
 *
 * The label is bound to the control with a generated id, and any hint is wired
 * through `aria-describedby`. Without both, a screen reader announces the input
 * as an unlabelled edit box and never reads the hint at all — which in this app
 * carries load-bearing information like "required when resolving".
 */
export function Field({ label, children, hint }) {
  const fieldId = useId()
  const hintId = `${fieldId}-hint`

  // Clone the single child to inject the id, unless the caller set one.
  const control = isValidElement(children) && Children.count(children) === 1
    ? cloneElement(children, {
        id: children.props.id || fieldId,
        'aria-describedby': hint ? hintId : children.props['aria-describedby'],
      })
    : children

  return (
    <div className="mb-3">
      <label className="form-label d-block" htmlFor={fieldId}>{label}</label>
      {control}
      {hint && <div className="small-muted mt-1" id={hintId}>{hint}</div>}
    </div>
  )
}
