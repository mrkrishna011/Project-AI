import React, { useEffect, useMemo, useState, useCallback, useRef } from "react";
import { BrowserRouter, Routes, Route, Link, Navigate, useNavigate, useLocation, useParams } from "react-router-dom";
import {
  ArrowRight, ArrowLeft, BookOpen, Brain, Check, ChevronRight, CircleHelp, Clock3, Home,
  Menu, UserRound, Sparkles, Target, BarChart3, Send, LogOut, Loader2, AlertCircle, X, MessageCircle,
  GraduationCap, Building2, School, FileText, BarChartBig, Search,
  ChevronDown, Filter, TrendingUp, ShieldCheck, RefreshCcw, Layers,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Switch } from "@/components/ui/switch";
import { toast, Toaster } from "sonner";
import BRAND from "@/brand";
import { AuthProvider, useAuth } from "@/auth-context";
import { academicApi, tutorApi, meApi, onboardingApi, predictionApi, papersApi, adminApi, apiErrorMessage } from "@/api";
import { Analytics } from "@vercel/analytics/react";
import "@/App.css";

// ============================================================================
// Brand
// ============================================================================
function Logo({ compact = false }) {
  return (
    <div className={`brand-lockup ${compact ? "brand-lockup--compact" : ""}`} data-testid="brand-lockup">
      <img src={BRAND.logo} alt={BRAND.logoAlt} className="brand-mark" data-testid="brand-logo" loading="eager" decoding="async" />
      <div className="brand-text">
        <strong data-testid="brand-name">{BRAND.name}</strong>
        {!compact && <small>{BRAND.tagline}</small>}
      </div>
    </div>
  );
}

// ============================================================================
// Shared UI primitives
// ============================================================================
function PageHeading({ eyebrow, title, body }) {
  return (
    <div className="page-heading">
      {eyebrow && <span className="section-kicker">{eyebrow}</span>}
      <h1 data-testid="page-title">{title}</h1>
      {body && <p>{body}</p>}
    </div>
  );
}

function LoadingState({ label = "Loading…", testId = "loading-state" }) {
  return (
    <div className="loading-panel" data-testid={testId}>
      <Loader2 size={22} className="spin" />
      <span>{label}</span>
    </div>
  );
}

function ErrorState({ title = "Something went wrong", message, onRetry, testId = "error-state" }) {
  return (
    <div className="empty-panel" data-testid={testId}>
      <AlertCircle size={24} />
      <h2>{title}</h2>
      <p>{message}</p>
      {onRetry && <Button onClick={onRetry} data-testid="error-retry-button">Try again</Button>}
    </div>
  );
}

function EmptyState({ title, body, testId, action }) {
  return (
    <div className="empty-panel" data-testid={testId}>
      <CircleHelp size={22} />
      <h2>{title}</h2>
      <p>{body}</p>
      {action}
    </div>
  );
}

// ============================================================================
// Welcome
// ============================================================================
function Welcome() {
  const navigate = useNavigate();
  return (
    <main className="welcome-page" data-testid="welcome-screen">
      <header className="welcome-header">
        <Logo />
        <Button variant="ghost" onClick={() => navigate("/auth?mode=signin")} data-testid="welcome-signin-button">Sign in</Button>
      </header>
      <section className="welcome-hero">
        <div className="eyebrow" data-testid="welcome-eyebrow"><Sparkles size={14} /> Built for your learning journey</div>
        <h1>Make every study session <em>count.</em></h1>
        <p>Understand difficult ideas, stay on track, and build confidence with an academic companion grounded in your university context.</p>
        <div className="welcome-actions">
          <Button onClick={() => navigate("/auth?mode=signup")} data-testid="welcome-continue-button">
            Get started <ArrowRight size={17} />
          </Button>
          <button className="text-button" onClick={() => navigate("/auth?mode=signin")} data-testid="welcome-signin-link">
            I already have an account <ChevronRight size={15} />
          </button>
        </div>
      </section>
      <section className="welcome-proof" data-testid="welcome-value-grid">
        <div><BookOpen size={20} /><strong>Learn with context</strong><span>Stay close to your course and your goals.</span></div>
        <div><Brain size={20} /><strong>Think more clearly</strong><span>Break complex ideas into useful next steps.</span></div>
        <div><Target size={20} /><strong>Progress with purpose</strong><span>See what to focus on next, without the noise.</span></div>
      </section>
      <footer className="welcome-footer">A calm, credible place to learn <span>•</span> Foundation preview</footer>
    </main>
  );
}

// ============================================================================
// Auth
// ============================================================================
function AuthScreen() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, register } = useAuth();
  const [mode, setMode] = useState(
    new URLSearchParams(location.search).get("mode") === "signin" ? "signin" : "signup"
  );
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const update = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    const fn = mode === "signin" ? login : register;
    const payload = mode === "signin"
      ? { email: form.email.trim(), password: form.password }
      : { email: form.email.trim(), password: form.password, name: form.name.trim() };
    const res = await fn(payload);
    setBusy(false);
    if (!res.ok) {
      setError(res.error || "Please check your details and try again.");
      return;
    }
    toast.success(mode === "signin" ? "Welcome back to UniMind AI" : "Your account is ready — welcome to UniMind AI");
    // RequireAuth will redirect to /onboarding if context is incomplete.
    navigate("/app", { replace: true });
  };

  return (
    <main className="auth-page" data-testid="auth-screen">
      <div className="auth-panel">
        <button className="back-link" onClick={() => navigate("/")} data-testid="auth-back-button">
          <ArrowLeft size={16} /> Back to welcome
        </button>
        <Logo compact />
        <div className="auth-heading">
          <span className="section-kicker">{mode === "signin" ? "Welcome back" : "Start your journey"}</span>
          <h1>{mode === "signin" ? "Return to your learning space." : "Your academic space starts here."}</h1>
          <p>{mode === "signin" ? "Sign in with your UniMind AI account." : "Create a free student account to save your progress."}</p>
        </div>
        <form onSubmit={submit} className="auth-form" data-testid="auth-form">
          {mode === "signup" && (
            <label>
              Full name
              <Input required value={form.name} onChange={update("name")} placeholder="Alex Morgan" data-testid="auth-name-input" />
            </label>
          )}
          <label>
            Email
            <Input required type="email" value={form.email} onChange={update("email")} placeholder="you@example.com" data-testid="auth-email-input" />
          </label>
          <label>
            Password
            <Input required type="password" minLength={8} value={form.password} onChange={update("password")} placeholder="At least 8 characters" data-testid="auth-password-input" />
          </label>
          {mode === "signin" && (
            <button type="button" className="text-button text-button--small" onClick={() => toast.info("Password reset is coming in a future phase")} data-testid="forgot-password-button">
              Forgot password?
            </button>
          )}
          {error && <div className="auth-error" data-testid="auth-error">{error}</div>}
          <Button type="submit" disabled={busy} data-testid="auth-submit-button">
            {busy ? <Loader2 size={16} className="spin" /> : mode === "signin" ? "Sign in to UniMind" : "Create student account"}
            {!busy && <ArrowRight size={16} />}
          </Button>
        </form>
        <button className="auth-switch" onClick={() => { setMode(mode === "signin" ? "signup" : "signin"); setError(""); }} data-testid="auth-mode-toggle">
          {mode === "signin" ? "New to UniMind? Create an account" : "Already have an account? Sign in"}
        </button>
      </div>
    </main>
  );
}

