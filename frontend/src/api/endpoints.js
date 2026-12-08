/** Thin, typed-ish wrappers around every backend route the UI uses. */
import api from './client'

export const authApi = {
  login: (email, password) => api.post('/auth/login', { email, password }),
  register: (payload) => api.post('/auth/register', payload),
  me: () => api.get('/auth/me'),
  refresh: () => api.post('/auth/refresh'),
  logout: () => api.post('/auth/logout'),
  /** Always answered identically, whether or not the address is registered. */
  forgotPassword: (email) => api.post('/auth/forgot-password', { email }),
  resetPassword: (token, new_password) =>
    api.post('/auth/reset-password', { token, new_password }),
  /** Invalidates every token for this account, including the caller's own. */
  logoutEverywhere: () => api.post('/auth/logout-everywhere'),
  changePassword: (current_password, new_password) =>
    api.put('/auth/password', { current_password, new_password }),
}

export const userApi = {
  list: (params) => api.get('/users', { params }),
  roleCounts: (params) => api.get('/users/role-counts', { params }),
  create: (payload) => api.post('/users', payload),
  update: (id, payload) => api.put(`/users/${id}`, payload),
  remove: (id) => api.delete(`/users/${id}`),
  teachers: () => api.get('/users/teachers'),
  students: (params) => api.get('/users/students', { params }),
  myProfile: () => api.get('/users/me/profile'),
  updateMyProfile: (payload) => api.put('/users/me/profile', payload),
}

/* ── Academic Module — all routes under /api/academics ──────────────────── */
export const subjectApi = {
  list: (params) => api.get('/academics/subjects', { params }),
  get: (id) => api.get(`/academics/subjects/${id}`),
  create: (payload) => api.post('/academics/subjects', payload),
  update: (id, payload) => api.put(`/academics/subjects/${id}`, payload),
  remove: (id) => api.delete(`/academics/subjects/${id}`),
}

export const scheduleApi = {
  list: (params) => api.get('/academics/schedule', { params }),
  create: (payload) => api.post('/academics/schedule', payload),
  checkClash: (payload) => api.post('/academics/schedule/check-clash', payload),
  update: (id, payload) => api.put(`/academics/schedule/${id}`, payload),
  remove: (id) => api.delete(`/academics/schedule/${id}`),
}

export const attendanceApi = {
  list: (params) => api.get('/academics/attendance', { params }),
  summary: (params) => api.get('/academics/attendance/summary', { params }),
  /** Bulk insert/update for one subject + date. */
  mark: (payload) => api.post('/academics/attendance', payload),
  /** Timeseries payload shaped for Chart.js. */
  timeseries: (studentId, params) =>
    api.get(`/academics/attendance/student/${studentId}`, { params }),
  update: (id, payload) => api.put(`/academics/attendance/${id}`, payload),
}

export const resultApi = {
  list: (params) => api.get('/academics/results', { params }),
  create: (payload) => api.post('/academics/results', payload),
  update: (id, payload) => api.put(`/academics/results/${id}`, payload),
  remove: (id) => api.delete(`/academics/results/${id}`),
  /** Faculty-only: release or retract a single result. */
  publish: (id, isPublished) =>
    api.put(`/academics/results/${id}/publish`, { is_published: isPublished }),
  /** Faculty-only: release or retract a whole subject/exam at once. */
  publishBatch: ({ subjectId, examType, isPublished = true }) =>
    api.put('/academics/results/publish-batch', {
      subject_id: subjectId, exam_type: examType, is_published: isPublished,
    }),
  /** Aggregated semester report. */
  performance: (studentId) => api.get(`/academics/results/student/${studentId}`),
}

export const assignmentApi = {
  list: (params) => api.get('/academics/assignments', { params }),
  get: (id) => api.get(`/academics/assignments/${id}`),
  create: (payload) => api.post('/academics/assignments', payload),
  update: (id, payload) => api.put(`/academics/assignments/${id}`, payload),
  remove: (id) => api.delete(`/academics/assignments/${id}`),
}

export const complaintApi = {
  list: (params) => api.get('/complaints', { params }),
  file: (payload) => api.post('/complaints', payload),
  get: (id) => api.get(`/complaints/${id}`),
  receipt: (id) => api.get(`/complaints/${id}/receipt`),
  /** Dated audit trail for one ticket. */
  history: (id) => api.get(`/complaints/${id}/history`),
  /** Workflow transition — the only way to change status. */
  setStatus: (id, { status, resolution_note, assigned_to }) =>
    api.put(`/complaints/${id}/status`, { status, resolution_note, assigned_to }),
  /** Non-workflow fields only; rejects a status change by design. */
  update: (id, payload) => api.put(`/complaints/${id}`, payload),
  remove: (id) => api.delete(`/complaints/${id}`),
  verify: (qr_token) => api.post('/complaints/verify', { qr_token }),
}

