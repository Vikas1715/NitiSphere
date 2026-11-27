import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../services/auth";
import { PageLoading } from "./ui";

export function ProtectedRoute({ admin }: { admin?: boolean }) {
  const { user, loading, configError } = useAuth();
  const loc = useLocation();
  if (loading) return <PageLoading label="Starting..." />;
  if (configError) return <div className="center"><div className="alert error">{configError}</div></div>;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (admin && user.role !== "admin") return <Navigate to="/" replace />;
  return <Outlet />;
}
