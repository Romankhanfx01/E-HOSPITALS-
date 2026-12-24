/** Typed client for the committed OpenAPI contract. No hand-written endpoint types. */
import type { components, paths } from "./generated/api";

export type Schemas = components["schemas"];
type ApiPath = keyof paths;

export interface ApiErrorBody {
  code: string;
  message: string;
  correlation_id: string;
}

/** Generic error envelope from the backend (no sensitive fields are echoed). */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly correlationId: string;

  constructor(status: number, body: Partial<ApiErrorBody> | null) {
    super(body?.message ?? "The request could not be completed");
    this.name = "ApiError";
    this.status = status;
    this.code = body?.code ?? "UNKNOWN";
    this.correlationId = body?.correlation_id ?? "";
  }
}

export interface ApiClientConfig {
  baseUrl?: string;
  fetchFn?: typeof fetch;
  getAccessToken?: () => string | null;
  getRefreshToken?: () => string | null;
  onTokens?: (tokens: Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]) => void;
  onAuthLost?: () => void;
}

/**
 * Thin transport over native fetch. Every path and payload type comes from
 * `generated/api.d.ts`, produced from `packages/api-contract/openapi.json`.
 */
export class ApiClient {
  constructor(private readonly config: ApiClientConfig = {}) {}

  private url(path: ApiPath): string {
    return `${this.config.baseUrl ?? ""}${path}`;
  }

