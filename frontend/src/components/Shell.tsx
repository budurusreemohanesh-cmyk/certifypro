import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ExternalLink, Layers, LayoutTemplate, LogOut, Menu, ScanLine, Settings, ShieldCheck, X } from "lucide-react";
import { chooseClub, signOut } from "../api";
import { useMe } from "../auth";
import { inputClass, Notice } from "./ui";

const linkClass = "flex min-h-9 w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left font-medium transition-colors";
const idleClass = "text-muted hover:bg-white hover:text-ink";

function Navigation() {
  const { can } = useMe();
  const items = [
    { to: "/batches", label: "Batches", icon: Layers, shown: can("organiser") },
    { to: "/templates", label: "Designs", icon: LayoutTemplate, shown: can("organiser") },
    { to: "/check-in", label: "Check-in", icon: ScanLine, shown: true },
    { to: "/settings", label: "Settings", icon: Settings, shown: true },
  ];
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {items
        .filter((item) => item.shown)
        .map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={({ isActive }) => `${linkClass} ${isActive ? "bg-white text-ink shadow-xs ring-1 ring-line" : idleClass}`}>
            <Icon className="size-4" aria-hidden />
            {label}
          </NavLink>
        ))}
      {/* Opens what the public sees after scanning a card */}
      <a href="/verify" target="_blank" rel="noreferrer" className={`${linkClass} ${idleClass}`}>
        <ShieldCheck className="size-4" aria-hidden />
        Verification page
        <ExternalLink className="ml-auto size-3.5" aria-label="(opens in a new tab)" />
      </a>
    </nav>
  );
}

function ClubName() {
  const { me, refresh } = useMe();
  const navigate = useNavigate();
  return (
    <div className="flex items-center gap-2.5 px-2">
      {me.club.logo && <img src={me.club.logo} alt="" className="size-8 shrink-0 rounded object-contain" />}
      {me.clubs.length > 1 ? (
        <select
          aria-label="Club"
          className={`${inputClass} w-full min-w-0 font-medium`}
          value={me.club.id}
          onChange={async (event) => {
            await chooseClub(event.target.value);
            // The open page belongs to the previous club
            navigate("/");
            await refresh();
          }}
        >
          {me.clubs.map((club) => (
            <option key={club.id} value={club.id}>
              {club.name}
            </option>
          ))}
        </select>
      ) : (
        <p className="min-w-0 break-words font-medium leading-tight">{me.club.name}</p>
      )}
    </div>
  );
}

function Person() {
  const { me, refresh } = useMe();
  return (
    <div className="border-t border-line pt-3">
      <p className="truncate px-2.5 font-medium">{me.user.name}</p>
      {!me.club.is_demo && <p className="truncate px-2.5 text-xs text-muted">{me.user.email}</p>}
      <button
        type="button"
        className={`${linkClass} ${idleClass} mt-1`}
        onClick={async () => {
          await signOut().catch(() => undefined);
          await refresh();
        }}
      >
        <LogOut className="size-4" aria-hidden />
        {me.club.is_demo ? "Leave the demo" : "Sign out"}
      </button>
    </div>
  );
}

export function Wordmark() {
  return (
    <span className="flex items-center gap-2 text-base font-semibold tracking-tight">
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        <rect x="4" y="2" width="16" height="20" rx="3" fill="var(--color-accent)" />
        <rect x="9" y="4.5" width="6" height="1.5" rx="0.75" fill="white" />
        <path d="m8.5 13.5 2.5 2.5 4.75-5" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      CertifyPro
    </span>
  );
}

export default function Shell() {
  const { me } = useMe();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  // The design editor needs the room
  const wide = pathname.startsWith("/templates/design");
  useEffect(() => {
    setOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="lg:grid lg:min-h-screen lg:grid-cols-[14rem_minmax(0,1fr)]">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2">
        Skip to content
      </a>

      <aside className="hidden border-r border-line bg-panel lg:block">
        <div className="sticky top-0 flex h-screen flex-col gap-5 overflow-y-auto p-4">
          <Link to="/" className="px-2 pt-1">
            <Wordmark />
          </Link>
          <ClubName />
          <Navigation />
          <div className="mt-auto">
            <Person />
          </div>
        </div>
      </aside>

      <div className="sticky top-0 z-20 border-b border-line bg-panel lg:hidden">
        <div className="flex items-center justify-between px-4 py-2.5">
          <Link to="/">
            <Wordmark />
          </Link>
          <button
            type="button"
            className="grid size-10 place-items-center rounded-md hover:bg-white"
            aria-expanded={open}
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen(!open)}
          >
            {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
          </button>
        </div>
        {open && (
          <div className="space-y-4 border-t border-line p-3">
            <ClubName />
            <Navigation />
            <Person />
          </div>
        )}
      </div>

      <main id="content" className={`mx-auto w-full px-4 py-6 sm:px-8 sm:py-8 ${wide ? "max-w-[100rem]" : "max-w-6xl"}`}>
        {me.club.is_demo && (
          <Notice className="mb-6">This is a private demo with made-up people. It is deleted a day after you opened it.</Notice>
        )}
        <Outlet />
      </main>
    </div>
  );
}
