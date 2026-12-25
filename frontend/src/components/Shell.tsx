import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ExternalLink, House, Layers, LayoutTemplate, LogOut, Menu, Plus, ScanLine, Search, Settings, ShieldCheck, X } from "lucide-react";
import { chooseClub, signOut } from "../api";
import { useMe } from "../auth";
import CommandPalette from "./CommandPalette";
import { Rosette } from "./Guilloche";
import { buttonClass, Notice } from "./ui";

const linkClass = "relative flex min-h-10 w-full items-center gap-3 rounded-lg px-3 text-left font-medium transition-colors focus-visible:outline-gold";
const idleClass = "text-navy-text hover:bg-white/8 hover:text-white";

function Navigation() {
  const { can } = useMe();
  const items = [
    { to: "/overview", label: "Overview", icon: House, shown: can("organiser") },
    { to: "/batches", label: "Batches", icon: Layers, shown: can("organiser") },
    { to: "/templates", label: "Designs", icon: LayoutTemplate, shown: can("organiser") },
    { to: "/check-in", label: "Check-in", icon: ScanLine, shown: true },
    { to: "/settings", label: "Settings", icon: Settings, shown: true },
  ];
  return (
    <nav aria-label="Main" className="flex flex-col gap-1">
      {items
        .filter((item) => item.shown)
        .map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={({ isActive }) => `${linkClass} ${isActive ? "bg-white/12 text-white" : idleClass}`}>
            {({ isActive }) => (
              <>
                {isActive && <span aria-hidden className="absolute inset-y-2.5 left-0 w-0.75 rounded-full bg-gold" />}
                <Icon className="size-4.5" aria-hidden />
                {label}
              </>
            )}
          </NavLink>
        ))}
      {/* Opens what the public sees after scanning a card */}
      <a href="/verify" target="_blank" rel="noreferrer" className={`${linkClass} ${idleClass}`}>
        <ShieldCheck className="size-4.5" aria-hidden />
        Public page
        <ExternalLink className="ml-auto size-3.5" aria-label="(opens in a new tab)" />
      </a>
    </nav>
  );
}

function ClubName() {
  const { me, refresh } = useMe();
  const navigate = useNavigate();
  return (
    <div className="flex items-center gap-3 rounded-lg bg-white/6 px-3 py-2.5">
      {me.club.logo ? (
        <img src={me.club.logo} alt="" className="size-8 shrink-0 rounded bg-white object-contain p-0.5" />
      ) : (
        <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded bg-gold font-display font-bold text-navy">
          {me.club.name.charAt(0).toUpperCase()}
        </span>
      )}
      {me.clubs.length > 1 ? (
        <select
          aria-label="Club"
          className="min-h-9 w-full min-w-0 rounded-md bg-navy-light px-2 font-medium text-white"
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
        <p className="min-w-0 break-words font-medium leading-tight text-white">{me.club.name}</p>
      )}
    </div>
  );
}

function Person() {
  const { me, refresh } = useMe();
  if (!me.login_required && !me.club.is_demo) return null;
  return (
    <div className="border-t border-white/12 pt-3">
      <p className="truncate px-3 font-medium text-white">{me.user.name}</p>
      {!me.club.is_demo && <p className="truncate px-3 text-xs text-navy-text">{me.user.email}</p>}
      <button
        type="button"
        className={`${linkClass} ${idleClass} mt-1`}
        onClick={async () => {
          await signOut().catch(() => undefined);
          await refresh();
        }}
      >
        <LogOut className="size-4.5" aria-hidden />
        {me.club.is_demo ? "Leave the demo" : "Sign out"}
      </button>
    </div>
  );
}

export function Wordmark({ light = false }: { light?: boolean }) {
  return (
    <span className={`flex items-center gap-2.5 font-display text-lg font-bold ${light ? "text-white" : ""}`}>
      <svg viewBox="0 0 24 24" className="size-7" aria-hidden>
        <rect x="4" y="2" width="16" height="20" rx="3" fill={light ? "var(--color-gold)" : "var(--color-navy)"} />
        <rect x="9" y="4.5" width="6" height="1.5" rx="0.75" fill={light ? "var(--color-navy)" : "white"} />
        <path
          d="m8.5 13.5 2.5 2.5 4.75-5"
          fill="none"
          stroke={light ? "var(--color-navy)" : "var(--color-gold)"}
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      CertifyPro
    </span>
  );
}

