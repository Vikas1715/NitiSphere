import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { PageLoading } from "./components/ui";
import { AppLayout } from "./layouts/AppLayout";
import { NotFound } from "./pages/NotFound";
import { ForgotPasswordPage, LoginPage, ResetPasswordPage, SignupPage } from "./pages/AuthPages";

// Every page after sign-in is its own chunk, so the first screen downloads only what it needs.
// (src/services/prefetch.ts warms these chunks in the background after sign-in.)
const named = <T extends Record<string, any>>(load: () => Promise<T>, key: keyof T) => lazy(() => load().then((m) => ({ default: m[key] })));
const Dashboard = named(() => import("./pages/Dashboard"), "Dashboard");
const ProjectsPage = named(() => import("./pages/ProjectsPage"), "ProjectsPage");
const NewProject = named(() => import("./pages/NewProject"), "NewProject");
const Workspace = named(() => import("./pages/workspace/Workspace"), "Workspace");
const ReportsPage = named(() => import("./pages/ReportsPage"), "ReportsPage");
const SettingsPage = named(() => import("./pages/SettingsPage"), "SettingsPage");
const NotificationsPage = named(() => import("./pages/NotificationsPage"), "NotificationsPage");
const TasksPage = named(() => import("./pages/TasksPage"), "TasksPage");
const TeamPage = named(() => import("./pages/TeamPage"), "TeamPage");
const InvitePage = named(() => import("./pages/InvitePage"), "InvitePage");
const HelpCentre = named(() => import("./pages/HelpCentre"), "HelpCentre");
const AdminPage = named(() => import("./pages/AdminPage"), "AdminPage");

export default function App() {
  return (
    <Suspense fallback={<PageLoading />}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/signup" element={<SignupPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/projects/new" element={<NewProject />} />
          <Route path="/projects/:id" element={<Workspace />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/profile" element={<Navigate to="/settings" replace />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/team" element={<TeamPage />} />
          <Route path="/invite/:token" element={<InvitePage />} />
          <Route path="/help" element={<HelpCentre />} />
          <Route path="/help/:topic" element={<HelpCentre />} />
          <Route element={<ProtectedRoute admin />}>
            <Route path="/admin" element={<AdminPage />} />
          </Route>
        </Route>
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
    </Suspense>
  );
}
