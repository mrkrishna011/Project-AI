import axios from "axios";

const baseURL = `${process.env.REACT_APP_BACKEND_URL}/api`;

const TOKEN_KEY = "unimind.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export const api = axios.create({ baseURL, timeout: 60000 });

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

export function apiErrorMessage(err) {
  const detail = err?.response?.data?.detail;
  if (!detail) return err?.message || "Something went wrong. Please try again.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((e) => (e && typeof e.msg === "string" ? e.msg : JSON.stringify(e)))
      .filter(Boolean)
      .join(" ");
  }
  if (detail && typeof detail.msg === "string") return detail.msg;
  return String(detail);
}

// --- Auth ---
export const authApi = {
  register: (payload) => api.post("/auth/register", payload).then((r) => r.data),
  login: (payload) => api.post("/auth/login", payload).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data),
  logout: () => api.post("/auth/logout").then((r) => r.data).catch(() => ({ ok: true })),
};

// --- Academic ---
export const academicApi = {
  tree: () => api.get("/academic/tree").then((r) => r.data),
  subject: (id) => api.get(`/academic/subjects/${id}`).then((r) => r.data),
  topic: (id) => api.get(`/academic/topics/${id}`).then((r) => r.data),
  context: () => api.get("/academic/context").then((r) => r.data),
  subjectSources: (id) => api.get(`/academic/subjects/${id}/sources`).then((r) => r.data),
};

// --- Onboarding ---
export const onboardingApi = {
  universities: () => api.get("/onboarding/universities").then((r) => r.data),
  colleges: (uniId) => api.get(`/onboarding/universities/${uniId}/colleges`).then((r) => r.data),
  departments: (colId) => api.get(`/onboarding/colleges/${colId}/departments`).then((r) => r.data),
  semesters: (deptId) => api.get(`/onboarding/departments/${deptId}/semesters`).then((r) => r.data),
};

// --- Tutor ---
export const tutorApi = {
  start: (topic_id) => api.post("/tutor/sessions", { topic_id }).then((r) => r.data),
  send: (sessionId, content) => api.post(`/tutor/sessions/${sessionId}/messages`, { content }).then((r) => r.data),
  get: (sessionId) => api.get(`/tutor/sessions/${sessionId}`).then((r) => r.data),
};

// --- Continue Learning ---
export const meApi = {
  continueLearning: () => api.get("/me/continue-learning").then((r) => r.data),
  updateContext: (payload) => api.put("/me/context", payload).then((r) => r.data),
};

// --- Prediction ---
export const predictionApi = {
  subjects: () => api.get("/prediction/subjects").then((r) => r.data),
  generate: (payload) => api.post("/prediction/generate", payload).then((r) => r.data),
  runs: (subject_id) => api.get("/prediction/runs", { params: { subject_id } }).then((r) => r.data),
};

// --- Papers (for Previous Papers browser) ---
export const papersApi = {
  bySubject: (subjectId) => api.get(`/academic/subjects/${subjectId}/papers`).then((r) => r.data),
  summary: (subjectId) => api.get(`/academic/subjects/${subjectId}/papers/summary`).then((r) => r.data),
};

// --- Admin ---
export const adminApi = {
  subjects: () => api.get("/admin/subjects").then((r) => r.data),
  papersSummary: () => api.get("/admin/question-papers/summary").then((r) => r.data),
  papers: (params) => api.get("/admin/question-papers", { params }).then((r) => r.data),
  ingest: () => api.post("/admin/ingest/pyqs").then((r) => r.data),
  subjectSources: (id) => api.get(`/admin/subjects/${id}/sources`).then((r) => r.data),
};
