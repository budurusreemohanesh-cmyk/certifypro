import type { Design } from "./editor/design";

/** Certificates and ID cards have separate endpoints. This file gives both the same shape. */
export type Kind = "certificate" | "id-card";
export type BatchStatus = "draft" | "validating" | "generating" | "completed" | "failed";
export type RecordStatus = "pending" | "generated" | "failed";

export interface TemplateField {
  key: string;
  label: string;
  required: boolean;
  source?: "spreadsheet" | "computed";
}

export interface Template {
  id: string;
  kind: Kind;
  name: string;
  fields: TemplateField[];
  created_at: string;
  built_in: boolean; // ships with the app, so it can't be changed
  editable: boolean; // made in the design editor
  design?: Design | null;
}

export interface BatchSummary {
  id: string;
  kind: Kind;
  event_name: string;
  template_id: string;
  template_name: string | null;
  status: BatchStatus;
  total_rows: number;
  completed_rows: number;
  failed_rows: number;
  created_at: string;
  completed_at: string | null;
}

export interface IssuedRecord {
  id: string;
  publicId: string;
  title: string;
  detail: string;
  status: RecordStatus;
  error: string | null;
  hasPhoto?: boolean;
  email: string | null;
  emailStatus: "queued" | "sent" | "failed" | null;
  emailError: string | null;
}

export interface BatchDetail extends BatchSummary {
  id_prefix?: string;
  column_mapping: Record<string, string>;
  suggested_mapping?: Record<string, string>;
  detected_columns: string[];
  sample_records: { row_index: number; data: Record<string, string> }[];
  uses_photos?: boolean;
  present?: number; // checked in at the door, ID cards only
  email: { queued: number; sent: number; failed: number };
  email_column: string | null;
  missing_files: number;
  outdated_links: number;
  records: IssuedRecord[];
  records_total: number;
}

export interface Validation {
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  invalid_row_indices: number[];
  row_errors: { row_index: number; row_number: number; errors: string[] }[];
}

export interface Preview {
  front: string;
  back?: string;
}

export interface AppSettings {
  public_app_url: string;
  output_dpi: 150 | 300 | 600;
}

export interface Verification {
  state: "valid" | "revoked" | "pending" | "not_found";
  kind: Kind;
  id: string;
  name?: string;
  event?: string;
  issuedAt?: string;
  issuer?: { name: string; logo: string | null } | null;
  details: [label: string, value: string][];
}

export type Role = "volunteer" | "organiser" | "owner";

export interface Me {
  user: { id: string; name: string; email: string; is_admin: boolean };
  club: { id: string; name: string; logo: string | null; is_demo: boolean };
  role: Role;
  clubs: { id: string; name: string }[];
  login_required: boolean;
  email_ready: boolean;
}

export interface Overview {
  totals: { cards: number; certificates: number; present: number; emailed: number; designs: number };
  attention: { kind: Kind; id: string; event_name: string; reason: "draft" | "failed" | "missing_files"; count: number; created_at: string }[];
  recent: BatchSummary[];
  events: EventSummary[];
}

export interface Person {
  kind: Kind;
  batch_id: string;
  id: string;
  name: string;
  event_name: string;
}

export interface ClubDetail {
  name: string;
  logo: string | null;
  members: { user_id: string; name: string; email: string; role: Role }[];
  invites: { id: string; role: Role; email: string | null; expires_at: number }[];
}

export interface PhotoOverview {
  total: number;
  with_photo: number;
  missing: { row_index: number; name: string; id: string }[];
  problems?: { file: string; reason: string }[];
}

export interface EventSummary {
  id: string;
  event_name: string;
  expected: number;
  present: number;
}

export interface Arrival {
  card_id: string;
  participant_id: string;
  name: string;
  role: string | null;
  team_name: string | null;
  at: number;
  by: string;
}

