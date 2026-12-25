import { lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Link, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import type { Role } from "./api";
import { AuthProvider, useAuth, useMe } from "./auth";
import Shell from "./components/Shell";
import { buttonClass, EmptyState, Loading, PageHeader } from "./components/ui";
import { ForgotPage, InvitePage, ResetPage, SignInPage, SignUpPage } from "./pages/AccountPages";
import BatchPage from "./pages/BatchPage";
import BatchesPage from "./pages/BatchesPage";
import OverviewPage from "./pages/OverviewPage";
import LandingPage from "./pages/LandingPage";
import NewBatchPage from "./pages/NewBatchPage";
import NewTemplatePage from "./pages/NewTemplatePage";
import SettingsPage from "./pages/SettingsPage";
import SetupPage from "./pages/SetupPage";
import TemplatesPage from "./pages/TemplatesPage";
import VerifyPage from "./pages/VerifyPage";

// Large, and not needed by people who only scan a card
const EditorPage = lazy(() => import("./pages/EditorPage"));
const CheckInPage = lazy(() => import("./pages/CheckInPage"));

function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <EmptyState
        title="There is nothing at this address"
        action={
          <Link to="/" className={buttonClass("primary")}>
            Go to the start
          </Link>
        }
      >
        The link may be old or mistyped.
      </EmptyState>
    </>
  );
}

function SignedIn() {
  const { me } = useAuth();
  const { pathname, search } = useLocation();
  return me ? <Outlet /> : <Navigate to={`/login?next=${encodeURIComponent(pathname + search)}`} replace />;
}

function Only({ role, children }: { role: Role; children?: ReactNode }) {
  const { can } = useMe();
  return can(role) ? (children ?? <Outlet />) : <Navigate to="/check-in" replace />;
}

const later = (page: ReactNode) => <Suspense fallback={<Loading label="Loading" />}>{page}</Suspense>;

/** Everything except public verification needs to know who is asking. */
function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route index element={<LandingPage />} />
        <Route path="/login" element={<SignInPage />} />
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="/forgot" element={<ForgotPage />} />
        <Route path="/reset/:token" element={<ResetPage />} />
        <Route path="/invite/:token" element={<InvitePage />} />

        <Route element={<SignedIn />}>
          <Route element={<Shell />}>
            <Route path="/check-in" element={later(<CheckInPage />)} />
            <Route path="/check-in/:eventId" element={later(<CheckInPage />)} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route element={<Only role="organiser" />}>
              <Route path="/overview" element={<OverviewPage />} />
              <Route path="/batches" element={<BatchesPage />} />
              <Route path="/batches/new" element={<NewBatchPage />} />
              <Route path="/batches/:kind/:batchId" element={<BatchPage />} />
              <Route path="/batches/:kind/:batchId/setup" element={<SetupPage />} />
              <Route path="/templates" element={<TemplatesPage />} />
              <Route path="/templates/new" element={<NewTemplatePage />} />
              <Route path="/templates/design" element={later(<EditorPage />)} />
              <Route path="/templates/design/:kind/:templateId" element={later(<EditorPage />)} />
            </Route>
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Route>
      </Routes>
    </AuthProvider>
  );
}

export default function Site() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public: opened by anyone who scans a card. "/verify?id=" is the link on older cards. */}
        <Route path="/verify" element={<VerifyPage />} />
        <Route path="/verify/:credentialId" element={<VerifyPage />} />
        <Route path="/*" element={<App />} />
      </Routes>
    </BrowserRouter>
  );
}
