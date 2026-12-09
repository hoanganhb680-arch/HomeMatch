export type CandidateStatus = "checking" | "match" | "verify" | "excluded";

export type Candidate = {
  id: string;
  title: string;
  area: string;
  rent: number;
  rentBasis: "unit" | "person";
  position: { lat: number; lng: number; accuracy: "pin" | "area" } | null;
  status: CandidateStatus;
  reason?: string;
};

type ResearchStep = {
  label: string;
  place: string;
  candidate?: Candidate;
  complete?: true;
};

const room: Candidate = {
  id: "yen-hoa", title: "Phòng khép kín Yên Hòa", area: "Yên Hòa, Hà Nội", rent: 4_300_000, rentBasis: "unit",
  position: { lat: 21.025, lng: 105.795, accuracy: "pin" }, status: "checking",
};
const studio: Candidate = {
  id: "lang-ha", title: "Studio Láng Hạ", area: "Láng Hạ, Hà Nội", rent: 4_800_000, rentBasis: "unit",
  position: { lat: 21.018, lng: 105.819, accuracy: "pin" }, status: "checking",
};
const nearPark: Candidate = {
  id: "nghia-do", title: "Phòng gần công viên Nghĩa Đô", area: "Nghĩa Đô, Hà Nội", rent: 3_800_000, rentBasis: "person",
  position: { lat: 21.043, lng: 105.794, accuracy: "area" }, status: "checking",
};
const house: Candidate = {
  id: "nga-tu-so", title: "Nhà riêng Ngã Tư Sở", area: "Ngã Tư Sở, Hà Nội", rent: 6_200_000, rentBasis: "unit",
  position: null, status: "checking",
};

// Synthetic events for an explicitly started fixture preview. None represents a live listing.
const replay: readonly ResearchStep[] = [
  { label: "Mở phạm vi tìm", place: "Cầu Giấy và Đống Đa" },
  { label: "Phát hiện tin, bắt đầu đọc", place: "Yên Hòa", candidate: room },
  { label: "Thêm điểm từ khu vực lân cận", place: "Láng Hạ", candidate: studio },
  { label: "Ghi nhận vị trí gần đúng", place: "Nghĩa Đô", candidate: nearPark },
  { label: "Đối chiếu tiền thuê và loại nhà", place: "Yên Hòa", candidate: {
    ...room, status: "match", reason: "Phòng khép kín, tiền thuê trong mức 5 triệu/tháng.",
  } },
  { label: "Kiểm tra phạm vi chi phí", place: "Nghĩa Đô", candidate: {
    ...nearPark, status: "verify", reason: "Giá ghi theo người. Chưa biết giá cả phòng.",
  } },
  { label: "Đối chiếu tiền thuê và loại nhà", place: "Láng Hạ", candidate: {
    ...studio, status: "match", reason: "Studio, tiền thuê trong mức 5 triệu/tháng.",
  } },
  { label: "Loại tin vượt ngân sách", place: "Ngã Tư Sở", candidate: {
    ...house, status: "excluded", reason: "Mức giá vượt trần 5 triệu/tháng.",
  } },
  { label: "Hoàn tất đối chiếu", place: "Cầu Giấy và Đống Đa", complete: true },
];

export const previewStepCount = replay.length;

const money = new Intl.NumberFormat("vi-VN");
export function rentLabel(candidate: Candidate) {
  return money.format(candidate.rent) + (candidate.rentBasis === "person" ? " ₫/người/tháng" : " ₫/tháng");
}

export const candidateLabels: Record<CandidateStatus, string> = {
  checking: "Đang đối chiếu", match: "Khớp tiêu chí", verify: "Cần xác minh", excluded: "Đã loại",
};

export type PreviewRun = {
  threadId: string;
  cursor: number;
  status: "running" | "done" | "stopped";
  activity: ResearchStep[];
  candidates: Candidate[];
};

export function beginPreview(threadId: string): PreviewRun {
  return { threadId, cursor: 1, status: "running", activity: replay.slice(0, 1), candidates: [] };
}

export function advancePreview(run: PreviewRun | null): PreviewRun | null {
  if (!run || run.status !== "running") return run;
  const step = replay[run.cursor];
  if (!step) return run;
  const candidate = step.candidate;
  const candidates = candidate
    ? run.candidates.some(item => item.id === candidate.id)
      ? run.candidates.map(item => item.id === candidate.id ? candidate : item)
      : [...run.candidates, candidate]
    : run.candidates;
  return {
    ...run,
    cursor: run.cursor + 1,
    status: step.complete ? "done" : "running",
    activity: [...run.activity, step],
    candidates,
  };
}
