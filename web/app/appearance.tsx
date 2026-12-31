import {useEffect, useState, type MouseEvent} from "react";
import {Icon} from "./interface-icon";

const preferenceKey = "homematch-appearance";
const transparencyKey = "homematch-reduced-transparency";

export function useAppearance() {
  const [night, setNight] = useState(false);
  const [reducedTransparency, setReducedTransparency] = useState(false);

  useEffect(() => {
    try {
      setNight(localStorage.getItem(preferenceKey) === "night");
      setReducedTransparency(localStorage.getItem(transparencyKey) === "1");
    } catch { /* Private windows can still change themes for this visit. */ }
  }, []);

  function toggle(event: MouseEvent<HTMLButtonElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const workspace = event.currentTarget.closest<HTMLElement>(".workspace");
    workspace?.style.setProperty("--light-origin", (rect.left + rect.width/2) + "px " + (rect.top + rect.height/2) + "px");
    setNight(!night);
    try { localStorage.setItem(preferenceKey, night ? "day" : "night"); }
    catch { /* Storage is optional. */ }
  }

  function toggleTransparency() {
    const next = !reducedTransparency;
    setReducedTransparency(next);
    try { localStorage.setItem(transparencyKey, next ? "1" : "0"); }
    catch { /* Storage is optional. */ }
  }

  const control = <button className="appearance-button icon-button" type="button" aria-label="Chế độ tối"
    title={night ? "Chuyển sang sáng" : "Chuyển sang tối"} aria-pressed={night} onClick={toggle}>
    <Icon name="sun" size={20}/><Icon name="moon" size={20}/>
  </button>;

  const transparencyControl = <button
    className="transparency-button icon-button"
    type="button"
    aria-label="Giảm độ trong suốt"
    title={reducedTransparency ? "Đang bật nền đặc (nhấn để bật kính mờ nhẹ)" : "Giảm độ trong suốt (tắt hiệu ứng kính mờ)"}
    aria-pressed={reducedTransparency}
    onClick={toggleTransparency}
  >
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.75" aria-hidden="true">
      <rect x="4" y="4" width="16" height="16" rx="4" fill={reducedTransparency ? "currentColor" : "none"} fillOpacity={reducedTransparency ? "0.22" : "0"} />
      <path d="M9 15L15 9" strokeLinecap="round" />
    </svg>
  </button>;

  return {
    tone: night ? "night" : "day",
    reducedTransparency,
    control,
    transparencyControl,
  };
}
