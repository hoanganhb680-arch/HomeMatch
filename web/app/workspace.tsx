"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { clearDrafts } from "./chat-drafts";
import { Icon, Mark } from "./interface-icon";
import { MascotMiu } from "./mascot-miu";
import { ApiError, api, sessionChangedEvent, type Session } from "./contracts";
import { Recovery } from "./personal-access";
import { Dashboard } from "./dashboard";

const LOGIN_STEPS = [
  { code: "01", title: "Xem kho phòng sẵn có & bản đồ di chuyển", detail: "Lướt ngay phòng công khai đã lọc và vùng 10–15 phút thực tế." },
  { code: "02", title: "Nhờ Miu AI lọc gu & soi phí ẩn", detail: "Chuyển sang trợ lý đa tác tử hoặc dán bài Facebook/Zalo kiểm tra điện nước." },
  { code: "03", title: "Chốt phòng an toàn bằng Minimax Regret", detail: "So sánh tổng thực chi và nhận câu hỏi ưu tiên hỏi chủ nhà trước khi xem." },
] as const;

function Login({ allowGuest, initialUsername, onLogin, unavailable }: {
  allowGuest: boolean; initialUsername: string; onLogin: (session: Session) => void; unavailable: boolean;
}) {
  const [restore, setRestore] = useState(false);
  const [account, setAccount] = useState(initialUsername);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [problem, setProblem] = useState<"credentials" | "connection" | null>(null);
  const [busy, setBusy] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const submitting = useRef(false);
  const passwordInput = useRef<HTMLInputElement>(null);
  const invalid = problem === "credentials";

  useEffect(() => {
    const prefersReduced = typeof window !== "undefined"
      && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      setPaused(true);
      return;
    }
    if (paused) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        setStepIndex(current => (current + 1) % LOGIN_STEPS.length);
      }
    }, 4500);
    return () => window.clearInterval(timer);
  }, [paused]);
  async function submit(event: FormEvent, guest=false) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setProblem(null);
    try {
      const session = await api<Session>(guest?"/auth/guest":"/auth/login", { method: "POST", body: guest? undefined:JSON.stringify({ account, password }) });
      onLogin(session);
    } catch (error) {
      if (error instanceof ApiError && error.httpStatus === 401) {
        setProblem("credentials");
        passwordInput.current?.focus();
      } else {
        setProblem("connection");
      }
    } finally {
      setBusy(false);
      submitting.current = false;
    }
  }
  return <main className="welcome">
    <div className="welcome-panel">
      <section className="welcome-auth" aria-labelledby="login-title">
        <div className="brand welcome-brand"><Mark /><span>HomeMatch</span></div>
        <form className="login" onSubmit={submit}>
          <header className="login-heading">
            <h1 id="login-title">Đăng nhập</h1>
            <p>Tiếp tục cuộc trò chuyện tìm nhà của bạn.</p>
          </header>
          <div className="login-fields">
            <div className="login-field">
              <label htmlFor="login-account">Tài khoản</label>
              <input id="login-account" name="username" value={account}
                onChange={event => setAccount(event.target.value)} autoComplete="username"
                autoCapitalize="none" spellCheck={false} maxLength={60} required
                aria-invalid={invalid || undefined} aria-describedby={invalid ? "login-error" : undefined} />
            </div>
            <div className="login-field">
              <label htmlFor="login-password">Mật khẩu</label>
              <div className="password-field">
                <input ref={passwordInput} id="login-password" name="password" type={showPassword ? "text" : "password"}
                  value={password} onChange={event => setPassword(event.target.value)}
                  autoComplete="current-password" maxLength={200} required
                  aria-invalid={invalid || undefined} aria-describedby={invalid ? "login-error" : undefined} />
                <button className="login-visibility" type="button" aria-controls="login-password"
                  onClick={() => setShowPassword(!showPassword)}>
                  {showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                </button>
              </div>
            </div>
          </div>
          {(problem || unavailable) && <p id="login-error" className="login-error" role="alert">
            {invalid ? "Tài khoản hoặc mật khẩu không đúng." : "Chưa kết nối được HomeMatch. Vui lòng thử lại."}
          </p>}
          <button type="submit" className="button primary login-submit" disabled={busy}>
            {busy ? "Đang đăng nhập…" : "Đăng nhập"} <Icon name="arrow" size={19}/>
          </button>
          {allowGuest && <div className="login-guest-block">
            <button type="button" className="button secondary login-guest" disabled={busy} onClick={event=>void submit(event,true)}>
              Tiếp tục với tư cách khách
            </button>
            <div className="identity-entry">
              <span className="login-guest-hint">Xem phòng ngay · Giữ nguyên hồ sơ khi tạo tài khoản sau</span>
              <button type="button" className="text-button" disabled={busy} onClick={()=>setRestore(true)}>Quên mật khẩu?</button>
            </div>
          </div>}
        </form>
        {restore && <Recovery close={()=>setRestore(false)}/>}
      </section>
      <div className="welcome-scene" data-paused={paused || undefined}>
        <div className="welcome-scene-top">
          <div className="welcome-mascot-pill">
            <MascotMiu size={34} state={stepIndex === 1 ? "search" : stepIndex === 2 ? "happy" : "idle"} />
            <span>Trợ lý Miu AI · F01–F05</span>
          </div>
          <button
            type="button"
            className="welcome-pause"
            aria-pressed={paused}
            aria-label={paused ? "Tiếp tục chuyển bước quy trình" : "Tạm dừng chuyển bước quy trình"}
            onClick={() => setPaused(current => !current)}
          >
            {paused ? "▶ Tiếp tục" : "⏸ Tạm dừng"}
          </button>
        </div>
        <div className="welcome-scene-bottom">
          <p className="welcome-headline">Tìm nơi hợp với mình.</p>
          <ol className="welcome-steps" aria-label="Quy trình tìm phòng an toàn">
            {LOGIN_STEPS.map((step, idx) => (
              <li key={step.code} className={idx === stepIndex ? "is-active" : undefined}>
                <button
                  type="button"
                  className="welcome-step-btn"
                  aria-current={idx === stepIndex ? "step" : undefined}
                  onClick={() => { setStepIndex(idx); setPaused(true); }}
                >
                  <span className="welcome-step-code">{step.code}</span>
                  <span>
                    <strong>{step.title}</strong>
                    <small>{step.detail}</small>
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  </main>;
}



// A cookie is shared by tabs, while each tab has its own query cache. Send
// only a change notification. Identity always comes from the session endpoint.
function useSessionSync() {
  const client = useQueryClient();
  const channel = useRef<BroadcastChannel | null>(null);
  useEffect(() => {
    function refresh() {
      void client.resetQueries({ queryKey: ["session"], exact: true });
    }
    function storage(event: StorageEvent) {
      if (event.key === sessionChangedEvent) refresh();
    }
    if (typeof BroadcastChannel !== "undefined") {
      channel.current = new BroadcastChannel(sessionChangedEvent);
      channel.current.onmessage = refresh;
    }
    window.addEventListener(sessionChangedEvent, refresh);
    window.addEventListener("storage", storage);
    return () => {
      channel.current?.close();
      channel.current = null;
      window.removeEventListener(sessionChangedEvent, refresh);
      window.removeEventListener("storage", storage);
    };
  }, [client]);
  return (value: Session | null) => {
    void client.cancelQueries({ queryKey: ["session"], exact: true });
    client.setQueryData(["session"], value);
    if (channel.current) channel.current.postMessage(null);
    else {
      try { localStorage.setItem(sessionChangedEvent, crypto.randomUUID()); }
      catch { /* Browsers without shared storage revalidate on focus. */ }
    }
  };
}

function SessionGate({ initialUsername, allowGuest }: { initialUsername: string; allowGuest:boolean }) {
  const client = useQueryClient();
  const publishSession = useSessionSync();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: async ({ signal }) => {
      try { return await api<Session>("/auth/session", { signal }); }
      catch (error) {
        if (error instanceof ApiError && error.httpStatus === 401) return null;
        throw error;
      }
    },
    retry: false, refetchOnWindowFocus: "always",
    refetchInterval: query => query.state.data ? 60_000 : false,
  });
  const account = session.data?.account;
  const previousAccount = useRef<string | undefined>(undefined);
  useEffect(() => {
    const previous = previousAccount.current;
    if (previous && previous !== account) {
      clearDrafts(previous);
      client.removeQueries({ predicate: query => query.queryKey[1] === previous });
    }
    previousAccount.current = account;
  }, [account, client]);
  if (session.isPending) return <main className="loading"><Mark /> <p>Đang mở HomeMatch…</p></main>;
  if (!session.data) return <Login allowGuest={allowGuest} initialUsername={initialUsername} onLogin={data => {
    publishSession(data);
    void client.invalidateQueries({ queryKey: ["session"] });
  }} unavailable={session.isError} />;
  const activeSession = session.data;
  return <Dashboard updateSession={publishSession} key={activeSession.account} session={activeSession} onLogout={() => {
    void api("/auth/logout", { method: "POST", expectedAccount: activeSession.account }).then(() => {
      clearDrafts(activeSession.account);
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      publishSession(null);
    }).catch(() => void client.invalidateQueries({ queryKey: ["session"] }));
  }} />;
}

export default function Workspace({ initialUsername, allowGuest }: { initialUsername: string; allowGuest:boolean }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 3000, retry: false } } }));
  return <QueryClientProvider client={client}><SessionGate allowGuest={allowGuest} initialUsername={initialUsername} /></QueryClientProvider>;
}