// ============================================================================
// App shell (protected)
// ============================================================================
function RequireAuth({ children, requireContext = true }) {
  const { user, initializing } = useAuth();
  const location = useLocation();
  if (initializing || user === null) return <LoadingState label="Preparing your learning space…" testId="app-loading" />;
  if (!user) return <Navigate to="/auth?mode=signin" replace />;
  // Admins bypass onboarding (they administrate; they don't consume student context).
  if (user.role === "admin") return children;
  // Force onboarding when context is incomplete — except while already on the onboarding screen.
  if (requireContext && !user.context_complete && !location.pathname.startsWith("/onboarding")) {
    return <Navigate to="/onboarding" replace />;
  }
  return children;
}

function Shell() {
  const location = useLocation();
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [ctxNames, setCtxNames] = useState(null);

  useEffect(() => {
    if (user?.context_complete) {
      academicApi.context().then(setCtxNames).catch(() => setCtxNames(null));
    } else {
      setCtxNames(null);
    }
  }, [user?.context_complete, user?.context?.department_id, user?.context?.semester_id]);

  const links = useMemo(() => ([
    { to: "/app", label: "Home", icon: Home },
    { to: "/app/subjects", label: "Learn", icon: BookOpen },
    { to: "/app/tutor", label: "Tutor", icon: Brain },
    { to: "/app/prediction", label: "Predict", icon: BarChartBig },
    { to: "/app/profile", label: "Profile", icon: UserRound },
  ]), []);
  const isActive = (to) => (to === "/app" ? location.pathname === "/app" : location.pathname.startsWith(to));

  const onSignOut = async () => {
    await logout();
    // Full navigation avoids a one-frame race where RequireAuth redirects to /auth
    // before the router reaches '/'.
    window.location.assign("/");
  };

  const contextLine1 = ctxNames?.university?.name || "Set your academic context";
  const contextLine2 = ctxNames
    ? [ctxNames?.college?.name, ctxNames?.department?.code, ctxNames?.semester?.name].filter(Boolean).join(" · ")
    : "";

  return (
    <div className="app-shell">
      <aside className="desktop-nav" data-testid="desktop-sidebar">
        <Logo />
        <div className="context-chip" data-testid="academic-context">
          <span>Current context</span>
          <strong data-testid="context-university-name">{contextLine1}</strong>
          <small data-testid="context-line">{contextLine2 || (ctxNames ? "Context ready" : "")}</small>
        </div>
        <nav>
          {links.map(({ to, label, icon: Icon }) => (
            <Link className={isActive(to) ? "active" : ""} to={to} key={to} data-testid={`desktop-nav-${label.toLowerCase()}`}>
              <Icon size={18} /> {label}
            </Link>
          ))}
        </nav>
        <button className="signout-link" onClick={onSignOut} data-testid="sign-out-button"><LogOut size={14} /> Sign out</button>
      </aside>
      <div className="app-content">
        <header className="mobile-topbar">
          <Logo compact />
          <button className="icon-button" aria-label="Open menu" data-testid="mobile-menu-button" onClick={() => navigate("/app/profile")}><Menu size={21} /></button>
        </header>
        <main className="screen-content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/subjects" element={<Subjects />} />
            <Route path="/subject/:subjectId" element={<SubjectDetail />} />
            <Route path="/topic/:topicId" element={<TopicDetail />} />
            <Route path="/tutor" element={<TutorHome />} />
            <Route path="/tutor/session/:sessionId" element={<TutorSession />} />
            <Route path="/prediction" element={<AiPaperPrediction />} />
            <Route path="/previous-papers" element={<PreviousPapers />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Routes>
        </main>
        <nav className="bottom-nav" data-testid="mobile-bottom-navigation">
          {links.map(({ to, label, icon: Icon }) => (
            <Link className={isActive(to) ? "active" : ""} to={to} key={to} data-testid={`mobile-nav-${label.toLowerCase()}`}>
              <Icon size={20} /><span>{label}</span>
            </Link>
          ))}
        </nav>
      </div>
    </div>
  );
}

// ============================================================================
// Dashboard
// ============================================================================
function Dashboard() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [tree, setTree] = useState(null);
  const [continueItem, setContinueItem] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [t, c] = await Promise.all([
        academicApi.tree(),
        meApi.continueLearning(),
      ]);
      setTree(t);
      setContinueItem(c);
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!tree) return <LoadingState label="Loading your dashboard…" testId="dashboard-loading" />;

  const firstName = user?.name?.split(" ")[0] || "there";
  const subjects = tree.subjects || [];

  return (
    <div data-testid="dashboard-screen">
      <PageHeading eyebrow={`Hello, ${firstName}`} title="A little progress goes a long way." body="Here’s your learning snapshot for today." />

      {continueItem ? (
        <section className="focus-banner" data-testid="continue-learning-card">
          <div>
            <span className="status-label">CONTINUE LEARNING</span>
            <h2 data-testid="continue-topic-name">{continueItem.topic_name}</h2>
            <p>
              {continueItem.subject_name}
              {continueItem.last_position && <> <span>•</span> {continueItem.last_position}</>}
            </p>
          </div>
          <Button onClick={() => navigate(`/app/tutor/session/${continueItem.session_id}`)} data-testid="resume-learning-button">
            Resume <ArrowRight size={16} />
          </Button>
        </section>
      ) : (
        <section className="focus-banner focus-banner--empty" data-testid="continue-learning-empty">
          <div>
            <span className="status-label">GET STARTED</span>
            <h2>Pick a topic to learn today</h2>
            <p>Your Continue Learning card will appear here after your first tutor session.</p>
          </div>
          <Button onClick={() => navigate("/app/subjects")} data-testid="start-learning-button">
            Browse subjects <ArrowRight size={16} />
          </Button>
        </section>
      )}

      <div className="context-row" data-testid="dashboard-context">
        <div>
          <span>Academic context</span>
          <strong>{tree.context?.university?.name || "Set your academic context"}</strong>
          <small>
            {[tree.context?.college?.name, tree.context?.department?.name, tree.context?.semester?.name].filter(Boolean).join(" · ")}
          </small>
        </div>
        <button onClick={() => navigate("/onboarding")} data-testid="change-context-button">
          Change
        </button>
      </div>

      <section className="section-block">
        <div className="section-title">
          <h2>Your subjects</h2>
          <Link to="/app/subjects" data-testid="dashboard-view-subjects-link">View all <ChevronRight size={15} /></Link>
        </div>
        {subjects.length === 0 ? (
          <EmptyState title="No subjects yet" body="Your academic subjects will appear here once your context is set." testId="dashboard-subjects-empty" />
        ) : (
          <div className="subject-grid">
            {subjects.slice(0, 2).map((s) => <SubjectCard subject={s} key={s.id} />)}
          </div>
        )}
      </section>

      <section className="section-block">
        <div className="section-title"><h2>Learning modules</h2></div>
        <div className="module-grid" data-testid="dashboard-modules">
          <button className="module-card module-card--primary" onClick={() => navigate("/app/tutor")} data-testid="module-tutor">
            <span className="module-icon module-icon--sky"><Brain size={20} /></span>
            <strong>AI Tutor</strong>
            <p>Learn any topic through a friendly, step-by-step conversation. Ask doubts, pause, resume.</p>
            <span className="module-cta">Open Tutor <ArrowRight size={14} /></span>
          </button>
          <button className="module-card module-card--primary" onClick={() => navigate("/app/prediction")} data-testid="module-prediction">
            <span className="module-icon module-icon--amber"><BarChartBig size={20} /></span>
            <strong>AI Paper Prediction</strong>
            <p>Evidence-based next-paper predictions from historical patterns. AI predictions — never a guarantee.</p>
            <span className="module-cta">Preview <ArrowRight size={14} /></span>
          </button>
          <button className="module-card" onClick={() => navigate("/app/previous-papers")} data-testid="module-previous-papers">
            <span className="module-icon module-icon--green"><FileText size={20} /></span>
            <strong>Previous Papers</strong>
            <p>Browse verified previous-year question papers powering the intelligence engine.</p>
            <span className="module-cta">Preview <ArrowRight size={14} /></span>
          </button>
        </div>
      </section>

      <section className="section-block">
        <div className="section-title"><h2>Today’s progress</h2><BarChart3 size={18} /></div>
        <div className="progress-strip" data-testid="progress-summary">
          <div><strong>{continueItem ? "1" : "0"}</strong><span>active session</span></div>
          <div><strong>{subjects.length}</strong><span>subjects</span></div>
          <div><strong>{subjects.reduce((n, s) => n + (s.units?.reduce((m, u) => m + (u.topics?.length || 0), 0) || 0), 0)}</strong><span>topics available</span></div>
        </div>
      </section>
    </div>
  );
}