export type ScanResult = { expected: number; present: number } & (
  | ({ result: "welcome" | "repeat" } & Arrival)
  | ({ result: "cancelled" } & Omit<Arrival, "at" | "by">)
  | ({ result: "other_event"; event_name: string } & Omit<Arrival, "at" | "by">)
  | { result: "unknown"; scanned: string }
);

export interface EmailForm {
  column: string;
  subject: string;
  message: string;
}

export const KIND_LABEL: Record<Kind, { one: string; many: string }> = {
  "id-card": { one: "ID card", many: "ID cards" },
  certificate: { one: "certificate", many: "certificates" },
};

export class ApiError extends Error {
  status?: number;

  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

const BASE = import.meta.env.VITE_API_BASE_URL || "/api";

/** Called when the server no longer recognises this browser, for example after a password change. */
let onSignedOut = () => {};
export const whenSignedOut = (action: () => void) => {
  onSignedOut = action;
};

interface Options {
  params?: Record<string, string | number | undefined>;
  body?: unknown; // a FormData is sent as a form, anything else as JSON
}

async function send(method: string, path: string, { params, body }: Options = {}): Promise<Response> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) query.set(key, String(value));
  }
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}${query.size ? `?${query}` : ""}`, {
      method,
      credentials: "include",
      headers: body !== undefined && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(UNREACHABLE);
  }
  if (response.ok) return response;
  if (response.status === 401 && !path.startsWith("/auth/")) onSignedOut();
  const detail = await response
    .json()
    .then((data) => data?.detail)
    .catch(() => null);
  throw new ApiError(explain(response.status, detail), response.status);
}

const UNREACHABLE = "Can't reach the server. Check your connection, then try again.";

function explain(status: number, detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (typeof item === "string" ? item : String(item.msg ?? "").replace(/^Value error, /, "")))
      .join(" ");
  }
  if (status === 502 || status === 504) return UNREACHABLE;
  return "Something went wrong on the server. Try again in a moment.";
}

const json = async (method: string, path: string, options?: Options): Promise<any> => {
  const response = await send(method, path, options);
  return response.status === 204 ? undefined : response.json();
};

const batchPath = (kind: Kind, id = "") => `${kind === "id-card" ? "/id-cards" : ""}/batches${id && `/${id}`}`;
const templatePath = (kind: Kind, id = "") => `${kind === "id-card" ? "/id-cards" : ""}/templates${id && `/${id}`}`;
const cardPath = (id: string) => `/id-cards/cards/${id}`;

// --- Designs ---

const toTemplate = (kind: Kind, raw: any): Template => ({
  id: raw.id,
  kind,
  name: raw.name,
  fields: raw.field_schema.filter((field: TemplateField) => field.source !== "computed"),
  created_at: raw.created_at,
  built_in: Boolean(raw.built_in),
  editable: Boolean(raw.editable),
  design: raw.design,
});

export async function listTemplates(): Promise<Template[]> {
  const [cards, certificates] = await Promise.all([json("GET", templatePath("id-card")), json("GET", templatePath("certificate"))]);
  return [
    ...cards.map((raw: any) => toTemplate("id-card", raw)),
    ...certificates.map((raw: any) => toTemplate("certificate", raw)),
  ];
}

export async function getTemplate(kind: Kind, id: string): Promise<Template> {
  return toTemplate(kind, await json("GET", templatePath(kind, id)));
}

export async function uploadTemplate(kind: Kind, name: string, front: File, back?: File | null): Promise<Template> {
  const body = new FormData();
  body.append("name", name);
  body.append(kind === "id-card" ? "front" : "file", front);
  if (back) body.append("back", back);
  return toTemplate(kind, await json("POST", templatePath(kind), { body }));
}

/** Saves a design from the editor. Without an ID it becomes a new one. */
export async function saveDesign(
  kind: Kind,
  id: string | undefined,
  name: string,
  design: Design,
  files: { front: File; back?: File },
): Promise<string> {
  const body = new FormData();
  body.append("name", name);
  body.append("design", JSON.stringify(design));
  body.append(kind === "id-card" ? "front" : "file", files.front);
  if (files.back) body.append("back", files.back);
  return (await json(id ? "PUT" : "POST", templatePath(kind, id), { body })).id;
}

export const deleteTemplate = (kind: Kind, id: string): Promise<void> => json("DELETE", templatePath(kind, id));

/** Draws a design. Without values it shows sample text. */
export async function previewTemplate(
  kind: Kind,
  id: string,
  values?: Record<string, string>,
  eventName?: string,
  photoOf?: { batchId: string; rowIndex: number },
): Promise<Preview> {
  if (kind === "certificate") {
    return { front: (await json("POST", `${templatePath(kind, id)}/preview`, { body: values ?? {} })).svg };
  }
  const { front_svg, back_svg } = await json("POST", "/id-cards/templates/preview", {
    body: { template_id: id, sample_data: values, event_name: eventName, batch_id: photoOf?.batchId, row_index: photoOf?.rowIndex },
  });
  return { front: front_svg, back: back_svg };
}

/** Address of a small picture of a design. */
export const thumbnailUrl = (kind: Kind, id: string) => `${BASE}${templatePath(kind, id)}/thumbnail`;

// --- Overview ---

export const getOverview = (): Promise<Overview> => json("GET", "/overview");
export const searchPeople = (q: string): Promise<Person[]> => json("GET", "/overview/search", { params: { q } });
export const addSampleEvent = (): Promise<{ id: string }> => json("POST", "/overview/sample");

// --- Batches ---

export async function listBatches(): Promise<BatchSummary[]> {
  const [cards, certificates] = await Promise.all([
    json("GET", batchPath("id-card")),
    json("GET", batchPath("certificate"), { params: { limit: 1000 } }),
  ]);
  return [
    ...cards.map((raw: any) => ({ ...raw, kind: "id-card" })),
    ...certificates.map((raw: any) => ({ ...raw, kind: "certificate" })),
  ].sort((a, b) => b.created_at.localeCompare(a.created_at));
}

export async function createBatch(input: {
  kind: Kind;
  templateId: string;
  eventName: string;
  idPrefix: string;
  file: File;
}): Promise<string> {
  const body = new FormData();
  body.append("template_id", input.templateId);
  body.append("event_name", input.eventName);
  body.append("file", input.file);
  if (input.kind === "id-card") body.append("id_prefix", input.idPrefix);
  return (await json("POST", batchPath(input.kind), { body })).id;
}

export async function getBatch(
  kind: Kind,
  id: string,
  query: { search?: string; status?: RecordStatus | ""; limit?: number; offset?: number } = {},
): Promise<BatchDetail> {
  const data = await json("GET", batchPath(kind, id), {
    params: {
      search: query.search || undefined,
      status_filter: query.status || undefined,
      limit: query.limit,
      offset: query.offset,
    },
  });
  const records: IssuedRecord[] = (data.cards ?? data.certificates).map((raw: any) => ({
    id: raw.id,
    publicId: raw.participant_id ?? raw.certificate_id,
    title: raw.name ?? raw.title,
    detail: [raw.role, raw.team_name, raw.college].filter(Boolean).join(", "),
    status: raw.status,
    error: raw.error_message,
    hasPhoto: raw.has_photo,
    email: raw.email,
    emailStatus: raw.email_status,
    emailError: raw.email_error,
  }));
  return { ...data, kind, records, records_total: data.cards_total ?? data.certificates_total };
}

export const getProgress = (kind: Kind, id: string): Promise<Pick<BatchSummary, "status" | "completed_rows" | "failed_rows">> =>
  json("GET", `${batchPath(kind, id)}/progress`);

export const saveMapping = (kind: Kind, id: string, mapping: Record<string, string>, skipRows: number[] = []): Promise<void> =>
  json("PATCH", `${batchPath(kind, id)}/mapping`, { body: { column_mapping: mapping, excluded_row_indices: skipRows } });

export const validateBatch = (id: string): Promise<Validation> => json("POST", `/id-cards/batches/${id}/validate`);
export const generateBatch = (kind: Kind, id: string): Promise<void> => json("POST", `${batchPath(kind, id)}/generate`);
export const deleteBatch = (kind: Kind, id: string): Promise<void> => json("DELETE", batchPath(kind, id));

export async function previewRecord(kind: Kind, recordId: string): Promise<Preview> {
  if (kind === "certificate") {
    return { front: (await json("GET", `/batches/certificates/${recordId}/preview`)).svg };
  }
  const { front_svg, back_svg } = await json("GET", `${cardPath(recordId)}/preview`);
  return { front: front_svg, back: back_svg };
}

// --- Photos ---

export const getPhotos = (batchId: string): Promise<PhotoOverview> => json("GET", `/id-cards/batches/${batchId}/photos`);

export function uploadPhotos(batchId: string, files: File[], rowIndex?: number): Promise<PhotoOverview> {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  if (rowIndex !== undefined) body.append("row_index", String(rowIndex));
  return json("POST", `/id-cards/batches/${batchId}/photos`, { body });
}

export function replaceCardPhoto(cardId: string, file: File): Promise<void> {
  const body = new FormData();
  body.append("file", file);
  return json("POST", `${cardPath(cardId)}/photo`, { body });
}

// --- Email ---

export const sendTestEmail = (kind: Kind, id: string, form: EmailForm): Promise<{ sent_to: string }> =>
  json("POST", `${batchPath(kind, id)}/email/test`, { body: form });
export const emailBatch = (kind: Kind, id: string, form: EmailForm): Promise<{ queued: number; without_address: number }> =>
  json("POST", `${batchPath(kind, id)}/email`, { body: form });

// --- Check-in ---

export const listEvents = (): Promise<EventSummary[]> => json("GET", "/check-in/events");
export const getEvent = (id: string): Promise<EventSummary & { latest: Arrival[] }> => json("GET", `/check-in/${id}`);
export const checkIn = (id: string, code: string): Promise<ScanResult> => json("POST", `/check-in/${id}`, { body: { code } });
export const undoCheckIn = (id: string, cardId: string): Promise<void> => json("DELETE", `/check-in/${id}/${cardId}`);
export const attendancePath = (id: string) => `/check-in/${id}/export`;

// --- Accounts ---

export const getOptions = (): Promise<{ signup: boolean; demo: boolean; password_email: boolean }> => json("GET", "/auth/options");
export const getMe = (): Promise<Me> => json("GET", "/auth/me");
export const signUp = (body: { name: string; email: string; password: string; club_name: string }): Promise<void> =>
  json("POST", "/auth/signup", { body });
export const signIn = (body: { email: string; password: string }): Promise<void> => json("POST", "/auth/login", { body });
export const signOut = (): Promise<void> => json("POST", "/auth/logout");
export const tryDemo = (): Promise<void> => json("POST", "/auth/demo");
export const chooseClub = (club_id: string): Promise<void> => json("POST", "/auth/club", { body: { club_id } });
export const changePassword = (current: string, password: string): Promise<void> =>
  json("POST", "/auth/password", { body: { current, password } });
export const forgotPassword = (email: string): Promise<void> => json("POST", "/auth/forgot", { body: { email } });
export const resetPassword = (token: string, password: string): Promise<void> => json("POST", "/auth/reset", { body: { token, password } });
export const readInvite = (token: string): Promise<{ club_name: string; role: Role; email: string | null }> =>
  json("GET", `/auth/invite/${encodeURIComponent(token)}`);
export const acceptInvite = (token: string, body: { name?: string; email?: string; password?: string }): Promise<void> =>
  json("POST", `/auth/invite/${encodeURIComponent(token)}`, { body });

// --- Club ---

export const getClub = (): Promise<ClubDetail> => json("GET", "/club");
export const renameClub = (name: string): Promise<void> => json("PATCH", "/club", { body: { name } });
export function setClubLogo(file: File): Promise<void> {
  const body = new FormData();
  body.append("file", file);
  return json("PUT", "/club/logo", { body });
}
export const removeClubLogo = (): Promise<void> => json("DELETE", "/club/logo");
export const createInvite = (role: Role, email?: string): Promise<{ link: string; emailed: boolean }> =>
  json("POST", "/club/invites", { body: { role, email: email || undefined } });
export const cancelInvite = (id: string): Promise<void> => json("DELETE", `/club/invites/${id}`);
export const changeRole = (userId: string, role: Role): Promise<void> => json("PATCH", `/club/members/${userId}`, { body: { role } });
export const removeMember = (userId: string): Promise<void> => json("DELETE", `/club/members/${userId}`);

// --- Downloads ---

export type BatchDownload = "download-zip" | "download-pdf" | "download-sheet";

export const batchDownloadPath = (kind: Kind, id: string, type: BatchDownload) => `${batchPath(kind, id)}/${type}`;
export const recordDownloadPath = (kind: Kind, id: string) =>
  kind === "id-card" ? `${cardPath(id)}/download` : `/batches/certificates/${id}/download`;

/** Fetches a file first so that problems show up as a message, not as a broken download. */
export async function downloadFile(path: string): Promise<void> {
  const response = await send("GET", path);
  const disposition = response.headers.get("content-disposition") ?? "";
  const encoded = /filename\*=utf-8''([^;]+)/i.exec(disposition)?.[1];
  const name = encoded ? decodeURIComponent(encoded) : /filename="?([^";]+)"?/.exec(disposition)?.[1];
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name ?? "download";
  link.click();
  // Some browsers start reading the file only after this function returns
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

// --- Site settings and verification ---

export const getSettings = (): Promise<AppSettings> => json("GET", "/settings");
export const saveSettings = (body: AppSettings): Promise<AppSettings> => json("PUT", "/settings", { body });

/** Looks an ID up among ID cards first, then certificates. */
export async function verifyCredential(id: string): Promise<Verification> {
  const encoded = encodeURIComponent(id.trim());
  const card = await json("GET", `/id-cards/verify/${encoded}`);
  if (card.status !== "not_found") {
    const details: [string, string | null | undefined][] = [
      ["Role", card.role],
      ["Team", card.team_name],
      ["College", card.college],
    ];
    return {
      state: card.status,
      kind: "id-card",
      id: card.participant_id,
      name: card.name,
      event: card.event_name,
      issuedAt: card.issued_at,
      issuer: card.issued_by,
      details: details.filter((row): row is [string, string] => Boolean(row[1])),
    };
  }
  try {
    const certificate = await json("GET", `/verify/${encoded}`);
    const hidden = ["CERTIFICATE_ID", "VERIFICATION_URL", "ISSUED_DATE", "EVENT_NAME"];
    const details = Object.entries(certificate.field_values as Record<string, string>)
      .filter(([key, value]) => value && !hidden.includes(key))
      .map(([key, value]): [string, string] => [fieldLabel(key), value]);
    return {
      state: certificate.status === "generated" ? "valid" : "pending",
      kind: "certificate",
      id: certificate.certificate_id,
      event: certificate.event_name,
      issuedAt: certificate.issued_at,
      issuer: certificate.issued_by,
      details,
    };
  } catch (error) {
    if ((error as ApiError).status === 404) {
      return { state: "not_found", kind: "certificate", id: id.trim(), details: [] };
    }
    throw error;
  }
}

function fieldLabel(key: string): string {
  const words = key.replace(/_+/g, " ").trim().toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
