// One React app, three pages. FastAPI decides who may open which URL
// (/admin redirects to /login when not signed in), the app just picks the page by path.
import { AdminPage } from "./pages/AdminPage";
import { LoginPage } from "./pages/LoginPage";
import { MonitorPage } from "./pages/MonitorPage";

export function App() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";

  const monitor = path.match(/^\/d\/([^/]+)$/);
  if (monitor) return <MonitorPage token={decodeURIComponent(monitor[1])} />;
  if (path === "/login") return <LoginPage />;
  if (path === "/admin") return <AdminPage />;

  // "/" or unknown path (only reachable with `npm run dev`; the backend redirects these itself)
  window.location.replace("/admin");
  return null;
}
