import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import {
  cancelInvite,
  changePassword,
  changeRole,
  createInvite,
  getClub,
  getSettings,
  removeClubLogo,
  removeMember,
  renameClub,
  saveSettings,
  setClubLogo,
  type AppSettings,
  type Role,
} from "../api";
import { useMe } from "../auth";
import { Button, inputClass, Loading, LoadError, Notice, PageHeader, TextField } from "../components/ui";
import { isPrivateAddress, useLoad } from "../util";

type Result = { tone: "success" | "error"; text: string };

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-10 gap-y-4 pb-10 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <div>
        <h2 className="font-display text-lg font-bold">{title}</h2>
        {description && <p className="mt-1 text-muted">{description}</p>}
      </div>
      <div className="max-w-2xl rounded-xl border border-line bg-white p-5 sm:p-6">{children}</div>
    </section>
  );
}

/** Runs an action, then says how it went. */
function useAction() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result>();
  const run = async (action: () => Promise<unknown>, success?: string) => {
    setBusy(true);
    setResult(undefined);
    try {
      await action();
      if (success) setResult({ tone: "success", text: success });
      return true;
    } catch (failure) {
      setResult({ tone: "error", text: (failure as Error).message });
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, run, notice: result && <Notice tone={result.tone}>{result.text}</Notice> };
}

export default function SettingsPage() {
  const { me, can } = useMe();
  return (
    <>
      <PageHeader title="Settings" />
      {can("owner") && <ClubSection />}
      {can("organiser") && me.login_required && <MembersSection />}
      {me.user.is_admin && <SiteSection />}
      {me.login_required && !me.club.is_demo && <PasswordSection />}
    </>
  );
}

function ClubSection() {
  const { me, refresh } = useMe();
  const [name, setName] = useState(me.club.name);
  const { busy, run, notice } = useAction();
  const change = (action: () => Promise<unknown>, success: string) =>
    run(async () => {
      await action();
      await refresh();
    }, success);
  return (
    <Section title={me.login_required ? "Club" : "Workspace"} description="Shown to anyone who checks one of your cards or certificates.">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void change(() => renameClub(name), "Name saved.");
        }}
      >
        <div className="flex items-end gap-2">
          <div className="flex-1">
            <TextField label="Name" required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} />
          </div>
          <Button type="submit" busy={busy} disabled={name.trim() === me.club.name}>
            Save name
          </Button>
        </div>
        <div className="flex items-center gap-4">
          {me.club.logo ? (
            <img src={me.club.logo} alt="Club logo" className="size-16 rounded-md border border-line object-contain p-1" />
          ) : (
            <span className="grid size-16 place-items-center rounded-md border border-dashed border-field text-xs text-muted">No logo</span>
          )}
          <label className="flex min-h-9 items-center rounded-md border border-line px-3.5 font-medium hover:bg-panel focus-within:outline-2 focus-within:outline-accent">
            {me.club.logo ? "Change logo" : "Add logo"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file) void change(() => setClubLogo(file), "Logo saved.");
              }}
            />
          </label>
          {me.club.logo && (
            <Button variant="quiet" onClick={() => change(removeClubLogo, "Logo removed.")}>
              Remove
            </Button>
          )}
        </div>
        {notice}
      </form>
    </Section>
  );
}

const ROLES: [Role, string, string][] = [
  ["volunteer", "Volunteer", "Checks people in"],
  ["organiser", "Organiser", "Makes designs and batches"],
  ["owner", "Owner", "Everything, including members"],
];
const roleName = (role: Role) => ROLES.find(([value]) => value === role)![1];

function RoleSelect({ value, onChange, label }: { value: Role; onChange: (role: Role) => void; label: string }) {
  return (
    <select aria-label={label} className={inputClass} value={value} onChange={(event) => onChange(event.target.value as Role)}>
      {ROLES.map(([role, title]) => (
        <option key={role} value={role}>
          {title}
        </option>
      ))}
    </select>
  );
}

