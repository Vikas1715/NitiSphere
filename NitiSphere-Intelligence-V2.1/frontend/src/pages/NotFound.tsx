import { Link } from "react-router-dom";
export function NotFound() {
  return <div className="center"><div className="card"><h1>Page not found</h1><p className="muted">The page you requested does not exist or you do not have access.</p><Link className="btn primary" to="/">Go to dashboard</Link></div></div>;
}