  private async raw<T>(path: ApiPath, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set("Accept", "application/json");
    if (init.body !== undefined) headers.set("Content-Type", "application/json");
    const token = this.config.getAccessToken?.();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const fetchFn = this.config.fetchFn ?? fetch;
    let response: Response;
    try {
      response = await fetchFn(this.url(path), { ...init, headers });
    } catch {
      throw new ApiError(0, { code: "NETWORK_ERROR", message: "Service is unavailable", correlation_id: "" });
    }
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(response.status, payload as Partial<ApiErrorBody> | null);
    }
    return payload as T;
  }

  private async request<T>(path: ApiPath, init: RequestInit = {}, canRetry = true): Promise<T> {
    try {
      return await this.raw<T>(path, init);
    } catch (error) {
      const isExpired =
        error instanceof ApiError &&
        error.status === 401 &&
        path !== "/api/v1/auth/refresh" &&
        this.config.getRefreshToken?.() !== undefined &&
        this.config.getRefreshToken?.() !== null;
      if (!isExpired || !canRetry) {
        if (error instanceof ApiError && error.status === 401) this.config.onAuthLost?.();
        throw error;
      }
      try {
        const refreshed = await this.refresh({ refresh_token: this.config.getRefreshToken?.() ?? "" });
        // Hand new tokens back to the host so the retried call and later ones
        // use the rotated access token.
        this.config.onTokens?.(refreshed);
        return await this.raw<T>(path, init);
      } catch {
        this.config.onAuthLost?.();
        throw error;
      }
    }
  }

  private json(body: unknown): RequestInit {
    return { method: "POST", body: JSON.stringify(body) };
  }

  login(body: Schemas["LoginRequest"]): Promise<Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]> {
    return this.raw("/api/v1/auth/login", this.json(body));
  }

  refresh(body: Schemas["RefreshRequest"]): Promise<Schemas["ehospital__modules__identity__api__schemas__TokenResponse"]> {
    return this.raw("/api/v1/auth/refresh", this.json(body));
  }

  logout(): Promise<Schemas["MessageResponse"]> {
    return this.request("/api/v1/auth/logout", { method: "POST" });
  }

  me(): Promise<Schemas["UserResponse"]> {
    return this.request("/api/v1/auth/me");
  }

  changePassword(body: Schemas["ChangePasswordRequest"]): Promise<Schemas["MessageResponse"]> {
    return this.request("/api/v1/auth/change-password", this.json(body));
  }

  beginTotpEnrollment(
    body: Schemas["BeginTOTPEnrollmentRequest"],
  ): Promise<Schemas["TOTPEnrollmentResponse"]> {
    return this.raw("/api/v1/auth/totp/enroll/begin", this.json(body));
  }

  enrollTotp(body: Schemas["TOTPEnrollRequest"]): Promise<Schemas["TOTPEnrollmentResponse"]> {
    return this.request("/api/v1/auth/totp/enroll", this.json(body));
  }

  private patientPath(template: ApiPath, patientId: string): ApiPath {
    return template.replace("{patient_id}", encodeURIComponent(patientId)) as ApiPath;
  }

  searchPatients(params: {
    q: string;
    limit?: number;
    offset?: number;
  }): Promise<Schemas["PatientSearchResponse"]> {
    const query = new URLSearchParams({ q: params.q });
    if (params.limit !== undefined) query.set("limit", String(params.limit));
    if (params.offset !== undefined) query.set("offset", String(params.offset));
    const path = `/api/v1/patients/search?${query.toString()}` as ApiPath;
    return this.request(path);
  }

  registerPatient(body: Schemas["PatientCreateRequest"]): Promise<Schemas["PatientResponse"]> {
    return this.request("/api/v1/patients/", this.json(body));
  }

  createTemporaryPatient(
    body: Schemas["TemporaryPatientCreateRequest"],
  ): Promise<Schemas["PatientResponse"]> {
    return this.request("/api/v1/patients/temporary", this.json(body));
  }

  getPatient(patientId: string): Promise<Schemas["PatientResponse"]> {
    return this.request(this.patientPath("/api/v1/patients/{patient_id}", patientId));
  }

  updatePatient(
    patientId: string,
    body: Schemas["PatientUpdateRequest"],
  ): Promise<Schemas["PatientResponse"]> {
    return this.request(this.patientPath("/api/v1/patients/{patient_id}", patientId), {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  }

  checkDuplicates(patientId: string): Promise<Schemas["DuplicateCheckResponse"]> {
    return this.request(
      this.patientPath("/api/v1/patients/{patient_id}/duplicates", patientId),
    );
  }

  recordConsent(
    patientId: string,
    body: Schemas["ConsentRequest"],
  ): Promise<Schemas["PatientResponse"]> {
    return this.request(
      this.patientPath("/api/v1/patients/{patient_id}/consents", patientId),
      this.json(body),
    );
  }

  mergePatients(body: Schemas["PatientMergeRequest"]): Promise<Schemas["PatientResponse"]> {
    return this.request("/api/v1/patients/merge", this.json(body));
  }

  openBreakGlass(
    patientId: string,
    body: Schemas["BreakGlassRequest"],
  ): Promise<Schemas["BreakGlassResponse"]> {
    return this.request(
      this.patientPath("/api/v1/patients/{patient_id}/break-glass", patientId),
      this.json(body),
    );
  }

  recordPatientDeceased(
    patientId: string,
    body: Schemas["RecordDeceasedRequest"],
  ): Promise<Schemas["PatientResponse"]> {
    return this.request(
      this.patientPath("/api/v1/patients/{patient_id}/deceased", patientId),
      this.json(body),
    );
  }

  getPatientTimeline(patientId: string): Promise<Schemas["PatientTimelineResponse"]> {
    return this.request(this.patientPath("/api/v1/patients/{patient_id}/timeline", patientId));
  }

  createOrder(
    body: Schemas["OrderCreateRequest"],
    idempotencyKey: string,
  ): Promise<Schemas["OrderResponse"]> {
    return this.request("/api/v1/orders", {
      ...this.json(body),
      headers: { "Idempotency-Key": idempotencyKey },
    });
  }

  listAppointments(params: {
    fromAt?: string;
    toAt?: string;
  } = {}): Promise<Schemas["AppointmentListResponse"]> {
    const query = new URLSearchParams();
    if (params.fromAt) query.set("from_at", params.fromAt);
    if (params.toAt) query.set("to_at", params.toAt);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request(`/api/v1/reception/appointments${suffix}` as ApiPath);
  }

  createAppointment(
    body: Schemas["AppointmentCreateRequest"],
  ): Promise<Schemas["AppointmentResponse"]> {
    return this.request("/api/v1/reception/appointments", this.json(body));
  }

  cancelAppointment(
    appointmentId: string,
    body: Schemas["AppointmentActionRequest"],
  ): Promise<Schemas["AppointmentResponse"]> {
    return this.request(
      `/api/v1/reception/appointments/${encodeURIComponent(appointmentId)}/cancel` as ApiPath,
      this.json(body),
    );
  }

  listMedicines(params: { q?: string; status?: string; branch_id?: string }): Promise<Schemas["MedicineResponse"][]> {
    const query = new URLSearchParams();
    if (params.q) query.set("q", params.q);
    if (params.status) query.set("status", params.status);
    if (params.branch_id) query.set("branch_id", params.branch_id);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request(`/api/v1/medicines${suffix}` as ApiPath);
  }

  /* Reception / visits — REC-04 */
  checkInVisit(body: Schemas["VisitCreateRequest"]): Promise<Schemas["VisitResponse"]> {
    return this.request("/api/v1/reception/visits", this.json(body));
  }

  /* Clinical / consultations — OPD-01 */
  listConsultations(params: { visitId?: string } = {}): Promise<Schemas["ConsultationResponse"][]> {
    const query = new URLSearchParams();
    if (params.visitId) query.set("visit_id", params.visitId);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request(`/api/v1/clinical/consultations${suffix}` as ApiPath);
  }

  createConsultation(body: Schemas["ConsultationCreateRequest"]): Promise<Schemas["ConsultationResponse"]> {
    return this.request("/api/v1/clinical/consultations", this.json(body));
  }

  finalizeConsultation(consultationId: string): Promise<Schemas["ConsultationResponse"]> {
    return this.request(
      `/api/v1/clinical/consultations/${encodeURIComponent(consultationId)}/finalize` as ApiPath,
      { method: "POST" },
    );
  }

  /* Clinical / prescriptions — OPD-02 */
  createPrescription(body: Schemas["PrescriptionCreateRequest"]): Promise<Schemas["PrescriptionResponse"]> {
    return this.request("/api/v1/clinical/prescriptions", this.json(body));
  }

  finalizePrescription(prescriptionId: string): Promise<Schemas["PrescriptionResponse"]> {
    return this.request(
      `/api/v1/clinical/prescriptions/${encodeURIComponent(prescriptionId)}/finalize` as ApiPath,
      { method: "POST" },
    );
  }
}