const onApple = /Mac|iPhone|iPad/.test(navigator.userAgent);

export default function Shell() {
  const { me, can } = useMe();
  const [open, setOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const { pathname } = useLocation();
  // The design editor needs the room
  const wide = pathname.startsWith("/templates/design");
  const organiser = can("organiser");

  useEffect(() => {
    setOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    if (!organiser) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearching(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [organiser]);

  return (
    <div className="min-h-dvh bg-panel lg:grid lg:grid-cols-[16rem_minmax(0,1fr)]">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-white focus:px-3 focus:py-2">
        Skip to content
      </a>

      <aside className="hidden bg-navy lg:block">
        <div className="sticky top-0 flex h-screen flex-col gap-6 overflow-hidden p-4">
          <Rosette className="absolute -bottom-32 -left-28 size-96 text-white/9" />
          <Link to="/" className="rounded-lg px-2 pt-2 focus-visible:outline-gold">
            <Wordmark light />
          </Link>
          <ClubName />
          <div className="relative min-h-0 flex-1 overflow-y-auto">
            <Navigation />
          </div>
          <div className="relative">
            <Person />
          </div>
        </div>
      </aside>

      <div className="min-w-0">
        <div className="sticky top-0 z-20 bg-navy lg:hidden">
          <div className="flex items-center justify-between px-4 py-2.5">
            <Link to="/">
              <Wordmark light />
            </Link>
            <div className="flex">
              {organiser && (
                <button type="button" className="grid size-11 place-items-center rounded-lg text-white hover:bg-white/10" aria-label="Search" onClick={() => setSearching(true)}>
                  <Search className="size-5" aria-hidden />
                </button>
              )}
              <button
                type="button"
                className="grid size-11 place-items-center rounded-lg text-white hover:bg-white/10"
                aria-expanded={open}
                aria-label={open ? "Close menu" : "Open menu"}
                onClick={() => setOpen(!open)}
              >
                {open ? <X className="size-5" aria-hidden /> : <Menu className="size-5" aria-hidden />}
              </button>
            </div>
          </div>
          {open && (
            <div className="space-y-4 border-t border-white/12 p-3">
              <ClubName />
              <Navigation />
              <Person />
            </div>
          )}
        </div>

        {organiser && (
          <div className="sticky top-0 z-20 hidden border-b border-line bg-white/90 backdrop-blur lg:block">
            <div className={`mx-auto flex h-16 items-center justify-between gap-6 px-8 ${wide ? "max-w-[100rem]" : "max-w-7xl"}`}>
              <button
                type="button"
                onClick={() => setSearching(true)}
                className="flex h-10 w-full max-w-md items-center gap-3 rounded-lg border border-line bg-panel px-3 text-left text-muted hover:border-field/60"
              >
                <Search className="size-4" aria-hidden />
                <span className="flex-1">Search people, batches and designs</span>
                <kbd className="rounded border border-line bg-white px-1.5 py-0.5 font-sans text-xs">{onApple ? "⌘ K" : "Ctrl K"}</kbd>
              </button>
              <Link to="/batches/new" className={buttonClass("primary")}>
                <Plus className="size-4" aria-hidden />
                New batch
              </Link>
            </div>
          </div>
        )}

        <main id="content" className={`mx-auto w-full px-4 py-6 sm:px-8 sm:py-8 ${wide ? "max-w-[100rem]" : "max-w-7xl"}`}>
          {me.club.is_demo && (
            <Notice className="mb-6">This is a private demo with made-up people. It is deleted a day after you opened it.</Notice>
          )}
          <Outlet />
        </main>
      </div>
      {searching && <CommandPalette onClose={() => setSearching(false)} />}
    </div>
  );
}
