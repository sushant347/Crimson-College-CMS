import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <div className="page">
      <div className="card-flat" style={{ maxWidth: 460 }}>
        <div className="card-head">Page not found</div>
        <div className="card-body">
          <p className="mb-3">The page you asked for does not exist.</p>
          <Link className="btn btn-crimson" to="/dashboard">Back to dashboard</Link>
        </div>
      </div>
    </div>
  )
}
