const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

export type RoleCode =
  | 'PLATFORM_ADMIN'
  | 'LENDER_OWNER'
  | 'LENDER_VIEWER'
  | 'COLLECTOR'
  | 'BORROWER';
export type QueueBucket = 'today' | 'overdue' | 'all';
export type FrequencyType = 'DAILY' | 'WEEKLY' | 'BIWEEKLY' | 'MONTHLY' | 'CUSTOM';

export interface UserSummary {
  id: string;
  email: string;
  full_name: string | null;
  status: string;
  lender_id: string | null;
  lender_name?: string | null;
  roles: RoleCode[];
  must_change_password: boolean;
  platform_manageable?: boolean | null;
}

interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
}

export interface BorrowerSummary {
  id: string;
  full_name: string;
  document_number: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  status: 'ACTIVE' | 'INACTIVE';
  portal_account: {
    user_account_id: string;
    email: string;
    status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
    created_at: string;
  } | null;
}

export type BorrowerSearchField = 'name' | 'document' | 'phone';

export interface BorrowerSearchPage {
  items: BorrowerSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface InstallmentSummary {
  id: string;
  installment_number: number;
  scheduled_due_date: string;
  adjusted_due_date: string | null;
  total_scheduled: string;
  total_balance: string;
  principal_balance: string;
  interest_balance: string;
  status: string;
}

export interface LoanSummary {
  id: string;
  borrower_id: string;
  borrower_name: string;
  principal_amount: string;
  total_payable: string;
  term_count: number;
  frequency_type: FrequencyType;
  status: string;
  start_date: string;
}

export interface LoanPage {
  items: LoanSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface LoanDetail extends LoanSummary {
  schedule: {
    installments: Array<InstallmentSummary & {
      principal_paid: string;
      interest_paid: string;
      principal_condoned: string;
      interest_condoned: string;
    }>;
  } | null;
}

export interface QueueItem {
  loan_id: string;
  borrower_id: string;
  borrower_name: string;
  installment_id: string;
  installment_number: number;
  scheduled_due_date: string;
  adjusted_due_date: string | null;
  effective_due_date: string;
  bucket: 'today' | 'overdue';
  status: string;
  principal_balance: string;
  interest_balance: string;
  total_balance: string;
}

export interface QueueResponse {
  as_of: string;
  bucket: QueueBucket;
  items: QueueItem[];
}

export interface AssignmentSummary {
  id: string;
  loan_id: string;
  collector_user_id: string;
  collector_name: string | null;
  collector_email: string;
  status: 'ACTIVE' | 'INACTIVE';
  assigned_at: string;
  unassigned_at: string | null;
}

export interface CollectorSummary {
  id: string;
  full_name: string | null;
  email: string;
  status: string;
  assigned_loans: number;
  borrowers_attended: number;
  collected_amount: string;
  last_settlement_date: string | null;
  last_settlement_status: string | null;
}

export interface CollectorLoan {
  id: string;
  borrower_id: string;
  borrower_name: string;
  loan_status: string;
  assignment_id: string | null;
}

export interface CollectorPayment {
  id: string;
  loan_id: string;
  borrower_name: string;
  received_at: string;
  amount_received: string;
  net_amount: string;
  payment_method: string;
  status: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface PlatformSummary {
  organizations: number;
  active_organizations: number;
  suspended_organizations: number;
  lender_accounts: number;
}

export interface PlatformOrganization {
  id: string;
  name: string;
  slug: string;
  status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
  created_at: string;
}

export interface LenderProfile {
  id: string;
  name: string;
  slug: string;
  status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
  created_at: string;
}

export interface OrganizationRegistration {
  name: string;
  slug?: string;
  owner_full_name: string;
  owner_document_number: string;
  owner_birth_date: string;
  owner_address: string;
  owner_phone?: string;
  owner_email: string;
  owner_password: string;
}

export interface PlatformAuditEntry {
  id: string;
  actor_user_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  lender_id: string | null;
  reason: string | null;
  created_at: string;
}

export interface CashPaymentItem {
  payment_id: string;
  loan_id: string;
  borrower_name: string;
  received_at: string;
  amount_received: string;
  payment_method: string;
  medium: 'CASH' | 'ELECTRONIC' | null;
  cash_amount: string | null;
  accounting_amount: string | null;
  issue: string | null;
  reviews: Array<{
    version: number;
    medium: 'CASH' | 'ELECTRONIC';
    verified_cash_received: string | null;
    reason: string;
    reviewed_by_user_id: string;
    reviewer_name: string;
    created_at: string;
  }>;
}

export interface CashPreview {
  cutoff_date: string;
  expected_amount: string | null;
  accounting_cash: string | null;
  accounting_electronic: string | null;
  cash_payment_count: number;
  payments: CashPaymentItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface CashSettlement {
  id: string;
  collector_user_id: string;
  collector_name: string;
  settlement_date: string;
  expected_amount: string;
  delivered_amount: string;
  difference: string;
  status: 'SUBMITTED' | 'OBSERVED' | 'CONFIRMED';
  observation: string | null;
  shortfall_justification: string | null;
  confirmed_by_user_id: string | null;
  confirmed_at: string | null;
  created_at: string;
  payment_count: number;
  reversal_incidents: number;
}

export interface CashSettlementDetail extends CashSettlement {
  confirmed_by_name: string | null;
  payments: CashPaymentItem[];
  payments_page: number;
  payments_page_size: number;
  deliveries: Array<{
    id: string;
    amount: string;
    registered_by_user_id: string;
    registered_by_name: string;
    created_at: string;
  }>;
}

export interface CollectorDashboardSummary {
  start_date: string;
  end_date: string;
  payment_count: number;
  collected_amount: string;
  borrowers_attended: number;
  cash_pending: string | null;
  cash_issue: string | null;
  last_settlement: CashSettlement | null;
  current_settlement_status: string | null;
}

export interface CollectorAttendedBorrower {
  borrower_id: string;
  borrower_name: string;
  payment_count: number;
  collected_amount: string;
}

export interface PaymentSummary {
  id: string;
  loan_id: string;
  amount_received: string;
  payment_method: string;
  received_at: string;
  status: string;
  notes: string | null;
  allocations: Array<{ installment_id: string; amount_total: string }>;
  reversals: ReversalSummary[];
}

export interface ReversalSummary {
  id: string;
  amount_reversed: string;
  reason: string;
  status: string;
  requested_by_user_id: string;
  dependent_operations: boolean;
}

export interface CondonationSummary {
  id: string;
  loan_id: string;
  installment_id: string;
  principal_amount: string;
  interest_amount: string;
  total_amount: string;
  reason: string;
  status: string;
}

export interface CreditBalanceSummary {
  borrower_id: string;
  currency: string;
  available_balance: string;
}

export interface OperationsDashboardSummary {
  currency: 'BOB';
  timezone: 'America/La_Paz';
  as_of: string;
  period_start: string;
  period_end: string;
  active_loan_count: number;
  active_portfolio_balance: string;
  overdue_installment_count: number;
  overdue_balance: string;
  due_today_installment_count: number;
  due_today_balance: string;
  cash_received_period: string;
  condoned_amount_period: string;
}

export type ReportMetric = 'active' | 'overdue' | 'today' | 'cash' | 'condoned';
type ReportItemBase = { borrower_name: string; loan_id: string };
export type ReportDetailItem =
  | (ReportItemBase & {
      kind: 'loan';
      disbursement_date: string | null;
      principal_balance: string;
      interest_balance: string;
      total_balance: string;
      loan_status: string;
    })
  | (ReportItemBase & {
      kind: 'installment';
      installment_number: number;
      due_date: string;
      scheduled_amount: string;
      paid_amount: string;
      balance: string;
      status: string;
      days_overdue: number;
      borrower_overdue_total: string | null;
    })
  | (ReportItemBase & {
      kind: 'payment' | 'reversal';
      payment_id: string;
      payment_received_at: string;
      amount_received: string;
      event_at: string;
      contribution: string;
      registered_by: string;
      allocations: Array<{ installment_number: number; amount: string }>;
      unapplied_amount: string;
      reversal_reason: string | null;
    })
  | (ReportItemBase & {
      kind: 'condonation';
      installment_number: number;
      amount: string;
      applied_at: string;
      applied_by: string | null;
      reason: string | null;
    });

export interface ReportDetailPage {
  snapshot_id: string;
  metric: ReportMetric;
  as_of: string;
  period_start: string;
  period_end: string;
  total_amount: string;
  total_count: number;
  page: number;
  page_size: number;
  items: ReportDetailItem[];
}

export type ExportReportType = 'portfolio' | 'loans' | 'installments' | 'cash' | 'overdue' | 'borrowers' | 'condonations';
export interface ExportReportFilters {
  report_type: ExportReportType;
  start_date: string;
  end_date: string;
  as_of: string;
  loan_id: string | null;
  status: string | null;
}
export interface ExportReportPage {
  snapshot_id: string;
  report_type: ExportReportType;
  title: string;
  filters: ExportReportFilters;
  captured_at: string;
  expires_at: string;
  total_amount: string | null;
  total_count: number;
  columns: string[];
  items: string[][];
  page: number;
  page_size: number;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

const ACCESS_TOKEN_KEY = 'appcredito.access_token';
const REFRESH_TOKEN_KEY = 'appcredito.refresh_token';
let refreshInFlight: Promise<boolean> | null = null;

function getTokens() {
  return {
    accessToken: sessionStorage.getItem(ACCESS_TOKEN_KEY),
    refreshToken: sessionStorage.getItem(REFRESH_TOKEN_KEY),
  };
}

function saveTokens(tokens: TokenResponse) {
  sessionStorage.setItem(ACCESS_TOKEN_KEY, tokens.access_token);
  sessionStorage.setItem(REFRESH_TOKEN_KEY, tokens.refresh_token);
}

export function clearSession() {
  sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_TOKEN_KEY);
}

async function refreshSession(): Promise<boolean> {
  const { refreshToken } = getTokens();
  if (!refreshToken) return false;
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    const response = await fetch(`${apiBaseUrl}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!response.ok) {
      clearSession();
      return false;
    }
    const tokens = (await response.json()) as TokenResponse;
    saveTokens(tokens);
    return true;
  })();

  try {
    return await refreshInFlight;
  } finally {
    refreshInFlight = null;
  }
}

async function requestResponse(
  path: string,
  init: RequestInit = {},
  retryAfterRefresh = true,
): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set('Content-Type', 'application/json');
  const { accessToken } = getTokens();
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);

  const response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers });
  if (response.status === 401 && retryAfterRefresh) {
    if (await refreshSession()) {
      return requestResponse(path, init, false);
    }
    clearSession();
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event('kapita:session-expired'));
    }
  }
  if (!response.ok) {
    let message = 'No se pudo completar la solicitud.';
    const responseText = await response.text();
    if (responseText) {
      try {
        const body = JSON.parse(responseText) as {
          detail?: string | Array<{ msg?: string }>;
        };
        if (typeof body.detail === 'string') message = body.detail;
        if (Array.isArray(body.detail)) {
          message = body.detail.map((item) => item.msg).filter(Boolean).join(' ');
        }
      } catch {
        message = responseText;
      }
    }
    throw new ApiError(message, response.status);
  }
  return response;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  retryAfterRefresh = true,
): Promise<T> {
  const response = await requestResponse(path, init, retryAfterRefresh);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function jsonBody(value: unknown): RequestInit {
  return { method: 'POST', body: JSON.stringify(value) };
}

export async function login(
  email: string,
  password: string,
  lenderSlug: string,
): Promise<UserSummary> {
  const tokens = await request<TokenResponse>(
    '/auth/login',
    jsonBody({ email, password, lender_slug: lenderSlug || null }),
    false,
  );
  saveTokens(tokens);
  return tokens.user;
}

export function currentUser() {
  return request<UserSummary>('/auth/me');
}

export async function changePassword(currentPassword: string, newPassword: string) {
  await request<void>(
    '/auth/change-password',
    jsonBody({ current_password: currentPassword, new_password: newPassword }),
  );
  clearSession();
}

export async function logout(): Promise<void> {
  const { refreshToken } = getTokens();
  try {
    if (refreshToken) {
      await request<void>('/auth/logout', jsonBody({ refresh_token: refreshToken }), false);
    }
  } finally {
    clearSession();
  }
}

export function getBorrowers() {
  return request<BorrowerSummary[]>('/borrowers');
}

export function searchBorrowers(field: BorrowerSearchField, query: string, page: number) {
  const params = new URLSearchParams({ field, query, page: String(page) });
  return request<BorrowerSearchPage>(`/borrowers/search?${params}`);
}

export function createBorrower(payload: {
  full_name: string;
  document_number?: string;
  phone?: string;
  email?: string | null;
}) {
  return request<BorrowerSummary>('/borrowers', jsonBody(payload));
}

export function updateBorrower(
  borrowerId: string,
  payload: {
    full_name: string;
    document_number: string | null;
    phone: string | null;
    email: string | null;
    address: string | null;
    status: 'ACTIVE' | 'INACTIVE';
  },
) {
  return request<BorrowerSummary>(`/borrowers/${borrowerId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function createBorrowerPortalAccount(
  borrowerId: string,
  payload: { email: string; password: string },
) {
  return request<{
    borrower_id: string;
    user_account_id: string;
    email: string;
    status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED';
    created_at: string;
  }>(`/borrowers/${borrowerId}/portal-account`, jsonBody(payload));
}

export function getMyBorrower() {
  return request<BorrowerSummary>('/borrowers/me');
}

export function getLoans() {
  return request<LoanSummary[]>('/loans');
}

export function getLoansPage(params: {
  page: number;
  pageSize: number;
  search?: string;
  status?: string;
  borrowerId?: string;
}) {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  });
  if (params.search) query.set('search', params.search);
  if (params.status) query.set('status', params.status);
  if (params.borrowerId) query.set('borrower_id', params.borrowerId);
  return request<LoanPage>(`/loans/page?${query}`);
}

export function getLoan(loanId: string) {
  return request<LoanDetail>(`/loans/${loanId}`);
}

export function createLoan(payload: {
  borrower_id: string;
  principal_amount: string;
  total_rate_percent: string;
  term_count: number;
  frequency_type: FrequencyType;
  frequency_config: Record<string, number>;
  start_date: string;
}) {
  return request<LoanDetail>('/loans', jsonBody(payload));
}

export function getCollectionQueue(bucket: QueueBucket) {
  return request<QueueResponse>(`/collections/queue?bucket=${bucket}`);
}

export function getOperationsDashboard(startDate?: string, endDate?: string) {
  const params = new URLSearchParams();
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);
  const queryString = params.toString();
  const query = queryString ? `?${queryString}` : '';
  return request<OperationsDashboardSummary>(`/reports/operations-dashboard${query}`);
}

export function createDashboardSnapshot(metric: ReportMetric, report: OperationsDashboardSummary) {
  return request<ReportDetailPage>(
    '/reports/operations-dashboard/snapshots',
    jsonBody({
      metric,
      start_date: report.period_start,
      end_date: report.period_end,
      as_of: report.as_of,
    }),
  );
}

export function getDashboardSnapshot(snapshotId: string, page: number) {
  return request<ReportDetailPage>(
    `/reports/operations-dashboard/snapshots/${encodeURIComponent(snapshotId)}?page=${page}`,
  );
}

export function createExportReport(filters: ExportReportFilters) {
  return request<ExportReportPage>('/reports/snapshots', jsonBody(filters));
}

export function getExportReport(snapshotId: string, page: number) {
  return request<ExportReportPage>(`/reports/snapshots/${encodeURIComponent(snapshotId)}?page=${page}`);
}

export async function downloadExportReport(snapshotId: string, format: 'xlsx' | 'pdf') {
  const response = await requestResponse(
    `/reports/snapshots/${encodeURIComponent(snapshotId)}/export?format=${format}`,
  );
  return response.blob();
}

export function getUsers(roleCode?: RoleCode, query = '', status = '') {
  const params = new URLSearchParams();
  if (roleCode) params.set('role_code', roleCode);
  if (query) params.set('query', query);
  if (status) params.set('status', status);
  const queryString = params.toString();
  return request<UserSummary[]>(`/users${queryString ? `?${queryString}` : ''}`);
}

export function getPlatformSummary() {
  return request<PlatformSummary>('/platform/summary');
}

export function getPlatformOrganizations(page: number, query = '', status = '') {
  const params = new URLSearchParams({ page: String(page) });
  if (query) params.set('query', query);
  if (status) params.set('status', status);
  return request<Page<PlatformOrganization>>(`/platform/organizations?${params}`);
}

export function getPlatformAudit(page: number) {
  return request<Page<PlatformAuditEntry>>(`/platform/audit?page=${page}`);
}

export function createOrganization(payload: OrganizationRegistration) {
  return request<{
    lender: Pick<PlatformOrganization, 'id' | 'name' | 'slug' | 'status' | 'created_at'>;
    owner: Pick<UserSummary, 'id' | 'email' | 'full_name'>;
  }>('/lenders', jsonBody(payload));
}

export function setOrganizationStatus(id: string, status: 'ACTIVE' | 'SUSPENDED') {
  return request<Pick<PlatformOrganization, 'id' | 'name' | 'slug' | 'status' | 'created_at'>>(`/lenders/${id}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });
}

export function getLenderProfile() {
  return request<LenderProfile>('/lenders/me');
}

export function updateLenderName(name: string) {
  return request<LenderProfile>('/lenders/me', {
    method: 'PATCH',
    body: JSON.stringify({ name }),
  });
}

export function createCollector(payload: { full_name: string; email: string; password: string }) {
  return request<UserSummary>('/users', jsonBody({ ...payload, role_code: 'COLLECTOR' }));
}

export function setUserStatus(userId: string, status: 'ACTIVE' | 'INACTIVE' | 'SUSPENDED') {
  return request<UserSummary>(`/users/${userId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status }),
  });
}

export function getCollectors(params: URLSearchParams) {
  return request<Page<CollectorSummary>>(`/collectors?${params}`);
}

export function getCollectorLoans(collectorId: string, params: URLSearchParams) {
  return request<Page<CollectorLoan>>(`/collectors/${collectorId}/loans?${params}`);
}

export function getCollectorDashboard(params: URLSearchParams) {
  return request<CollectorDashboardSummary>(`/collectors/me/dashboard?${params}`);
}

export function getCollectorPayments(params: URLSearchParams, collectorId?: string) {
  return request<Page<CollectorPayment>>(`/collectors/${collectorId || 'me'}/payments?${params}`);
}

export function getCollectorAttendedBorrowers(params: URLSearchParams) {
  return request<Page<CollectorAttendedBorrower>>(`/collectors/me/borrowers-attended?${params}`);
}

export function getCashPreview(collectorId?: string, page = 1) {
  const path = collectorId ? `/collectors/${collectorId}/preview` : '/preview';
  return request<CashPreview>(`/cash-settlements${path}?page=${page}`);
}

export function getCashSettlements(page: number, collectorId?: string, startDate?: string, endDate?: string) {
  const params = new URLSearchParams({ page: String(page) });
  if (collectorId) params.set('collector_id', collectorId);
  if (startDate) params.set('start_date', startDate);
  if (endDate) params.set('end_date', endDate);
  return request<Page<CashSettlement>>(`/cash-settlements?${params}`);
}

export function getCashSettlement(id: string, page = 1) {
  return request<CashSettlementDetail>(`/cash-settlements/${id}?page=${page}`);
}

export function createCashSettlement(payload: {
  request_id: string;
  delivered_amount: string;
  observation?: string;
  shortfall_justification?: string;
}) {
  return request<CashSettlementDetail>('/cash-settlements', jsonBody(payload));
}

export function addCashDelivery(id: string, requestId: string, amount: string) {
  return request<CashSettlementDetail>(
    `/cash-settlements/${id}/deliveries`,
    jsonBody({ request_id: requestId, amount }),
  );
}

export function observeCashSettlement(id: string, observation: string) {
  return request<CashSettlementDetail>(
    `/cash-settlements/${id}/observe`,
    jsonBody({ observation }),
  );
}

export function resubmitCashSettlement(id: string, shortfallJustification?: string) {
  return request<CashSettlementDetail>(`/cash-settlements/${id}/resubmit`, jsonBody({
    shortfall_justification: shortfallJustification || null,
  }));
}

export function confirmCashSettlement(id: string) {
  return request<CashSettlementDetail>(`/cash-settlements/${id}/confirm`, jsonBody({}));
}

export function reviewCashPayment(
  paymentId: string,
  payload: { medium: 'CASH' | 'ELECTRONIC'; verified_cash_received: string | null; reason: string },
) {
  return request<void>(`/cash-settlements/payments/${paymentId}/review`, jsonBody(payload));
}

export function getAssignments(loanId: string) {
  return request<AssignmentSummary[]>(`/loans/${loanId}/assignments`);
}

export function assignCollector(loanId: string, collectorUserId: string) {
  return request<AssignmentSummary>(
    `/loans/${loanId}/assignments`,
    jsonBody({ collector_user_id: collectorUserId }),
  );
}

export function unassignCollector(loanId: string, assignmentId: string) {
  return request<AssignmentSummary>(`/loans/${loanId}/assignments/${assignmentId}`, {
    method: 'DELETE',
  });
}

export function reassignCollector(loanId: string, assignmentId: string, collectorUserId: string) {
  return request<AssignmentSummary>(
    `/loans/${loanId}/assignments/${assignmentId}/reassign`,
    jsonBody({ collector_user_id: collectorUserId }),
  );
}

export function getLoanPayments(loanId: string) {
  return request<PaymentSummary[]>(`/loans/${loanId}/payments`);
}

export function createPayment(
  loanId: string,
  payload: {
    installment_id: string;
    amount_received: string;
    payment_method: string;
    notes?: string;
    idempotency_key: string;
  },
) {
  return request<PaymentSummary>(`/loans/${loanId}/payments`, jsonBody(payload));
}

export function getLoanCondonations(loanId: string) {
  return request<CondonationSummary[]>(`/loans/${loanId}/condonations`);
}

export function createCondonation(
  loanId: string,
  payload: {
    installment_id: string;
    principal_amount: string;
    interest_amount: string;
    reason: string;
  },
) {
  return request<CondonationSummary>(`/loans/${loanId}/condonations`, jsonBody(payload));
}

export function decideCondonation(condonationId: string, approved: boolean, reason?: string) {
  return request<CondonationSummary>(
    `/condonations/${condonationId}/decision`,
    jsonBody({ approved, reason }),
  );
}

export function createReversal(
  paymentId: string,
  payload: {
    amount_reversed: string;
    reason: string;
    reviewed_dependents: boolean;
  },
) {
  return request<ReversalSummary>(`/payments/${paymentId}/reversals`, jsonBody(payload));
}

export function decideReversal(
  reversalId: string,
  approved: boolean,
  reviewedDependents: boolean,
  reason?: string,
) {
  return request<ReversalSummary>(
    `/payment-reversals/${reversalId}/decision`,
    jsonBody({
      approved,
      reviewed_dependents: reviewedDependents,
      reason,
    }),
  );
}

export function getCreditBalance(borrowerId: string) {
  return request<CreditBalanceSummary>(`/borrowers/${borrowerId}/credit-balance`);
}

export function applyCredit(
  borrowerId: string,
  payload: {
    loan_id: string;
    installment_id: string;
    amount: string;
    confirmation_source: 'BORROWER_INSTRUCTION' | 'LENDER_DECISION';
  },
) {
  return request<{
    applied_amount: string;
    available_balance: string;
    installment_status: string;
    loan_status: string;
  }>(`/borrowers/${borrowerId}/credit-applications`, jsonBody(payload));
}
