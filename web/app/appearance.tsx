import {useEffect, useState, type MouseEvent} from "react";
import {Icon} from "./interface-icon";

const preferenceKey = "homematch-appearance";

export function useAppearance() {
  const [night, setNight] = useState(false);
  useEffect(() => {
    try { setNight(localStorage.getItem(preferenceKey) === "night"); }
    catch { /* Private windows can still change themes for this visit. */ }
  }, []);

  function toggle(event: MouseEvent<HTMLButtonElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const workspace = event.currentTarget.closest<HTMLElement>(".workspace");
    workspace?.style.setProperty("--light-origin", (rect.left + rect.width/2) + "px " + (rect.top + rect.height/2) + "px");
    setNight(!night);
    try { localStorage.setItem(preferenceKey, night ? "day" : "night"); }
    catch { /* Storage is optional. */ }
  }

  const control = <button className="appearance-button icon-button" type="button" aria-label="Chế độ tối"
    title={night ? "Chuyển sang sáng" : "Chuyển sang tối"} aria-pressed={night} onClick={toggle}>
    <Icon name="sun" size={20}/><Icon name="moon" size={20}/>
  </button>;
  return {tone: night ? "night" : "day", control};
}