function SubjectCard({ subject }) {
  const navigate = useNavigate();
  const totalTopics = (subject.units || []).reduce((n, u) => n + (u.topics?.length || 0), 0);
  return (
    <button
      className={`subject-card subject-card--${subject.color || "blue"}`}
      onClick={() => navigate(`/app/subject/${subject.id}`)}
      data-testid={`subject-card-${subject.id}`}
    >
      <div className="subject-card-top">
        <span className="subject-icon"><BookOpen size={18} /></span>
        <span>{subject.code}</span>
      </div>
      <strong>{subject.name}</strong>
      <p>{subject.description}</p>
      <div className="card-progress">
        <span>{totalTopics} topic{totalTopics === 1 ? "" : "s"} available</span>
      </div>
    </button>
  );
}

// ============================================================================
// Subjects
// ============================================================================
function Subjects() {
  const [tree, setTree] = useState(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try { setTree(await academicApi.tree()); }
    catch (e) { setError(apiErrorMessage(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!tree) return <LoadingState label="Loading subjects…" testId="subjects-loading" />;

  const filtered = (tree.subjects || []).filter((s) =>
    s.name.toLowerCase().includes(query.toLowerCase()) || (s.code || "").toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div data-testid="subjects-screen">
      <PageHeading eyebrow="Learn" title="Your subjects" body="Structured by university → program → semester. Real academic data ingestion happens in a later phase." />
      <label className="search-field">
        <span>Search subjects</span>
        <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search subjects" data-testid="subjects-search-input" />
      </label>
      <div className="catalog-list">
        {filtered.length ? (
          filtered.map((s) => <SubjectCard subject={s} key={s.id} />)
        ) : (
          <EmptyState title="No subjects found" body="Try a different search term." testId="subjects-empty-state" />
        )}
      </div>
    </div>
  );
}

// ============================================================================
// Subject detail
// ============================================================================
function SubjectDetail() {
  const { subjectId } = useParams();
  const navigate = useNavigate();
  const [subject, setSubject] = useState(null);
  const [sources, setSources] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const s = await academicApi.subject(subjectId);
      setSubject(s);
      try { setSources(await academicApi.subjectSources(subjectId)); }
      catch (_) { setSources([]); }
    }
    catch (e) { setError(apiErrorMessage(e)); }
  }, [subjectId]);
  useEffect(() => { load(); }, [load]);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!subject) return <LoadingState label="Loading subject…" testId="subject-loading" />;

  const totalTopics = subject.units.reduce((n, u) => n + u.topics.length, 0);

  return (
    <div data-testid="subject-screen">
      <button className="back-link" onClick={() => navigate("/app/subjects")} data-testid="subject-back-button">
        <ArrowLeft size={16} /> All subjects
      </button>
      <PageHeading eyebrow={subject.code} title={subject.name} body={subject.description} />
      <div className="subject-mastery" data-testid="subject-mastery">
        <span>{subject.units.length} units · {totalTopics} topics</span>
      </div>
      {totalTopics === 0 && (
        <div className="empty-panel" data-testid="subject-awaiting-syllabus">
          <CircleHelp size={22} />
          <h2>Syllabus arriving with ingestion</h2>
          <p>Official units, topics, and previous question papers for this subject will appear once ingested. In the meantime, use the trusted educational sources below for further study.</p>
        </div>
      )}
      <div className="units-list">
        {subject.units.map((unit, index) => (
          <section className="unit" key={unit.id} data-testid={`unit-${unit.id}`}>
            <div className="unit-title">
              <span>{String(index + 1).padStart(2, "0")}</span>
              <h2>{unit.name}</h2>
            </div>
            {unit.description && <p className="unit-description">{unit.description}</p>}
            {unit.topics.map((topic) => (
              <button className="topic-row" key={topic.id} onClick={() => navigate(`/app/topic/${topic.id}`)} data-testid={`topic-${topic.id}`}>
                <span className="topic-check"><Clock3 size={14} /></span>
                <span>
                  <strong>{topic.name}</strong>
                  <small>{topic.estimated_minutes || 20} min · {topic.importance || "supporting"}</small>
                </span>
                <ChevronRight size={17} />
              </button>
            ))}
          </section>
        ))}
      </div>

      {sources && sources.length > 0 && (
        <section className="sources-block" data-testid="subject-sources">
          <div className="section-title"><h2>Approved reference sources</h2></div>
          <p className="sources-lead">
            Trusted educational sources (NPTEL, IIT, SWAYAM, OpenStax, etc.). They support learning and the AI Tutor — they never override the official university syllabus or previous papers.
          </p>
          <ul className="sources-list">
            {sources.map((s) => (
              <li key={s.id} className={`source-item source-item--${s.priority}`} data-testid={`source-${s.id}`}>
                <div className="source-item-meta">
                  <span className="source-trust">L{s.trust_level}</span>
                  <span className={`source-priority source-priority--${s.priority}`}>{s.priority}</span>
                  {s.provider && <span className="source-provider">{s.provider}</span>}
                </div>
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noopener noreferrer" className="source-link" data-testid={`source-link-${s.id}`}>{s.name}</a>
                ) : (
                  <strong>{s.name}</strong>
                )}
                {s.use_for && s.use_for.length > 0 && (
                  <small className="source-use">{s.use_for.slice(0, 4).join(" · ")}</small>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

// ============================================================================
// Topic detail
// ============================================================================
function TopicDetail() {
  const { topicId } = useParams();
  const navigate = useNavigate();
  const [topic, setTopic] = useState(null);
  const [sources, setSources] = useState(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      const t = await academicApi.topic(topicId);
      setTopic(t);
      if (t?.subject?.id) {
        try { setSources(await academicApi.subjectSources(t.subject.id)); }
        catch (_) { setSources([]); }
      }
    }
    catch (e) { setError(apiErrorMessage(e)); }
  }, [topicId]);
  useEffect(() => { load(); }, [load]);

  const startTutor = async () => {
    setStarting(true);
    try {
      const s = await tutorApi.start(topicId);
      navigate(`/app/tutor/session/${s.session.id}`);
    } catch (e) {
      toast.error(apiErrorMessage(e));
    } finally {
      setStarting(false);
    }
  };

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!topic) return <LoadingState label="Loading topic…" testId="topic-loading" />;

  return (
    <div className="topic-screen" data-testid="topic-screen">
      <button className="back-link" onClick={() => navigate(-1)} data-testid="topic-back-button">
        <ArrowLeft size={16} /> Back
      </button>
      <span className="topic-status" data-testid="topic-status">{(topic.importance || "supporting").toUpperCase()}</span>
      <PageHeading eyebrow={`${topic.subject?.code || ""} · ${topic.unit?.name || ""}`} title={topic.name} body={topic.description} />
      <div className="lesson-note" data-testid="lesson-preview">
        <Sparkles size={20} />
        <div>
          <strong>Learn this with the AI Tutor</strong>
          <p>Get a clear, step-by-step explanation and ask any doubts along the way. General educational explanation — not sourced from official university material.</p>
        </div>
      </div>
      <div className="topic-actions">
        <Button onClick={startTutor} disabled={starting} data-testid="topic-start-tutor-button">
          {starting ? <><Loader2 size={16} className="spin" /> Preparing…</> : <>Start with the Tutor <Brain size={16} /></>}
        </Button>
        <Button variant="outline" onClick={() => toast.info("Practice generation follows AI Paper Prediction — arriving after ingestion")} data-testid="topic-practice-button">
          Practice <Target size={16} />
        </Button>
      </div>

      {sources && sources.length > 0 && (
        <section className="sources-block" data-testid="topic-sources">
          <div className="section-title"><h2>Approved reference sources</h2></div>
          <p className="sources-lead">
            Trusted educational sources for further study. UniMind AI may cite these when suggesting where to explore next.
            They support learning but never override the official university syllabus or previous papers.
          </p>
          <ul className="sources-list">
            {sources.map((s) => (
              <li key={s.id} className={`source-item source-item--${s.priority}`} data-testid={`source-${s.id}`}>
                <div className="source-item-meta">
                  <span className="source-trust">L{s.trust_level}</span>
                  <span className={`source-priority source-priority--${s.priority}`}>{s.priority}</span>
                  {s.provider && <span className="source-provider">{s.provider}</span>}
                </div>
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noopener noreferrer" className="source-link" data-testid={`source-link-${s.id}`}>
                    {s.name}
                  </a>
                ) : (
                  <strong>{s.name}</strong>
                )}
                {s.use_for && s.use_for.length > 0 && (
                  <small className="source-use">{s.use_for.slice(0, 4).join(" · ")}</small>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

// ============================================================================
// Tutor
// ============================================================================
function TutorHome() {
  const navigate = useNavigate();
  const [continueItem, setContinueItem] = useState(null);
  const [tree, setTree] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [c, t] = await Promise.all([meApi.continueLearning(), academicApi.tree()]);
      setContinueItem(c); setTree(t);
    } catch (e) { setError(apiErrorMessage(e)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!tree) return <LoadingState label="Preparing your tutor…" testId="tutor-loading" />;

  return (
    <div data-testid="tutor-screen">
      <PageHeading eyebrow="AI Tutor" title="Learn through a conversation." body="Pick a topic to get a friendly, step-by-step explanation you can ask doubts on." />
      {continueItem && (
        <section className="focus-banner focus-banner--slim" data-testid="tutor-continue-card">
          <div>
            <span className="status-label">RESUME SESSION</span>
            <h2>{continueItem.topic_name}</h2>
            <p>{continueItem.subject_name}</p>
          </div>
          <Button onClick={() => navigate(`/app/tutor/session/${continueItem.session_id}`)} data-testid="tutor-resume-button">
            Continue <ArrowRight size={16} />
          </Button>
        </section>
      )}
      <section className="section-block">
        <div className="section-title"><h2>Choose a topic to explore</h2></div>
        <div className="tutor-topic-list">
          {tree.subjects.map((subj) => subj.units.map((unit) => unit.topics.map((t) => (
            <button key={t.id} className="tutor-topic-row" onClick={() => navigate(`/app/topic/${t.id}`)} data-testid={`tutor-topic-${t.id}`}>
              <div>
                <small>{subj.code} · {unit.name}</small>
                <strong>{t.name}</strong>
              </div>
              <ChevronRight size={16} />
            </button>
          ))))}
        </div>
      </section>
    </div>
  );
}

function TutorSession() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const listRef = useRef(null);

  const load = useCallback(async () => {
    setError("");
    try { setView(await tutorApi.get(sessionId)); }
    catch (e) { setError(apiErrorMessage(e)); }
  }, [sessionId]);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [view?.messages?.length]);

  const send = async (e) => {
    e.preventDefault();
    const text = message.trim();
    if (!text || sending) return;
    setSending(true);
    setMessage("");
    // Optimistic user message
    setView((v) => v && ({ ...v, messages: [...v.messages, { id: `tmp-${Date.now()}`, role: "user", content: text, created_at: new Date().toISOString() }] }));
    try {
      const updated = await tutorApi.send(sessionId, text);
      setView(updated);
    } catch (e) {
      toast.error(apiErrorMessage(e));
      // Roll back optimistic message
      setView((v) => v && ({ ...v, messages: v.messages.filter((m) => !String(m.id).startsWith("tmp-")) }));
    } finally {
      setSending(false);
    }
  };

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!view) return <LoadingState label="Opening your tutor session…" testId="tutor-session-loading" />;

  return (
    <div className="tutor-conversation" data-testid="tutor-session-screen">
      <div className="tutor-conversation-header">
        <button className="back-link" onClick={() => navigate("/app/tutor")} data-testid="tutor-session-back">
          <ArrowLeft size={16} /> Tutor
        </button>
        <div>
          <span className="section-kicker">{view.subject?.code || ""} · Tutor session</span>
          <h2 data-testid="tutor-session-title">{view.topic?.name}</h2>
        </div>
      </div>
      <div className="tutor-message-list" ref={listRef} data-testid="tutor-message-list">
        {view.messages.map((m, i) => (
          <div key={m.id || i} className={`tutor-msg tutor-msg--${m.role}`} data-testid={`tutor-message-${m.role}`}>
            <div className="tutor-msg-role">
              {m.role === "assistant" ? <span className="tutor-role-badge"><Brain size={13} /> Tutor</span> : <span className="tutor-role-badge tutor-role-badge--you"><UserRound size={13} /> You</span>}
            </div>
            <div className="tutor-msg-body">{formatAssistant(m.content)}</div>
          </div>
        ))}
        {sending && (
          <div className="tutor-msg tutor-msg--assistant" data-testid="tutor-thinking">
            <div className="tutor-msg-role"><span className="tutor-role-badge"><Brain size={13} /> Tutor</span></div>
            <div className="tutor-msg-body tutor-thinking"><Loader2 size={14} className="spin" /> Thinking through your doubt…</div>
          </div>
        )}
      </div>
      <form onSubmit={send} className="tutor-composer" data-testid="tutor-composer">
        <Input
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder="Ask a doubt or type your reply…"
          data-testid="tutor-input"
        />
        <Button type="submit" disabled={sending || !message.trim()} data-testid="tutor-send-button">
          {sending ? <Loader2 size={16} className="spin" /> : <><Send size={15} /> Send</>}
        </Button>
      </form>
    </div>
  );
}

// Very light Markdown-ish rendering (headings, bold, lists, paragraphs).
function formatAssistant(text) {
  if (!text) return null;
  const lines = text.split(/\r?\n/);
  const out = [];
  let listBuf = null;
  const flushList = () => {
    if (listBuf) { out.push(<ul key={`ul-${out.length}`}>{listBuf}</ul>); listBuf = null; }
  };
  const inline = (s) => {
    const parts = s.split(/(\*\*[^*]+\*\*)/g);
    return parts.map((p, i) => p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : <React.Fragment key={i}>{p}</React.Fragment>);
  };
  lines.forEach((raw, idx) => {
    const line = raw.trim();
    if (!line) { flushList(); return; }
    const hMatch = line.match(/^(#{1,3})\s+(.*)$/);
    const liMatch = line.match(/^(?:[-*]|\d+\.)\s+(.*)$/);
    if (hMatch) {
      flushList();
      const level = hMatch[1].length;
      const Tag = level === 1 ? "h3" : level === 2 ? "h4" : "h5";
      out.push(<Tag key={`h-${idx}`}>{inline(hMatch[2])}</Tag>);
    } else if (liMatch) {
      if (!listBuf) listBuf = [];
      listBuf.push(<li key={`li-${idx}`}>{inline(liMatch[1])}</li>);
    } else {
      flushList();
      out.push(<p key={`p-${idx}`}>{inline(line)}</p>);
    }
  });
  flushList();
  return out;
}

// ============================================================================
// Profile
// ============================================================================
function Profile() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [ctxNames, setCtxNames] = useState(null);
  useEffect(() => {
    if (user?.context_complete) {
      academicApi.context().then(setCtxNames).catch(() => setCtxNames(null));
    }
  }, [user?.context_complete, user?.context?.department_id]);
  if (!user) return null;
  const initials = user.name.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();

  const onSignOut = async () => {
    await logout();
    window.location.assign("/");
  };

  return (
    <div data-testid="profile-screen">
      <PageHeading eyebrow="Profile" title="Your learning space" body="A simple home for your student details and preferences." />
      <section className="profile-card" data-testid="student-profile-card">
        <div className="avatar">{initials}</div>
        <div>
          <h2 data-testid="profile-name">{user.name}</h2>
          <p data-testid="profile-email">{user.email}</p>
        </div>
      </section>

      <section className="profile-context" data-testid="profile-academic-context">
        <div className="section-title"><h2>Academic profile</h2>
          <button className="text-button" onClick={() => navigate("/onboarding")} data-testid="profile-edit-context">Edit <ChevronRight size={14} /></button>
        </div>
        {ctxNames ? (
          <div className="profile-context-grid">
            <div><small>University</small><strong>{ctxNames.university?.name || "—"}</strong></div>
            <div><small>College</small><strong>{ctxNames.college?.name || "—"}</strong></div>
            <div><small>Department</small><strong>{ctxNames.department?.name || "—"}</strong></div>
            <div><small>Semester</small><strong>{ctxNames.semester?.name || "—"}</strong></div>
          </div>
        ) : (
          <p className="muted-note">Complete onboarding to see your academic profile.</p>
        )}
      </section>

      <section className="settings-list">
        <div>
          <span><strong>Study reminders</strong><small>Keep a gentle daily rhythm</small></span>
          <Switch defaultChecked data-testid="study-reminders-toggle" onCheckedChange={() => toast.success("Preference saved for this device")} />
        </div>
        <div>
          <span><strong>Personalized guidance</strong><small>Use progress to shape recommendations</small></span>
          <Switch defaultChecked data-testid="personalized-guidance-toggle" onCheckedChange={() => toast.success("Preference saved for this device")} />
        </div>
      </section>
      <Button variant="outline" onClick={onSignOut} data-testid="profile-signout-button">
        <LogOut size={16} /> Sign out
      </Button>
    </div>
  );
}

// ============================================================================
// AI Paper Prediction & Previous Papers
// ============================================================================
function PriorityPill({ level }) {
  const map = {
    HIGH: { cls: "priority-pill priority-pill--high", label: "HIGH" },
    MEDIUM: { cls: "priority-pill priority-pill--medium", label: "MEDIUM" },
    LOW: { cls: "priority-pill priority-pill--low", label: "LOW" },
  };
  const cfg = map[level] || map.LOW;
  return <span className={cfg.cls} data-testid={`priority-${level?.toLowerCase()}`}>{cfg.label}</span>;
}

function AiPaperPrediction() {
  const [subjects, setSubjects] = useState(null);
  const [selectedId, setSelectedId] = useState("");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [genCandidates, setGenCandidates] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const d = await predictionApi.subjects();
        setSubjects(d.subjects);
        const first = d.subjects.find((s) => s.ready) || d.subjects[0];
        if (first) setSelectedId(first.id);
      } catch (e) { setError(apiErrorMessage(e)); }
    })();
  }, []);

  const runPredict = async () => {
    if (!selectedId) return;
    setRunning(true); setError(""); setResult(null);
    try {
      const d = await predictionApi.generate({ subject_id: selectedId, generate_candidates: genCandidates });
      setResult(d);
    } catch (e) { setError(apiErrorMessage(e)); }
    finally { setRunning(false); }
  };

  return (
    <div data-testid="prediction-screen">
      <PageHeading
        eyebrow="AI Paper Prediction"
        title="Evidence-based next-paper predictions."
        body="Grounded in the verified Matrusri R25 syllabus + 49 ingested PYQs. Ranked HIGH / MEDIUM / LOW with the exact evidence trail. Recent Matrusri Autonomous papers (2023+) are weighted higher than legacy OU-affiliated papers."
      />

      {!subjects && !error && <LoadingState label="Loading subjects…" testId="prediction-loading-subjects" />}
      {error && <ErrorState message={error} onRetry={() => window.location.reload()} testId="prediction-error" />}

      {subjects && (
        <div className="predict-controls" data-testid="predict-controls">
          <label className="predict-field">
            <span>Subject</span>
            <select
              value={selectedId}
              onChange={(e) => { setSelectedId(e.target.value); setResult(null); }}
              data-testid="predict-subject-select"
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id} disabled={!s.ready}>
                  {s.short_code || s.code} — {s.name} {s.ready ? `(${s.papers} papers · ${s.mapped_questions}/${s.questions} mapped)` : "(no papers)"}
                </option>
              ))}
            </select>
          </label>
          <label className="predict-toggle">
            <input type="checkbox" checked={genCandidates} onChange={(e) => setGenCandidates(e.target.checked)} data-testid="predict-candidates-toggle" />
            <span>Generate AI candidate questions for HIGH units</span>
          </label>
          <Button onClick={runPredict} disabled={!selectedId || running} data-testid="predict-run-button">
            {running ? <><Loader2 size={16} className="spin" /> Analysing…</> : <><TrendingUp size={16} /> Run prediction</>}
          </Button>
        </div>
      )}

      {result && (
        <div className="predict-result" data-testid="predict-result">
          <div className="predict-summary" data-testid="predict-summary">
            <div><strong>{result.totals.papers_analyzed}</strong><span>papers analysed</span></div>
            <div><strong>{result.totals.mapped_questions_available}</strong><span>mapped questions</span></div>
            <div><strong>{result.totals.units_ranked}</strong><span>units ranked</span></div>
          </div>
          <p className="predict-disclaimer" data-testid="predict-disclaimer">
            <ShieldCheck size={14} /> {result.disclaimer}
          </p>

          <ol className="predict-rankings" data-testid="predict-rankings">
            {result.rankings.map((r, idx) => (
              <li key={r.unit_id} className="predict-unit" data-testid={`predict-unit-${idx}`}>
                <header>
                  <div>
                    <span className="predict-unit-order">Unit {r.unit_order}</span>
                    <h3>{r.unit_name}</h3>
                  </div>
                  <div className="predict-unit-meta">
                    <PriorityPill level={r.priority} />
                    <span className="predict-score" data-testid={`predict-unit-score-${idx}`}>{(r.score * 100).toFixed(1)}%</span>
                  </div>
                </header>
                <div className="predict-evidence" data-testid={`predict-evidence-${idx}`}>
                  <span><Layers size={12} /> {r.evidence.mapped_question_count} qs</span>
                  <span>· {r.evidence.contributing_paper_count} papers</span>
                  <span>· OU {r.evidence.OU_affiliated_papers} · AUT {r.evidence.Autonomous_papers}</span>
                  <span>· years {r.evidence.years_covered.join(", ") || "—"}</span>
                </div>
                <div className="predict-components">
                  <span title="Frequency component">Freq {(r.components.frequency * 100).toFixed(0)}%</span>
                  <span title="Recency component">Recency {(r.components.recency * 100).toFixed(0)}%</span>
                  <span title="Regime weight">Regime {(r.components.regime * 100).toFixed(0)}%</span>
                </div>
                {r.candidate_questions?.length > 0 && (
                  <div className="predict-candidates" data-testid={`predict-candidates-${idx}`}>
                    <strong>AI-generated candidate questions</strong>
                    <ul>
                      {r.candidate_questions.map((q, i) => (
                        <li key={i}>{q}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

function PreviousPapers() {
  const [subjects, setSubjects] = useState(null);
  const [selectedId, setSelectedId] = useState("");
  const [papers, setPapers] = useState(null);
  const [summary, setSummary] = useState(null);
  const [regime, setRegime] = useState("all");
  const [year, setYear] = useState("all");
  const [error, setError] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const d = await predictionApi.subjects();
        setSubjects(d.subjects);
        const first = d.subjects.find((s) => s.ready) || d.subjects[0];
        if (first) setSelectedId(first.id);
      } catch (e) { setError(apiErrorMessage(e)); }
    })();
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    (async () => {
      setError(""); setPapers(null); setSummary(null);
      try {
        const [p, s] = await Promise.all([papersApi.bySubject(selectedId), papersApi.summary(selectedId)]);
        setPapers(Array.isArray(p) ? p : (p.papers || []));
        setSummary(s);
      } catch (e) { setError(apiErrorMessage(e)); }
    })();
  }, [selectedId]);

  const filtered = (papers || []).filter((p) => {
    if (regime !== "all" && p.regime !== regime) return false;
    if (year !== "all" && String(p.year) !== year) return false;
    return true;
  });

  const years = Array.from(new Set((papers || []).map((p) => p.year).filter(Boolean))).sort((a, b) => b - a);

  return (
    <div data-testid="previous-papers-screen">
      <PageHeading
        eyebrow="Previous Papers"
        title="Verified past question papers."
        body="Regime-tagged: Osmania University affiliated (up to 2023) vs Matrusri Autonomous (2023+). Every paper links to its source PDF and page range."
      />

      {!subjects && !error && <LoadingState label="Loading subjects…" testId="papers-loading-subjects" />}
      {error && <ErrorState message={error} testId="papers-error" />}

      {subjects && (
        <div className="papers-controls" data-testid="papers-controls">
          <label className="predict-field">
            <span>Subject</span>
            <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} data-testid="papers-subject-select">
              {subjects.map((s) => (
                <option key={s.id} value={s.id} disabled={!s.ready}>
                  {s.short_code || s.code} — {s.name} ({s.papers} papers)
                </option>
              ))}
            </select>
          </label>
          <label className="predict-field">
            <span>Regime</span>
            <select value={regime} onChange={(e) => setRegime(e.target.value)} data-testid="papers-regime-select">
              <option value="all">All</option>
              <option value="Osmania University affiliated">Osmania University (up to 2023)</option>
              <option value="Matrusri Autonomous">Matrusri Autonomous (2023+)</option>
              <option value="Needs Review">Needs Review</option>
            </select>
          </label>
          <label className="predict-field">
            <span>Year</span>
            <select value={year} onChange={(e) => setYear(e.target.value)} data-testid="papers-year-select">
              <option value="all">All</option>
              {years.map((y) => (<option key={y} value={String(y)}>{y}</option>))}
            </select>
          </label>
        </div>
      )}

      {summary && (
        <div className="papers-summary" data-testid="papers-summary">
          <div><strong>{summary.total_papers}</strong><span>total papers</span></div>
          <div><strong>{summary.total_questions}</strong><span>questions</span></div>
          <div><strong>{summary.OU?.papers || 0}</strong><span>OU papers</span></div>
          <div><strong>{summary.AUT?.papers || 0}</strong><span>Autonomous papers</span></div>
        </div>
      )}

      {papers && (
        <div className="papers-list" data-testid="papers-list">
          {filtered.length === 0 && <div className="empty-panel" data-testid="papers-empty"><FileText size={20} /><p>No papers match the current filters.</p></div>}
          {filtered.map((p, i) => (
            <article key={p.id || i} className="paper-card" data-testid={`paper-card-${i}`}>
              <header>
                <div>
                  <span className={`regime-tag regime-tag--${(p.regime || "").replace(/\s+/g, "-").toLowerCase()}`} data-testid={`paper-regime-${i}`}>
                    {p.regime === "Matrusri Autonomous" ? "Autonomous" : p.regime === "Osmania University affiliated" ? "OU" : "Review"}
                  </span>
                  <h3>{p.subject_name_printed || p.subject_id}</h3>
                </div>
                <div className="paper-year"><Clock3 size={12} /> {p.month || ""} {p.year}</div>
              </header>
              <ul className="paper-meta">
                <li><strong>Code</strong> {p.course_code_printed || "—"}</li>
                <li><strong>Type</strong> {p.exam_type || "—"} {p.exam_session ? `(${p.exam_session})` : ""}</li>
                <li><strong>Semester</strong> {p.semester || "—"}</li>
                <li><strong>Marks</strong> {p.max_marks || "—"}</li>
                <li><strong>Duration</strong> {p.duration_hours ? `${p.duration_hours} h` : "—"}</li>
                <li><strong>Questions</strong> {p.question_count || 0}</li>
              </ul>
              {p.regime_evidence && <p className="paper-evidence" data-testid={`paper-evidence-${i}`}><ShieldCheck size={12} /> {p.regime_evidence}</p>}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

// ============================================================================
// Onboarding Wizard — University → College → Department → Semester
// ============================================================================
function Onboarding() {
  const navigate = useNavigate();
  const { refreshUser } = useAuth();
  const [step, setStep] = useState(1);
  const [selection, setSelection] = useState({ university: null, college: null, department: null, semester: null });
  const [universities, setUniversities] = useState(null);
  const [colleges, setColleges] = useState(null);
  const [departments, setDepartments] = useState(null);
  const [semesterData, setSemesterData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const stepTitles = ["University", "College", "Department", "Semester"];

  useEffect(() => {
    setLoading(true);
    onboardingApi.universities()
      .then((data) => setUniversities(data))
      .catch((e) => setError(apiErrorMessage(e)))
      .finally(() => setLoading(false));
  }, []);

  const pickUniversity = async (uni) => {
    setSelection({ university: uni, college: null, department: null, semester: null });
    setColleges(null);
    setStep(2);
    setLoading(true);
    try { setColleges(await onboardingApi.colleges(uni.id)); }
    catch (e) { setError(apiErrorMessage(e)); }
    finally { setLoading(false); }
  };
  const pickCollege = async (col) => {
    setSelection((s) => ({ ...s, college: col, department: null, semester: null }));
    setDepartments(null);
    setStep(3);
    setLoading(true);
    try { setDepartments(await onboardingApi.departments(col.id)); }
    catch (e) { setError(apiErrorMessage(e)); }
    finally { setLoading(false); }
  };
  const pickDepartment = async (dept) => {
    setSelection((s) => ({ ...s, department: dept, semester: null }));
    setSemesterData(null);
    setStep(4);
    setLoading(true);
    try { setSemesterData(await onboardingApi.semesters(dept.id)); }
    catch (e) { setError(apiErrorMessage(e)); }
    finally { setLoading(false); }
  };
  const pickSemester = (sem) => setSelection((s) => ({ ...s, semester: sem }));

  const canConfirm = !!(selection.university && selection.college && selection.department && (
    selection.department.is_pilot ? selection.semester : true
  ));

  const confirm = async () => {
    if (!canConfirm) return;
    setSaving(true);
    setError("");
    try {
      await meApi.updateContext({
        university_id: selection.university.id,
        college_id: selection.college.id,
        department_id: selection.department.id,
        semester_id: selection.semester?.id || null,
      });
      await refreshUser();
      toast.success("Academic profile saved");
      navigate("/app", { replace: true });
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setSaving(false);
    }
  };

  const goBack = () => step > 1 && setStep(step - 1);

  return (
    <main className="onboarding-page" data-testid="onboarding-screen">
      <header className="onboarding-header">
        <Logo compact />
        <div className="onboarding-progress" data-testid="onboarding-progress">
          {stepTitles.map((t, i) => (
            <div key={t} className={`onboarding-step ${step > i + 1 ? "done" : ""} ${step === i + 1 ? "current" : ""}`}>
              <span>{i + 1}</span>
              <small>{t}</small>
            </div>
          ))}
        </div>
      </header>

      <section className="onboarding-body">
        {step > 1 && (
          <button className="back-link" onClick={goBack} data-testid="onboarding-back">
            <ArrowLeft size={16} /> Back
          </button>
        )}
        <div className="onboarding-heading">
          <span className="section-kicker">Step {step} of 4</span>
          <h1 data-testid="onboarding-step-title">Choose your {stepTitles[step - 1].toLowerCase()}</h1>
          <p>
            {step === 1 && "We'll tailor the platform to your university's academic context."}
            {step === 2 && `Colleges under ${selection.university?.name}.`}
            {step === 3 && `Departments at ${selection.college?.name}. All 7 branches share a common first-year curriculum.`}
            {step === 4 && `Semesters in ${selection.department?.name}. Choose the semester you're currently studying.`}
          </p>
        </div>

        {error && <div className="auth-error" data-testid="onboarding-error">{error}</div>}
        {loading ? (
          <LoadingState testId="onboarding-loading" />
        ) : step === 1 ? (
          <div className="option-list" data-testid="onboarding-universities">
            {(universities || []).map((u) => (
              <button key={u.id} className="option-card" onClick={() => pickUniversity(u)} data-testid={`onboarding-university-${u.code}`}>
                <GraduationCap size={20} />
                <span><strong>{u.name}</strong><small>{u.code}{u.country ? ` · ${u.country}` : ""}</small></span>
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        ) : step === 2 ? (
          <div className="option-list" data-testid="onboarding-colleges">
            {(colleges || []).map((c) => (
              <button key={c.id} className="option-card" onClick={() => pickCollege(c)} data-testid={`onboarding-college-${c.code}`}>
                <Building2 size={20} />
                <span><strong>{c.name}</strong><small>{c.code}</small></span>
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        ) : step === 3 ? (
          <div className="option-list" data-testid="onboarding-departments">
            {(departments || []).map((d) => (
              <button key={d.id} className="option-card" onClick={() => pickDepartment(d)} data-testid={`onboarding-department-${d.code}`}>
                <School size={20} />
                <span>
                  <strong>{d.name}</strong>
                  <small>{d.code}{d.is_pilot ? " · Pilot ready" : " · Coming soon"}</small>
                </span>
                {d.is_pilot && <span className="pilot-pill" data-testid={`pilot-pill-${d.code}`}>PILOT</span>}
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        ) : (
          <div className="onboarding-semester">
            {semesterData?.is_pilot ? (
              <div className="semester-grid" data-testid="onboarding-semesters">
                {(semesterData.semesters || []).map((s) => (
                  <button
                    key={s.id}
                    onClick={() => pickSemester(s)}
                    className={`semester-chip ${selection.semester?.id === s.id ? "selected" : ""}`}
                    data-testid={`onboarding-semester-${s.number}`}
                  >
                    <strong>{s.name}</strong>
                    <small>Sem {s.number}</small>
                  </button>
                ))}
              </div>
            ) : (
              <div className="coming-soon" data-testid="onboarding-non-pilot-notice">
                <div className="coming-icon"><Sparkles size={22} /></div>
                <h2>{selection.department?.name} — coming soon</h2>
                <p>Academic knowledge for this department is being added. You can still explore the platform; official syllabus and Exam Intelligence for the shared first-year subjects are already live.</p>
              </div>
            )}
          </div>
        )}

        {step === 4 && (
          <div className="onboarding-summary" data-testid="onboarding-summary">
            <div className="summary-title">Your academic profile</div>
            <ul>
              <li><small>University</small><strong>{selection.university?.name}</strong></li>
              <li><small>College</small><strong>{selection.college?.name}</strong></li>
              <li><small>Department</small><strong>{selection.department?.name}</strong></li>
              <li><small>Semester</small><strong>{selection.semester?.name || (selection.department?.is_pilot ? "Pick a semester above" : "Not required for non-pilot departments")}</strong></li>
            </ul>
            <Button onClick={confirm} disabled={saving || !canConfirm} data-testid="onboarding-confirm-button">
              {saving ? <><Loader2 size={16} className="spin" /> Saving…</> : <>Save & continue <ArrowRight size={16} /></>}
            </Button>
          </div>
        )}
      </section>
    </main>
  );
}

// ============================================================================
// Admin Dashboard (role='admin' required)
// ============================================================================
function RequireAdmin({ children }) {
  const { user, initializing } = useAuth();
  const location = useLocation();
  if (initializing || user === null) return <LoadingState label="Loading admin…" testId="admin-loading" />;
  if (!user) return <Navigate to="/auth?mode=signin" replace />;
  if (user.role !== "admin") return <Navigate to="/app" replace />;
  return children;
}

function AdminDashboard() {
  const { logout } = useAuth();
  const navigate = useNavigate();
  const [tab, setTab] = useState("papers");
  const [subjects, setSubjects] = useState(null);
  const [summary, setSummary] = useState(null);
  const [papers, setPapers] = useState(null);
  const [filterSubject, setFilterSubject] = useState("");
  const [filterRegime, setFilterRegime] = useState("");
  const [ingestBusy, setIngestBusy] = useState(false);
  const [ingestResult, setIngestResult] = useState(null);
  const [error, setError] = useState("");

  const loadAll = useCallback(async () => {
    setError("");
    try {
      const [subs, sum] = await Promise.all([adminApi.subjects(), adminApi.papersSummary()]);
      setSubjects(subs);
      setSummary(sum);
    } catch (e) { setError(apiErrorMessage(e)); }
  }, []);

  useEffect(() => { loadAll(); }, [loadAll]);

  useEffect(() => {
    (async () => {
      try {
        const params = {};
        if (filterSubject) params.subject_id = filterSubject;
        if (filterRegime) params.regime = filterRegime;
        const d = await adminApi.papers(params);
        setPapers(Array.isArray(d) ? d : (d.papers || []));
      } catch (e) { setError(apiErrorMessage(e)); }
    })();
  }, [filterSubject, filterRegime]);

  const runIngest = async () => {
    setIngestBusy(true);
    try {
      const r = await adminApi.ingest();
      setIngestResult(r);
      toast.success(`Ingestion complete — created ${r.papers_created ?? 0}, skipped ${r.papers_skipped ?? 0}`);
      await loadAll();
    } catch (e) { toast.error(apiErrorMessage(e)); }
    finally { setIngestBusy(false); }
  };

  return (
    <div className="admin-shell" data-testid="admin-shell">
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div>
          <span className="section-kicker">Admin</span>
          <h1 data-testid="admin-title">UniMind Admin Dashboard</h1>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <Button variant="outline" onClick={() => navigate("/app")} data-testid="admin-back-to-app"><ArrowLeft size={14} /> Back to App</Button>
          <Button variant="outline" onClick={async () => { await logout(); window.location.assign("/"); }} data-testid="admin-signout">Sign out</Button>
        </div>
      </header>

      {error && <ErrorState message={error} onRetry={loadAll} testId="admin-error" />}

      <div className="admin-tabs" data-testid="admin-tabs">
        <button className={tab === "papers" ? "active" : ""} onClick={() => setTab("papers")} data-testid="admin-tab-papers">Papers</button>
        <button className={tab === "structure" ? "active" : ""} onClick={() => setTab("structure")} data-testid="admin-tab-structure">Academic Structure</button>
        <button className={tab === "ingest" ? "active" : ""} onClick={() => setTab("ingest")} data-testid="admin-tab-ingest">Ingestion</button>
      </div>

      {tab === "papers" && (
        <div data-testid="admin-papers-panel">
          {summary && (
            <div className="predict-summary" style={{ marginBottom: 16 }} data-testid="admin-papers-summary">
              <div><strong>{summary.reduce((n, r) => n + (r.OU?.papers || 0) + (r.AUT?.papers || 0) + (r.REV?.papers || 0), 0)}</strong><span>total papers</span></div>
              <div><strong>{summary.reduce((n, r) => n + (r.OU?.questions || 0) + (r.AUT?.questions || 0) + (r.REV?.questions || 0), 0)}</strong><span>questions</span></div>
              <div><strong>{summary.reduce((n, r) => n + (r.OU?.papers || 0), 0)}</strong><span>OU papers</span></div>
              <div><strong>{summary.reduce((n, r) => n + (r.AUT?.papers || 0), 0)}</strong><span>Autonomous</span></div>
            </div>
          )}
          <div className="papers-controls" data-testid="admin-papers-filters">
            <label className="predict-field">
              <span>Subject</span>
              <select value={filterSubject} onChange={(e) => setFilterSubject(e.target.value)} data-testid="admin-filter-subject">
                <option value="">All subjects</option>
                {(subjects || []).map((s) => (<option key={s.id} value={s.id}>{s.code} — {s.name}</option>))}
              </select>
            </label>
            <label className="predict-field">
              <span>Regime</span>
              <select value={filterRegime} onChange={(e) => setFilterRegime(e.target.value)} data-testid="admin-filter-regime">
                <option value="">All</option>
                <option value="Osmania University affiliated">Osmania University</option>
                <option value="Matrusri Autonomous">Matrusri Autonomous</option>
                <option value="Needs Review">Needs Review</option>
              </select>
            </label>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table className="admin-table" data-testid="admin-papers-table">
              <thead><tr>
                <th>Year</th><th>Subject</th><th>Code</th><th>Regime</th><th>Type</th><th>Marks</th><th>Qs</th><th>Verification</th>
              </tr></thead>
              <tbody>
                {(papers || []).map((p, i) => (
                  <tr key={p.id || i} data-testid={`admin-paper-row-${i}`}>
                    <td>{p.month || ""} {p.year || ""}</td>
                    <td>{p.subject_name_printed || "—"}</td>
                    <td>{p.course_code_printed || "—"}</td>
                    <td><span className={`regime-tag regime-tag--${(p.regime || "").replace(/\s+/g, "-").toLowerCase()}`}>{p.regime === "Matrusri Autonomous" ? "AUT" : p.regime === "Osmania University affiliated" ? "OU" : "REV"}</span></td>
                    <td>{p.exam_type || "—"}</td>
                    <td>{p.max_marks || "—"}</td>
                    <td>{p.question_count || 0}</td>
                    <td>{p.verification_status || "—"}</td>
                  </tr>
                ))}
                {papers && papers.length === 0 && <tr><td colSpan={8} style={{ textAlign: "center", padding: 20, color: "var(--muted)" }}>No papers match the current filters.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "structure" && (
        <div data-testid="admin-structure-panel">
          <table className="admin-table">
            <thead><tr><th>Subject</th><th>Code</th><th>Semester</th><th>Department</th></tr></thead>
            <tbody>
              {(subjects || []).map((s) => (
                <tr key={s.id} data-testid={`admin-subject-row-${s.id}`}>
                  <td>{s.name}</td>
                  <td>{s.code}</td>
                  <td>{s.semester?.name || "—"}</td>
                  <td>{s.department?.code || "shared"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "ingest" && (
        <div data-testid="admin-ingest-panel" style={{ background: "#fff", border: "1px solid var(--line)", padding: 20 }}>
          <h2 style={{ marginTop: 0, fontSize: 16, fontWeight: 700 }}>PYQ Ingestion</h2>
          <p style={{ fontSize: 13, color: "var(--muted)", lineHeight: 1.5 }}>
            Idempotent: re-running only adds new papers detected in{" "}
            <code>{"/app/ingest_data/pdf{1,2}_pyqs.json"}</code>.
            Existing papers are skipped via dedup keys.
          </p>
          <Button onClick={runIngest} disabled={ingestBusy} data-testid="admin-run-ingest">
            {ingestBusy ? <><Loader2 size={14} className="spin" /> Ingesting…</> : <><RefreshCcw size={14} /> Run PYQ ingestion</>}
          </Button>
          {ingestResult && (
            <div className="predict-summary" style={{ marginTop: 16, gridTemplateColumns: "repeat(4,1fr)" }} data-testid="admin-ingest-result">
              <div><strong>{ingestResult.papers_created ?? 0}</strong><span>papers created</span></div>
              <div><strong>{ingestResult.papers_skipped ?? 0}</strong><span>papers skipped</span></div>
              <div><strong>{ingestResult.needs_review_papers ?? 0}</strong><span>needs review</span></div>
              <div><strong>{(ingestResult.anomalies || []).length}</strong><span>anomalies</span></div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ============================================================================
// Root
// ============================================================================
function RootGate() {
  const { user, initializing } = useAuth();
  if (initializing) return <LoadingState label="Starting UniMind AI…" testId="root-loading" />;
  if (!user) return <Welcome />;
  return <Navigate to={user.role === "admin" ? "/admin" : "/app"} replace />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Toaster position="top-center" richColors closeButton />
        <Routes>
          <Route path="/" element={<RootGate />} />
          <Route path="/auth" element={<AuthScreen />} />
          <Route path="/onboarding" element={<RequireAuth requireContext={false}><Onboarding /></RequireAuth>} />
          <Route path="/app/*" element={<RequireAuth><Shell /></RequireAuth>} />
          <Route path="/admin/*" element={<RequireAdmin><AdminDashboard /></RequireAdmin>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <Analytics />
      </BrowserRouter>
    </AuthProvider>
  );
}
