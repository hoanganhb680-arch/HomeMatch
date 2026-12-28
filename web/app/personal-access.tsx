import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { AquaDialog } from "./aqua-dialog";
import { api, ApiError, type Session } from "./contracts";

function IdentityFields({ reset = false }: { reset?: boolean }) {
  return (
    <>
      <label>
        Tên tài khoản
        <input
          name="account"
          required
          autoComplete="username"
          minLength={3}
          maxLength={60}
          pattern="[a-zA-Z0-9][a-zA-Z0-9._\-]{2,59}"
          autoCapitalize="none"
          spellCheck={false}
        />
      </label>
      <small>
        3–60 ký tự, bắt đầu bằng chữ không dấu hoặc số. Có thể thêm dấu chấm, gạch dưới và gạch ngang.
      </small>
      {reset && (
        <label>
          Mã khôi phục
          <input name="code" required maxLength={128} autoComplete="off" spellCheck={false} />
        </label>
      )}
      <label>
        {reset ? "Mật khẩu mới" : "Đặt mật khẩu"}
        <input
          type="password"
          autoComplete="new-password"
          name="password"
          minLength={15}
          maxLength={200}
          required
        />
      </label>
      <small>Dùng ít nhất 15 ký tự.</small>
    </>
  );
}

export function Recovery({ close }: { close: () => void }) {
  const [problem, error] = useState("");
  const [busy, wait] = useState(false);
  const [done, finish] = useState(false);
  async function reset(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    wait(true);
    try {
      await api("/auth/recover", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(new FormData(e.currentTarget))),
      });
      finish(true);
    } catch (err) {
      error(
        err instanceof ApiError && err.httpStatus === 400
          ? "Kiểm tra tên tài khoản và mã chưa sử dụng."
          : "Chưa đặt lại được mật khẩu. Hãy kiểm tra phiên đăng nhập rồi thử lại.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <AquaDialog title="Khôi phục tài khoản" open onClose={close} className="identity-dialog">
      {done ? (
        <div className="identity-body">
          <p role="status">
            Đã đổi mật khẩu và đăng xuất các phiên cũ. Sau khi đăng nhập, hãy tạo mã khôi phục mới.
          </p>
          <button className="button primary" onClick={close}>
            Về đăng nhập
          </button>
        </div>
      ) : (
        <form className="identity-body" onSubmit={reset}>
          <p>Nhập mã đã lưu khi tạo tài khoản cá nhân. Đổi mật khẩu sẽ kết thúc tất cả phiên.</p>
          <IdentityFields reset />
          {problem && <p role="alert">{problem}</p>}
          <button className="button primary" disabled={busy}>
            Đặt lại mật khẩu
          </button>
        </form>
      )}
    </AquaDialog>
  );
}

type Device = { id: string; current: boolean; expires_at: number };

export function AccountPanel({
  session,
  close,
  update,
}: {
  session: Session;
  close: () => void;
  update: (s: Session) => void;
}) {
  const [code, setCode] = useState("");
  const [busy, wait] = useState(false);
  const [problem, error] = useState("");
  const expectedAccount = session.account;
  const devices = useQuery({
    queryKey: ["devices", expectedAccount],
    staleTime: 0,
    queryFn: ({ signal }) => api<{ sessions: Device[] }>("/auth/sessions", { signal, expectedAccount }),
  });
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    wait(true);
    error("");
    try {
      const result = await api<{ session?: Session; recovery_code: string }>(
        session.guest ? "/auth/register" : "/auth/recovery-code",
        { expectedAccount, method: "POST", body: JSON.stringify(data) },
      );
      form.reset();
      setCode(result.recovery_code);
      if (result.session) update(result.session);
      void devices.refetch();
    } catch (err) {
      error(
        err instanceof ApiError && err.httpStatus === 409
          ? "Tên đăng nhập đã được dùng. Hãy chọn tên khác."
          : err instanceof ApiError && err.httpStatus === 403
            ? "Chưa xác nhận được mật khẩu."
            : "Chưa xác nhận được thay đổi. Hãy kiểm tra lại phiên trước khi thử lại.",
      );
    } finally {
      wait(false);
    }
  }
  async function revoke(ref: string) {
    wait(true);
    error("");
    try {
      await api("/auth/sessions/" + ref, { method: "DELETE", expectedAccount });
      await devices.refetch();
    } catch {
      error("Chưa xác nhận được phiên đã kết thúc.");
    } finally {
      wait(false);
    }
  }
  return (
    <AquaDialog title="Tài khoản và phiên" open onClose={close} className="identity-dialog">
      <div className="identity-body">
        <h3>{session.display_name || session.account}</h3>
        {code ? (
          <section className="identity-key">
            <h4>Mã khôi phục dùng một lần</h4>
            <p>Hãy lưu mã ở nơi riêng tư. Bạn chỉ xem được mã này tại đây.</p>
            <output aria-label="Mã khôi phục">{code}</output>
            <button className="button secondary" onClick={() => setCode("")}>
              Tôi đã lưu mã
            </button>
          </section>
        ) : (
          session.personal && (
            <form onSubmit={save}>
              {session.guest ? (
                <>
                  <p>
                    Thoát hoặc hết phiên sẽ làm bạn mất quyền truy cập dữ liệu khách. Tạo tài khoản để giữ
                    lịch sử tìm trọ trên thiết bị khác.
                  </p>
                  <IdentityFields />
                </>
              ) : (
                <>
                  <p>Tạo mã khôi phục mới sẽ vô hiệu hóa mã trước đó.</p>
                  <label>
                    Mật khẩu hiện tại
                    <input
                      type="password"
                      autoComplete="current-password"
                      name="password"
                      required
                      maxLength={200}
                    />
                  </label>
                </>
              )}
              <button className="button primary" disabled={busy}>
                {session.guest ? "Tạo tài khoản" : "Tạo mã khôi phục mới"}
              </button>
            </form>
          )
        )}
        {problem && <p role="alert">{problem}</p>}
        <h4>Phiên đang hoạt động</h4>
        {devices.isError && (
          <button className="text-button" onClick={() => void devices.refetch()}>
            Tải lại danh sách phiên
          </button>
        )}
        {devices.data?.sessions.map((d) => (
          <div key={d.id} className="device-line">
            <span>
              {d.current ? "Phiên này" : "Phiên khác"}
              <small>Hết hạn {new Date(d.expires_at * 1000).toLocaleString("vi-VN")}</small>
            </span>
            {!d.current && (
              <button className="text-button" disabled={busy} onClick={() => void revoke(d.id)}>
                Kết thúc
              </button>
            )}
          </div>
        ))}
        {(devices.data?.sessions.length ?? 0) > 1 && (
          <button className="button secondary" disabled={busy} onClick={() => void revoke("others")}>
            Đăng xuất các phiên khác
          </button>
        )}
      </div>
    </AquaDialog>
  );
}