function MembersSection() {
  const { me, can, refresh } = useMe();
  const { data: club, error, reload } = useLoad(getClub, []);
  const { busy, run, notice } = useAction();
  const [role, setRole] = useState<Role>("volunteer");
  const [email, setEmail] = useState("");
  const [invite, setInvite] = useState<{ link: string; emailed: boolean }>();
  const [copied, setCopied] = useState(false);
  const [removing, setRemoving] = useState("");
  const owner = can("owner");

  const change = async (action: () => Promise<unknown>) => {
    if (await run(action)) {
      setRemoving("");
      await Promise.all([reload(), refresh()]);
    }
  };

  return (
    <Section title="Members" description={ROLES.map(([, title, text]) => `${title}: ${text.toLowerCase()}.`).join(" ")}>
      {error ? (
        <LoadError message={error} retry={reload} />
      ) : !club ? (
        <Loading label="Loading members" />
      ) : (
        <div className="space-y-5">
          <ul className="divide-y divide-line border-y border-line">
            {club.members.map((member) => (
              <li key={member.user_id} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5">
                <div className="min-w-0 flex-1 basis-48">
                  <p className="truncate font-medium">
                    {member.name}
                    {member.user_id === me.user.id && <span className="font-normal text-muted"> (you)</span>}
                  </p>
                  {!me.club.is_demo && <p className="truncate text-xs text-muted">{member.email}</p>}
                </div>
                {!owner ? (
                  <span className="text-muted">{roleName(member.role)}</span>
                ) : removing === member.user_id ? (
                  <>
                    <Button className="border-bad text-bad" busy={busy} onClick={() => change(() => removeMember(member.user_id))}>
                      Remove {member.name}
                    </Button>
                    <Button onClick={() => setRemoving("")}>Keep</Button>
                  </>
                ) : (
                  <>
                    <RoleSelect label={`Role of ${member.name}`} value={member.role} onChange={(next) => change(() => changeRole(member.user_id, next))} />
                    <Button variant="quiet" aria-label={`Remove ${member.name}`} onClick={() => setRemoving(member.user_id)}>
                      Remove
                    </Button>
                  </>
                )}
              </li>
            ))}
            {club.invites.map((open) => (
              <li key={open.id} className="flex items-center gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{open.email ?? "Invitation link"}</p>
                  <p className="text-xs text-muted">Invited as {roleName(open.role).toLowerCase()}, not used yet</p>
                </div>
                {owner && (
                  <Button variant="quiet" onClick={() => change(() => cancelInvite(open.id))}>
                    Cancel invitation
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {notice}
          {owner && !me.club.is_demo && (
            <form
              className="space-y-3"
              onSubmit={(event) => {
                event.preventDefault();
                void change(async () => {
                  setInvite(await createInvite(role, email.trim()));
                  setEmail("");
                  setCopied(false);
                });
              }}
            >
              <h3 className="font-medium">Invite someone</h3>
              <div className="flex flex-wrap items-end gap-2">
                <div className="flex-1 basis-52">
                  <TextField label="Email (optional)" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
                </div>
                <RoleSelect label="Role for the new member" value={role} onChange={setRole} />
                <Button type="submit" variant="primary" busy={busy}>
                  Create invitation
                </Button>
              </div>
              {invite && (
                <Notice tone="success" title={invite.emailed ? "Invitation sent" : "Send them this link"}>
                  <p>It works once, for 7 days. You won't see it again after leaving this page.</p>
                  <div className="mt-2 flex gap-2">
                    <input readOnly aria-label="Invitation link" className={`${inputClass} w-full text-ink`} value={invite.link} onFocus={(event) => event.target.select()} />
                    <Button onClick={() => navigator.clipboard.writeText(invite.link).then(() => setCopied(true))}>{copied ? "Copied" : "Copy"}</Button>
                  </div>
                </Notice>
              )}
            </form>
          )}
        </div>
      )}
    </Section>
  );
}

function SiteSection() {
  const { me } = useMe();
  const { data, error, reload } = useLoad(getSettings, []);
  const [form, setForm] = useState<AppSettings>();
  const { busy, run, notice } = useAction();
  useEffect(() => {
    if (data) setForm(data);
  }, [data]);

  return (
    <Section title="This site" description="Applies to every club here. Only you can change it, because you run this installation.">
      {error && !form ? (
        <LoadError message={error} retry={reload} />
      ) : !form ? (
        <Loading label="Loading settings" />
      ) : (
        <form
          className="space-y-5"
          onSubmit={(event) => {
            event.preventDefault();
            void run(async () => setForm(await saveSettings(form)), "Saved. New batches will use it.");
          }}
        >
          {!me.login_required && (
            <Notice tone="warning" title="Login is off">
              Anyone who can open this address sees every participant. Before other people can reach it, set LOGIN_REQUIRED=true in the .env file and restart.
            </Notice>
          )}
          <div>
            <TextField
              label="Web address"
              type="url"
              required
              value={form.public_app_url}
              onChange={(event) => setForm({ ...form, public_app_url: event.target.value })}
              hint="Where people open this app. QR codes and links point here."
            />
            {form.public_app_url && isPrivateAddress(form.public_app_url) && (
              <Notice tone="warning" className="mt-3">
                This address only works on this computer. Phones that scan a card won't be able to open it.
              </Notice>
            )}
          </div>
          <div>
            <label htmlFor="dpi" className="mb-1 block font-medium">
              Image quality
            </label>
            <select
              id="dpi"
              className={`${inputClass} w-full`}
              value={form.output_dpi}
              onChange={(event) => setForm({ ...form, output_dpi: Number(event.target.value) as AppSettings["output_dpi"] })}
            >
              <option value={150}>Screen, 150 DPI (smallest files)</option>
              <option value={300}>Print, 300 DPI (recommended)</option>
              <option value={600}>High quality print, 600 DPI (large files, slower)</option>
            </select>
            <p className="mt-1 text-xs text-muted">Applies to PNG images. PDFs are always full quality.</p>
          </div>
          {notice}
          <Button type="submit" variant="primary" busy={busy}>
            Save
          </Button>
        </form>
      )}
    </Section>
  );
}

function PasswordSection() {
  const { busy, run, notice } = useAction();
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const done = await run(
      () => changePassword(String(values.get("current")), String(values.get("password"))),
      "Password changed. Other devices were signed out.",
    );
    if (done) form.reset();
  };
  return (
    <Section title="Password">
      <form onSubmit={submit} className="space-y-4">
        <TextField label="Current password" name="current" type="password" autoComplete="current-password" required />
        <TextField label="New password" name="password" type="password" autoComplete="new-password" required minLength={8} maxLength={200} hint="At least 8 characters" />
        {notice}
        <Button type="submit" busy={busy}>
          Change password
        </Button>
      </form>
    </Section>
  );
}
