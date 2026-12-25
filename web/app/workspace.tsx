"use client";

import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { clearDrafts } from "./chat-drafts";
import { Icon, Mark } from "./interface-icon";
import { ApiError, api, sessionChangedEvent, type Session } from "./contracts";
import { Dashboard } from "./dashboard";

function Login({ initialUsername, onLogin, unavailable }: {
  initialUsername: string; onLogin: (session: Session) => void; unavailable: boolean;
}) {
  const [account, setAccount] = useState(initialUsername);
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [problem, setProblem] = useState<"credentials" | "connection" | null>(null);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const passwordInput = useRef<HTMLInputElement>(null);
  const invalid = problem === "credentials";
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setProblem(null);
    try {
      const session = await api<Session>("/auth/login", { method: "POST", body: JSON.stringify({ account, password }) });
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
        </form>
      </section>
      <div className="welcome-scene">
        <p>Tìm nơi hợp với mình.</p>
      </div>
    </div>
  </main>;
}



function SessionGate({ initialUsername }: { initialUsername: string }) {
  const client = useQueryClient();
  const session = useQuery({
    queryKey: ["session"],
    queryFn: async () => {
      try { return await api<Session>("/auth/session"); }
      catch (error) {
        if (error instanceof ApiError && error.httpStatus === 401) return null;
        throw error;
      }
    },
    retry: false,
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
  useEffect(() => {
    function syncSession() { void client.invalidateQueries({ queryKey: ["session"] }); }
    window.addEventListener(sessionChangedEvent, syncSession);
    return () => window.removeEventListener(sessionChangedEvent, syncSession);
  }, [client]);
  if (session.isPending) return <main className="loading"><Mark /> <p>Đang mở HomeMatch…</p></main>;
  if (!session.data) return <Login initialUsername={initialUsername} onLogin={data => {
    client.setQueryData(["session"], data);
    void client.invalidateQueries({ queryKey: ["session"] });
  }} unavailable={session.isError} />;
  const activeSession = session.data;
  return <Dashboard key={activeSession.account} session={activeSession} onLogout={() => {
    void api("/auth/logout", { method: "POST", expectedAccount: activeSession.account }).then(() => {
      clearDrafts(activeSession.account);
      client.removeQueries({ predicate: query => query.queryKey[0] !== "session" });
      client.setQueryData(["session"], null);
    }).catch(() => void client.invalidateQueries({ queryKey: ["session"] }));
  }} />;
}

export default function Workspace({ initialUsername }: { initialUsername: string }) {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 3000, retry: false } } }));
  return <QueryClientProvider client={client}><SessionGate initialUsername={initialUsername} /></QueryClientProvider>;
}
