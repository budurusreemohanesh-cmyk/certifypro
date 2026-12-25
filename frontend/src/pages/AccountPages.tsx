import { useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { acceptInvite, forgotPassword, getOptions, readInvite, resetPassword, signIn, signUp, type Role } from "../api";
import { useAuth } from "../auth";
import { Rosette } from "../components/Guilloche";
import { Wordmark } from "../components/Shell";
import { Button, buttonClass, Loading, Notice, TextField } from "../components/ui";
import { useLoad } from "../util";

/** Only paths on this site, so a crafted link can't send someone elsewhere after signing in. */
const safeNext = (next: string | null) => (next && /^\/(?![/\\])/.test(next) && !/[\\\t\r\n]/.test(next) ? next : "/overview");

function Frame({ title, intro, children, footer }: { title: string; intro?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="relative flex min-h-dvh flex-col items-center overflow-hidden bg-navy px-4 py-10 sm:py-16">
      <title>{`${title} | CertifyPro`}</title>
      <Rosette className="absolute -bottom-72 -right-40 size-[46rem] text-gold/15" />
      <Link to="/" className="relative mb-7 rounded-lg focus-visible:outline-gold">
        <Wordmark light />
      </Link>
      <main className="relative w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl sm:p-9">
        <h1 className="font-display text-2xl font-bold">{title}</h1>
        {intro && <div className="mt-1 text-muted">{intro}</div>}
        <div className="mt-6">{children}</div>
      </main>
      {footer && <p className="relative mt-6 text-navy-text [&_a]:text-white">{footer}</p>}
    </div>
  );
}

const linkClass = "font-medium text-accent hover:underline";

/** Runs a form's action and shows its problem, if any. */
function useSubmit(action: (values: Record<string, string>) => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    setBusy(true);
    setProblem("");
    try {
      await action(values);
    } catch (failure) {
      setProblem((failure as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return { busy, problem: problem ? <Notice tone="error">{problem}</Notice> : null, onSubmit };
}

const NewPassword = ({ label = "Password" }: { label?: string }) => (
  <TextField label={label} name="password" type="password" autoComplete="new-password" required minLength={8} maxLength={200} hint="At least 8 characters" />
);

export function SignInPage() {
  const { me, refresh } = useAuth();
  const [params] = useSearchParams();
  const { data: options } = useLoad(getOptions, []);
  const { busy, problem, onSubmit } = useSubmit(async ({ email, password }) => {
    await signIn({ email, password });
    await refresh();
  });
  if (me) return <Navigate to={safeNext(params.get("next"))} replace />;
  return (
    <Frame
      title="Sign in"
      footer={
        options?.signup && (
          <>
            New here?{" "}
            <Link to="/signup" className={linkClass}>
              Create a club account
            </Link>
          </>
        )
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        {params.has("changed") && <Notice tone="success">Password changed. Sign in with the new one.</Notice>}
        <TextField label="Email" name="email" type="email" autoComplete="username" required autoFocus />
        <TextField label="Password" name="password" type="password" autoComplete="current-password" required />
        {problem}
        <Button type="submit" variant="primary" className="w-full" busy={busy}>
          Sign in
        </Button>
        <Link to="/forgot" className={`${linkClass} block text-center`}>
          Forgot your password?
        </Link>
      </form>
    </Frame>
  );
}

export function SignUpPage() {
  const { me, refresh } = useAuth();
  const { busy, problem, onSubmit } = useSubmit(async ({ name, club_name, email, password }) => {
    await signUp({ name, club_name, email, password });
    await refresh();
  });
  if (me) return <Navigate to="/overview" replace />;
  return (
    <Frame
      title="Create your club"
      intro="Your designs and people stay private to your club."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" className={linkClass}>
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-4">
        <TextField label="Club or event name" name="club_name" autoComplete="organization" required maxLength={120} autoFocus hint="People see this when they check a card" />
        <TextField label="Your name" name="name" autoComplete="name" required maxLength={120} />
        <TextField label="Email" name="email" type="email" autoComplete="username" required />
        <NewPassword />
        {problem}
        <Button type="submit" variant="primary" className="w-full" busy={busy}>
          Create club
        </Button>
      </form>
    </Frame>
  );
}

export function ForgotPage() {
  const [sent, setSent] = useState(false);
  const { busy, problem, onSubmit } = useSubmit(async ({ email }) => {
    await forgotPassword(email);
    setSent(true);
  });
  return (
    <Frame
      title="Reset your password"
      footer={
        <Link to="/login" className={linkClass}>
          Back to sign in
        </Link>
      }
    >
      {sent ? (
        <Notice tone="success" title="Check your email">
          If that address has an account, a link is on its way. It works for one hour.
        </Notice>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <TextField label="Email" name="email" type="email" autoComplete="username" required autoFocus />
          {problem}
          <Button type="submit" variant="primary" className="w-full" busy={busy}>
            Send reset link
          </Button>
        </form>
      )}
    </Frame>
  );
}

export function ResetPage() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const { refresh } = useAuth();
  const { busy, problem, onSubmit } = useSubmit(async ({ password }) => {
    await resetPassword(token, password);
    await refresh();
    navigate("/login?changed", { replace: true });
  });
  return (
    <Frame title="Choose a new password">
      <form onSubmit={onSubmit} className="space-y-4">
        <NewPassword label="New password" />
        {problem}
        <Button type="submit" variant="primary" className="w-full" busy={busy}>
          Change password
        </Button>
      </form>
    </Frame>
  );
}

const ROLE_INTRO: Record<Role, string> = {
  owner: "You'll be able to do everything, including managing members.",
  organiser: "You'll be able to make designs, cards and certificates.",
  volunteer: "You'll be able to check people in at the door.",
};

export function InvitePage() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const { me, refresh } = useAuth();
  const { data: invite, error } = useLoad(() => readInvite(token), [token]);
  const { busy, problem, onSubmit } = useSubmit(async ({ name, email, password }) => {
    await acceptInvite(token, me ? {} : { name: name || undefined, email, password });
    await refresh();
    navigate(invite?.role === "volunteer" ? "/check-in" : "/overview", { replace: true });
  });

  if (error) {
    return (
      <Frame title="This invitation can't be used">
        <p className="mb-5">{error}</p>
        <Link to="/" className={buttonClass()}>
          Go to the start
        </Link>
      </Frame>
    );
  }
  if (!invite) return <Loading label="Opening your invitation" />;
  return (
    <Frame title={`Join ${invite.club_name}`} intro={ROLE_INTRO[invite.role]}>
      <form onSubmit={onSubmit} className="space-y-4">
        {me ? (
          <p>
            You're signed in as <span className="font-medium">{me.user.email}</span>.
          </p>
        ) : (
          <>
            <TextField label="Your name" name="name" autoComplete="name" maxLength={120} hint="Leave empty if you already have an account" autoFocus />
            <TextField label="Email" name="email" type="email" autoComplete="username" required defaultValue={invite.email ?? ""} />
            <NewPassword />
          </>
        )}
        {problem}
        <Button type="submit" variant="primary" className="w-full" busy={busy}>
          Join club
        </Button>
      </form>
    </Frame>
  );
}