/* ── Event Management & QR check-in ─────────────────────────────────────── */
export const eventApi = {
  list: (params) => api.get('/events', { params }),
  get: (id) => api.get(`/events/${id}`),
  create: (payload) => api.post('/events', payload),
  update: (id, payload) => api.put(`/events/${id}`, payload),
  /** Open or close registration without deleting the event. */
  setRegistration: (id, isOpen) =>
    api.put(`/events/${id}/registration`, null, { params: { is_open: isOpen } }),
  remove: (id) => api.delete(`/events/${id}`),

  // ── Student ──
  register: (id) => api.post(`/events/${id}/register`),
  cancel: (id) => api.delete(`/events/${id}/register`),
  myRegistrations: () => api.get('/events/me/registrations'),
  ticket: (regId) => api.get(`/events/registrations/${regId}/ticket`),

  // ── Door / organizer ──
  /** Scan-and-admit. Rejections come back 200 with reason !== 'approved'. */
  verifyCheckIn: (qr_token) => api.post('/events/verify-checkin', { qr_token }),
  /** Read-only lookup that does NOT spend the ticket. */
  previewTicket: (qr_token) => api.post('/events/verify-checkin/preview', { qr_token }),
  undoCheckIn: (regId) => api.delete(`/events/registrations/${regId}/checkin`),
  attendees: (id, params) => api.get(`/events/${id}/registrations`, { params }),
  stats: (id) => api.get(`/events/${id}/stats`),
  checkInLog: (id) => api.get(`/events/${id}/checkin-log`),
}

/* ── Lost & Found ───────────────────────────────────────────────────────── */
export const lostFoundApi = {
  list: (params) => api.get('/lost-found', { params }),
  get: (id) => api.get(`/lost-found/${id}`),
  categories: () => api.get('/lost-found/categories'),
  /**
   * Create a listing as multipart/form-data so the row and its photo arrive in
   * one request. Content-Type is deleted rather than set: the browser must
   * generate it, because only it knows the multipart boundary string.
   */
  create: ({ type, title, description, category, location, reportedDate, image }) => {
    const form = new FormData()
    form.append('type', type)
    form.append('title', title)
    form.append('description', description)
    if (category) form.append('category', category)
    if (location) form.append('location', location)
    if (reportedDate) form.append('reported_date', reportedDate)
    if (image) form.append('image', image)
    return api.post('/lost-found', form)
  },
  replaceImage: (id, image) => {
    const form = new FormData()
    form.append('image', image)
    return api.put(`/lost-found/${id}/image`, form)
  },
  update: (id, payload) => api.put(`/lost-found/${id}`, payload),
  setStatus: (id, status) =>
    api.put(`/lost-found/${id}/status`, null, { params: { status } }),
  remove: (id) => api.delete(`/lost-found/${id}`),
  matches: (id, windowDays) =>
    api.get(`/lost-found/${id}/matches`, {
      params: windowDays ? { window_days: windowDays } : {},
    }),
}

export const noticeApi = {
  list: (params) => api.get('/notices', { params }),
  create: (payload) => api.post('/notices', payload),
  update: (id, payload) => api.put(`/notices/${id}`, payload),
  remove: (id) => api.delete(`/notices/${id}`),
}

/* ── Analytics (chart-ready aggregations) ───────────────────────────────── */
export const analyticsApi = {
  admin: () => api.get('/analytics/admin'),
  faculty: () => api.get('/analytics/faculty'),
  student: () => api.get('/analytics/student'),
  teacher: () => api.get('/analytics/teacher'),

  /** 1. Attendance timeseries, grouped by date and subject. */
  attendanceTrends: (params, config) => api.get('/analytics/attendance-trends', { ...config, params }),
  /** 2. Complaint counts grouped by status. */
  complaintResolution: (params, config) => api.get('/analytics/complaint-resolution', { ...config, params }),
  /** 3. Event registrations versus actual check-ins. */
  eventParticipation: (params, config) => api.get('/analytics/event-participation', { ...config, params }),
  /** Headline totals — same source as the PDF report. */
  systemSummary: (config) => api.get('/analytics/system-summary', config),
}

/* ── Audit trail (Admin only) ───────────────────────────────────────────── */
export const auditApi = {
  /** Paginated; the response carries `total` so the UI can size its controls. */
  list: (params) => api.get('/admin/audit-logs', { params }),
  get: (id) => api.get(`/admin/audit-logs/${id}`),
  stats: (params) => api.get('/admin/audit-logs/stats', { params }),
  actions: () => api.get('/admin/audit-logs/actions'),
  entities: () => api.get('/admin/audit-logs/entities'),
}

/* ── PDF reports (binary downloads) ─────────────────────────────────────── */
export const reportApi = {
  systemSummary: () => api.get('/reports/system-summary', { responseType: 'blob' }),
  attendance: (params) => api.get('/reports/attendance', { responseType: 'blob', params }),
  complaints: () => api.get('/reports/complaints', { responseType: 'blob' }),
  events: () => api.get('/reports/events', { responseType: 'blob' }),
  myResult: () => api.get('/reports/my-result', { responseType: 'blob' }),
}

export const uploadApi = {
  image: (file) => {
    const data = new FormData()
    data.append('file', file)
    return api.post('/uploads/image', data, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  document: (file) => {
    const data = new FormData()
    data.append('file', file)
    return api.post('/uploads/document', data, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },
  downloadDocument: (url) => api.get(url.replace(/^\/api/, ''), { responseType: 'blob' }),
}
