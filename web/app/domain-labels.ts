import type { AnswerSource, DecisionQuestion, DuplicateWarning } from "./contracts";

export const matchGroupLabels: Record<string, string> = {
  MATCHES_LISTING: "Đạt điều kiện bắt buộc",
  NEEDS_VERIFICATION: "Cần xác minh thêm",
  SUGGESTION: "Gợi ý tham khảo",
  EXCLUDED: "Không đạt điều kiện bắt buộc",
  EXPIRED: "Nguồn hết hạn",
};

export const effectiveGroupShortLabels: Record<string, string> = {
  MATCHES_LISTING: "Đạt chuẩn",
  NEEDS_VERIFICATION: "Cần xác minh",
  SUGGESTION: "Gợi ý",
  EXCLUDED: "Không đạt",
  EXPIRED: "Nguồn hết hạn",
};

export const impactLabels: Record<DecisionQuestion["impact"], string> = {
  EXCLUDES_AND_FLIPS_TOP2: "Có thể loại vượt trần & đảo Top 2",
  FLIPS_TOP2: "Có thể đảo Top 2",
  EXCLUDES_CANDIDATE: "Có thể loại khỏi danh sách",
  CLARIFIES_COST: "Làm rõ tổng chi phí",
};

export const answerSourceLabels: Record<AnswerSource, string> = {
  LANDLORD_REPLY: "Chủ nhà trả lời",
  USER_CHECKED: "Tôi đã kiểm tra",
  LISTING_TEXT: "Tin đăng ghi",
};

export const duplicateReasonLabels: Record<DuplicateWarning["reason"], string> = {
  SAME_URL: "trùng đường dẫn",
  SAME_ADDRESS_AND_AREA: "trùng địa chỉ và diện tích gần bằng nhau",
  SOURCE_FLAGGED: "nguồn đánh dấu có thể đăng lại",
  PROBABILISTIC_MATCH: "khớp xác suất cao theo địa chỉ, diện tích & mức giá (Fellegi-Sunter)",
  VISUAL_DUPLICATE_PHOTO: "trùng ảnh phòng đã nén/đóng dấu lại (pHash 64-bit)",
  VISUAL_AND_STRUCTURED_MATCH: "trùng cả ảnh phòng (pHash) và thông số cấu trúc (Fellegi-Sunter)",
};

export const boundsSourceLabels: Record<"EMPIRICAL_BAYES" | "COMPONENT" | "COHORT" | "PROPORTIONAL", string> = {
  EMPIRICAL_BAYES: "Ước lượng Empirical Bayes cùng phân khúc",
  COMPONENT: "Mô hình thành phần EVN 5 bậc & phương tiện",
  COHORT: "Khoảng ước từ nhóm phòng đã lưu",
  PROPORTIONAL: "Khoảng ước theo tỷ lệ giá thuê",
};

export const missingCostItemLabels: Record<string, string> = {
  utilities_vnd: "Điện nước",
  parking_fee_vnd: "Gửi xe",
  deposit_vnd: "Tiền cọc",
  room_fee_vnd: "Phí cố định phòng",
  person_fee_vnd: "Phí theo đầu người",
  rent_vnd: "Tiền thuê",
};

export const parsedFieldLabels: Record<string, string> = {
  title: "Tiêu đề",
  address: "Địa chỉ",
  rent_vnd: "Tiền thuê",
  floor_area_m2: "Diện tích",
  room_fee_vnd: "Phí cố định phòng",
  person_fee_vnd: "Phí theo đầu người",
  property_type: "Loại nhà",
};

export function isHttpUrl(url: string | null | undefined): url is string {
  return Boolean(url && /^https?:\/\//i.test(url));
}

export function formatObservedTime(epochSeconds: number | null | undefined): string {
  if (!epochSeconds) return "Chưa đồng bộ";
  const diffMin = Math.max(0, Math.floor((Date.now() / 1000 - epochSeconds) / 60));
  if (diffMin < 1) return "Vừa cập nhật";
  if (diffMin < 60) return `${diffMin} phút trước`;
  const diffHours = Math.floor(diffMin / 60);
  if (diffHours < 24) return `${diffHours} giờ trước`;
  return new Date(epochSeconds * 1000).toLocaleDateString("vi-VN");
}

export function formatVnd(value: number | null | undefined): string {
  return value == null ? "Chưa rõ" : value.toLocaleString("vi-VN") + " ₫";
}

export function formatSignedVnd(value: number | null | undefined): string {
  if (value == null) return "—";
  return (value >= 0 ? "+" : "") + value.toLocaleString("vi-VN") + " ₫";
}

export function formatCompactVnd(value: number | null | undefined): string {
  if (value == null) return "—";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs === 0) return "0 ₫";
  if (abs >= 1_000_000) {
    const millions = abs / 1_000_000;
    const formatted = Number.isInteger(millions)
      ? String(millions)
      : millions.toFixed(millions >= 10 ? 1 : 2).replace(/0+$/, "").replace(/\.$/, "");
    return `${sign}${formatted.replace(".", ",")} tr`;
  }
  if (abs >= 1_000) {
    const thousands = Math.round(abs / 1_000);
    return `${sign}${thousands}k`;
  }
  return `${sign}${abs.toLocaleString("vi-VN")} ₫`;
}

export function buildLandlordInquiryMessage(offerTitle: string, questions: DecisionQuestion[]): string {
  if (questions.length === 0) return "";
  if (questions.length === 1) {
    return `Chào anh/chị, mình đang quan tâm phòng "${offerTitle}". Cho mình hỏi thêm: ${questions[0].question}`;
  }
  const lines = questions.map((q, idx) => `${idx + 1}. ${q.question}`);
  return `Chào anh/chị, mình đang quan tâm phòng "${offerTitle}". Cho mình hỏi rõ thêm mấy mục này để chốt sớm ạ:\n${lines.join("\n")}`;
}
