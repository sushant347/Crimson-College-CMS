/**
 * ErrorBoundary — stops one broken component from blanking the whole app.
 *
 * React unmounts the entire tree when a render throws and nothing catches it,
 * so a single undefined property in one panel leaves the user staring at a
 * white page with no explanation and no way back. A boundary converts that into
 * a contained, flat error panel with a route back to safety.
 *
 * Placed at two levels: once around the app, and once inside the layout around
 * the page outlet. The inner one means a failing page keeps the navigation
 * usable, so the user can simply click somewhere else.
 *
 * Must be a class component — `componentDidCatch` has no hook equivalent.
 */
import { Component } from 'react'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { error: null, info: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    // Logged rather than swallowed: without this the stack is lost entirely and
    // the failure is unreproducible.
    // eslint-disable-next-line no-console
    console.error('Render error caught by boundary:', error, info?.componentStack)
    this.setState({ info })
  }

  handleReset = () => {
    this.setState({ error: null, info: null })
  }

  render() {
    const { error, info } = this.state
    const { children, scope = 'page' } = this.props

    if (!error) return children

    return (
      <div className="page" role="alert">
        <div className="card-flat" style={{ maxWidth: 640 }}>
          <div className="card-head">Something went wrong</div>
          <div className="card-body">
            <p style={{ fontSize: 13 }}>
              This {scope} failed to display. The rest of the application is
              unaffected — you can go back and continue working.
            </p>

            <p className="small-muted" style={{ fontFamily: 'Courier New, monospace' }}>
              {error.message || String(error)}
            </p>

            {/* The stack is useful to a developer and noise to everyone else,
                so it is available but collapsed. */}
            {info?.componentStack && (
              <details style={{ marginTop: 10 }}>
                <summary className="small-muted" style={{ cursor: 'pointer' }}>
                  Technical detail
                </summary>
                <pre
                  style={{
                    fontSize: 10.5,
                    background: 'var(--off-white)',
                    border: '1px solid var(--border)',
                    padding: 10,
                    marginTop: 8,
                    maxHeight: 200,
                    overflow: 'auto',
                    whiteSpace: 'pre-wrap',
                  }}
                >
                  {info.componentStack.trim()}
                </pre>
              </details>
            )}

            <div className="d-flex gap-2 mt-3">
              <button type="button" className="btn btn-crimson" onClick={this.handleReset}>
                Try again
              </button>
              <a className="btn btn-ghost" href="/dashboard">
                Back to dashboard
              </a>
            </div>
          </div>
        </div>
      </div>
    )
  }
}
