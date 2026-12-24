"use client";

import dynamic from "next/dynamic";
import { candidateLabels, previewStepCount, rentLabel, type Candidate, type PreviewRun } from "./research-preview-data";

const ResearchMap = dynamic(() => import("./research-map"), {
  ssr: false,
  loading: () => <p className="research-map-skeleton" role="status">Đang mở bản đồ…</p>,
});

export function MapIcon() {
  return <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.65"
    aria-hidden="true" strokeLinecap="round" strokeLinejoin="round">
    <path d="m3.5 6 5.7-2.5 5.6 2.5 5.7-2.5V18l-5.7 2.5L9.2 18l-5.7 2.5V6Zm5.7-2.5V18m5.6-12v14.5" />
  </svg>;
}

function statusLabel(run: PreviewRun) {
  return run.status === "done" ? "Đã hoàn tất mô phỏng"
    : run.status === "stopped" ? "Đã dừng mô phỏng" : run.activity.at(-1)?.label;
}

export function hasChatCard(run: PreviewRun, candidate: Candidate) {
  return run.status !== "running" && (candidate.status === "match" || candidate.status === "verify");
}

export function ResearchReport({ run, selectedId, onStop, onOpenMap, onShowOnMap }: {
  run: PreviewRun;
  selectedId: string | null;
  onStop: () => void;
  onOpenMap: () => void;
  onShowOnMap: (id: string) => void;
}) {
  const matches = run.candidates.filter(candidate => candidate.status === "match");
  const uncertain = run.candidates.filter(candidate => candidate.status === "verify");

  function cards(candidates: Candidate[]) {
    return candidates.map(candidate => <article className="research-card" key={candidate.id}
      id={"research-card-" + candidate.id} aria-label={candidate.title} tabIndex={-1}
      data-selected={selectedId === candidate.id} data-status={candidate.status}>
      <div className="research-card-head">
        <div><h4>{candidate.title}</h4><span>{candidate.area}</span></div>
        <strong>{rentLabel(candidate)}</strong>
      </div>
      <p>{candidate.reason}</p>
      <footer>
        <span className="research-candidate-label" data-status={candidate.status}>{candidateLabels[candidate.status]}</span>
        {candidate.position && <button type="button" className="text-button" onClick={() => onShowOnMap(candidate.id)}>
          Xem trên bản đồ
        </button>}
      </footer>
    </article>);
  }

  return <section className="research-report" aria-label="Kết quả tìm nhà mẫu">
    <div className="research-report-intro">
      <div className="research-report-head">
        <span className="research-report-icon"><MapIcon /></span>
        <div>
          <span className="research-eyebrow">Dữ liệu mô phỏng</span>
          <h2>Tìm nhà ở Hà Nội</h2>
        </div>
      </div>
      <p>Cầu Giấy và Đống Đa · Tiền thuê tối đa 5 triệu/tháng</p>
      <div className="research-report-controls">
        <span className="research-status" data-running={run.status === "running"} role="status">
          {statusLabel(run)}{run.status === "stopped" ? "." : ""}
        </span>
        <div>
          <button type="button" className="text-button" onClick={onOpenMap}>Mở bản đồ</button>
          {run.status === "running" && <button type="button" className="text-button" onClick={onStop}>Dừng mô phỏng</button>}
        </div>
      </div>
    </div>
    {run.status === "running" && <div className="research-progress">
      <progress aria-label="Tiến độ mô phỏng tìm phòng" value={run.cursor} max={previewStepCount} />
      <span aria-hidden="true">{run.cursor}/{previewStepCount}</span>
    </div>}
    {run.status !== "running" && <div className="result-reveal">
      {matches.length > 0 && <section className="research-results">
        <div className="research-results-heading"><h3>{run.status === "done" ? "Nhà phù hợp" : "Đã đối chiếu khớp"}</h3><span>{matches.length}</span></div>
        {cards(matches)}
      </section>}
      {uncertain.length > 0 && <section className="research-results">
        <div className="research-results-heading"><h3>Cần xác minh</h3><span>{uncertain.length}</span></div>
        {cards(uncertain)}
      </section>}
      {!matches.length && !uncertain.length && <p className="research-empty">
        {run.status === "stopped" ? "Chưa có tin đã đối chiếu tại thời điểm dừng." : "Chưa thấy tin phù hợp trong phạm vi đã thử."}
      </p>}
    </div>}
  </section>;
}

export function ResearchMapPanel({ run, selectedId, focusRequest, onSelect, onShowInChat, onStop }: {
  run: PreviewRun; selectedId: string | null; focusRequest: { id: string } | null;
  onSelect: (id: string) => void; onShowInChat: (id: string) => void; onStop: () => void;
}) {
  const selected = run.candidates.find(candidate => candidate.id === selectedId);
  const mapCandidates = run.candidates.filter(candidate => candidate.position && candidate.status !== "excluded");
  const count = (status: Candidate["status"]) => mapCandidates.filter(candidate => candidate.status === status).length;
  return <section className="research-panel">
    <header className="research-panel-heading">
      <div><span className="research-eyebrow">Dữ liệu mô phỏng</span><h2>Bản đồ tìm nhà</h2></div>
      <span>{mapCandidates.length} điểm</span>
    </header>
    <ResearchMap candidates={run.candidates} selectedId={selectedId} focusRequest={focusRequest} onSelect={onSelect} />
    <p className="research-map-note">Mở “Xem đường phố” để xem các ngõ và công trình đã được lập bản đồ.</p>
    <ul className="research-map-legend" aria-label="Chú giải bản đồ">
      <li data-status="checking">{count("checking")} đang xét</li>
      <li data-status="match">{count("match")} khớp</li>
      <li data-status="verify">{count("verify")} cần xác minh</li>
    </ul>
    {run.status === "running" && <button type="button" className="text-button research-stop-map" onClick={onStop}>
      Dừng mô phỏng
    </button>}
    {selected && selected.status !== "excluded" && <article className="research-selection" aria-label="Điểm đang chọn">
      <header><h3>{selected.title}</h3><strong>{rentLabel(selected)}</strong></header>
      <p>{selected.position?.accuracy === "area" ? "Vị trí ước lượng theo khu vực." : selected.area}</p>
      {selected.reason && <p>{selected.reason}</p>}
      {hasChatCard(run, selected) && <button type="button" className="text-button" onClick={() => onShowInChat(selected.id)}>
        Xem trong chat
      </button>}
    </article>}
    <details className="research-activity" open={run.status === "running" ? true : undefined}>
      <summary>Tiến độ tìm kiếm <span>{run.activity.length} mốc</span></summary>
      <ol>
        {run.activity.map((step, index) => <li key={index}
          aria-current={index === run.activity.length - 1 && run.status === "running" ? "step" : undefined}>
          <strong>{step.label}</strong>
          <span>{step.place}</span>
        </li>)}
      </ol>
    </details>
  </section>;
}
