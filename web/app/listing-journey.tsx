"use client";

import { offerKey, travelModes as modes } from "./contracts";
import dynamic from "next/dynamic";
import {useCallback, useMemo, useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {AquaDialog} from "./aqua-dialog";
import {api, ApiError, type MapJourney, type MapPlace, type MapPoint, type RentalLead} from "./contracts";
import type {PinRole} from "./journey-map";

export const JourneyMap = dynamic(() => import("./journey-map"), {ssr: false,
  loading: () => <div className="research-map-skeleton">Đang mở bản đồ…</div>});
const kinds: Record<string, string> = {street: "Đoạn đường", house: "Địa điểm", city: "Thành phố",
  district: "Khu vực", locality: "Khu vực", published: "Ghim gần đúng từ tin", pin: "Ghim bạn đặt"};
const point = ({lat, lon}: MapPoint) => ({lat, lon});

function PlacePicker({account, label, initial, selected, onSelect, onPin, picking}: {
  account: string; label: string; initial: string; selected: MapPlace | null;
  onSelect: (p: MapPlace | null) => void; onPin: () => void; picking: boolean;
}) {
  const [text, setText] = useState(initial);
  const [submitted, setSubmitted] = useState("");
  const results = useQuery({queryKey: ["map-places", account, submitted],
    queryFn: ({signal}) => api<MapPlace[]>("/research/map/places", {expectedAccount: account,
      method: "POST", body: JSON.stringify({query: submitted}), signal}),
    enabled: !!submitted && !selected, retry: false, staleTime: 300000, refetchOnWindowFocus: false});
  return <fieldset className="journey-place"><legend>{label}</legend>
    {selected ? <div className="journey-selected"><span><strong>{selected.label}</strong>
      <small>{kinds[selected.kind] ?? "Địa danh"}</small></span>
      <button type="button" className="text-button" onClick={() => {setSubmitted(""); onSelect(null);}}>Đổi</button></div>
    : <><div className="journey-input">
      <input aria-label={label} value={text} maxLength={320} placeholder="Nhập địa chỉ hoặc tên địa điểm"
        onChange={e => {setText(e.target.value); setSubmitted("");}} onKeyDown={e => {
          if (e.key === "Enter") {e.preventDefault(); if (text.trim().length >= 2) setSubmitted(text.trim());}
        }}/>
      <button type="button" className="button" disabled={text.trim().length < 2 || results.isFetching}
        onClick={() => {if (submitted === text.trim()) void results.refetch(); else setSubmitted(text.trim());}}>Tra địa chỉ</button>
    </div>
    {submitted && <div aria-live="polite">
      {results.isFetching ? "Đang tra địa chỉ…" : results.isError ? (results.error instanceof ApiError ? results.error.payload.detail : null) || "Chưa tra được địa chỉ." :
        results.data?.length === 0 ? "Chưa thấy địa chỉ. Thử tên đường ngắn hơn hoặc đặt ghim." : null}
      {results.isSuccess && !results.isFetching && !!results.data.length && <ul className="journey-options">{results.data.map((p, index) =>
        <li key={index}><button type="button" onClick={() => onSelect(p)}>{p.label} <small>{kinds[p.kind] ?? "Địa danh"}
          {results.data.some((other, i) => i !== index && other.label === p.label) && ` · ${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}`}</small></button></li>)}</ul>}
    </div>}
    <button type="button" className="text-button" aria-pressed={picking} onClick={onPin}>
      {picking ? "Hủy đặt ghim" : "Đặt ghim trên bản đồ"}</button></>}
  </fieldset>;
}

type PlannerProps = {matrix?: boolean; account: string; lead: RentalLead; leads: RentalLead[]; target?: string; initialMode?: string};

function JourneyPlanner({account, lead: initial, leads, target, initialMode, matrix}: PlannerProps) {
  const [buffer, setBuffer] = useState("");
  const minutes = Number(buffer);
  const padding = buffer !== "" && Number.isSafeInteger(minutes) && minutes >= 0 ? minutes : null;
  const [selectedOffer, setSelectedOffer] = useState(offerKey(initial));
  const lead = leads.find(item => offerKey(item) === selectedOffer) ?? initial;
  const [origins, setOrigins] = useState<Record<string, MapPlace | null>>(() => Object.fromEntries(
    leads.map(item => [offerKey(item), item.published_point ? {...item.published_point, kind: "published", label: item.street_address || item.title} : null])));
  const origin = origins[offerKey(lead)] ?? null;
  const pins = useMemo(() => leads.flatMap((item, index) => {
    const place = origins[offerKey(item)];
    return place ? [{url: offerKey(item), rank: index + 1, title: item.street_address || item.title, point: place}] : [];
  }), [leads, origins]);
  const [destination, setDestination] = useState<MapPlace | null>(null);
  const modeGap = lead.criteria_gaps?.find(c => c.field === "commute.mode")?.value;
  const preferredMode = initialMode ?? (Array.isArray(modeGap) && modeGap.length === 1 ? modeGap[0] : null);
  const [mode, setMode] = useState<keyof typeof modes | "">(typeof preferredMode === "string" && Object.hasOwn(modes, preferredMode)
    ? preferredMode as keyof typeof modes : "");
  const maxMinutes = lead.criteria_gaps?.find(c => c.field === "commute.max")?.value;
  const [picking, setPicking] = useState<PinRole | null>(null);
  const [pinError, setPinError] = useState("");
  const routeOrigins = pins.map(pin => point(pin.point));
  const comparison = useQuery({
    queryKey: ["local-matrix", account, routeOrigins, destination?.lat, destination?.lon, mode],
    enabled: !!matrix && routeOrigins.length > 1 && !!destination && !!mode,
    retry: false, staleTime: 300000, refetchOnWindowFocus: false,
    queryFn: ({signal}) => api<({km:number;seconds:number}|null)[]>("/research/map/matrix",
      {method:"POST",expectedAccount:account,signal,body:JSON.stringify({
        origins:routeOrigins, destination:point(destination!), mode
      })}),
  });
  const route = useQuery({queryKey: ["map-route", account, origin?.lat, origin?.lon, destination?.lat, destination?.lon, mode],
    enabled: !!origin && !!destination && !!mode, retry: false, staleTime: 300000, refetchOnWindowFocus: false,
    queryFn: ({signal}) => api<MapJourney>("/research/map/route", {method: "POST", expectedAccount: account, signal,
      body: JSON.stringify({origin: point(origin!), destination: point(destination!), mode})})});
  function select(role: PinRole, p: MapPlace | null) {
    if (role === "origin") setOrigins(prev => ({...prev, [offerKey(lead)]: p}));
    else setDestination(p);
    setPinError(""); setPicking(null);
  }
  const switchListing = useCallback((url: string) => {
    setSelectedOffer(url); setPicking(null); setPinError("");
  }, []);
  const estimate = route.isSuccess ? route.data : undefined;
  const adjusted = estimate && padding != null ? Math.ceil(estimate.seconds/60) + padding : null;
  return <div className="journey-planner">
    {leads.length > 1 && <label className="journey-listing">So đường đi từ các tin <select value={offerKey(lead)}
      onChange={e => switchListing(e.target.value)}>
      {leads.map((item, i) => <option key={offerKey(item)} value={offerKey(item)}>{i + 1}. {item.street_address || item.title}</option>)}
    </select></label>}
    <p className="journey-address"><strong>{lead.street_address || "Tin chưa ghi địa chỉ cụ thể"}</strong>
      <small>Địa chỉ theo tin · {lead.source}</small></p>
    <JourneyMap origin={origin} destination={destination} journey={estimate} picking={picking}
      pins={pins} selectedUrl={offerKey(lead)} onSelect={switchListing} onPick={p => {
      if (!picking) return;
      if (p.lat < -90 || p.lat > 90 || !Number.isFinite(p.lon)) {
        setPinError("Tọa độ nằm ngoài bản đồ."); return;
      }
      p = {...p, lon: ((p.lon + 180) % 360 + 360) % 360 - 180 };
      select(picking, {...p, label: p.lat.toFixed(5) + ", " + p.lon.toFixed(5), kind: "pin"});
    }}/>
    {picking && <p role="status">Chạm vào bản đồ để đặt {picking === "origin" ? "điểm đi" : "điểm đến"}.</p>}
    {matrix && comparison.isSuccess && <div className="map-offers" aria-label="So thời gian tới cùng điểm đến">
      {pins.map((pin,i) => {
        const time=comparison.data[i]?.seconds;
        return <button key={pin.url} type="button" aria-pressed={pin.url===offerKey(lead)}
          onClick={()=>switchListing(pin.url)}>Tin {pin.rank} · {time == null ? "Chưa có tuyến" : Math.ceil(time/60)+" phút"}</button>;
      })}
      <small>Tham khảo theo ghim, chưa tính ùn tắc.</small>
    </div>}
    {matrix && comparison.isError && <small>Chưa so được nhiều tuyến. Vẫn có thể xem từng tin.</small>}
    {pinError && <p role="alert">{pinError}</p>}
    <div aria-live="polite">{estimate ? <div className="journey-estimate">
      <strong>{estimate.km < 1 ? `${Math.round(estimate.km * 1000)} m` :
        `${estimate.km.toLocaleString("vi-VN", {maximumFractionDigits: 2})} km`} · {estimate.seconds > 0 && estimate.seconds < 60
        ? "dưới 1 phút" : `khoảng ${Math.ceil(estimate.seconds / 60)} phút`}</strong>
      <small>{mode && modes[mode]} · ước tính theo mạng đường OpenStreetMap. Chưa tính giao thông theo giờ khởi hành.</small>
      {origin && destination && mode && <a target="_blank" rel="noreferrer" href={"https://www.google.com/maps/dir/?" + new URLSearchParams({
        api: "1", origin: [origin.lat, origin.lon].join(","), destination: [destination.lat, destination.lon].join(","),
        travelmode: {CAR: "driving", MOTORBIKE: "two-wheeler", WALK: "walking", BICYCLE: "bicycling"}[mode],
      })}>Đối chiếu hai ghim trên Google Maps ↗</a>}
      <label className="journey-mode">Thời gian dự phòng (phút)
        <input type="number" inputMode="numeric" min="0" step="1" placeholder="Tự ước lượng" value={buffer} onChange={e=>setBuffer(e.target.value)}/>
      </label>
      {adjusted != null && <output>Theo giả định của bạn · {adjusted} phút gồm dự phòng.
        {typeof maxMinutes === "number" && (adjusted > maxMinutes
          ? " Vượt ngưỡng " + (adjusted-maxMinutes) + " phút." : " Còn " + (maxMinutes-adjusted) + " phút so với ngưỡng.")}
      </output>}
      {typeof maxMinutes === "number" && <small>Ngưỡng trong hồ sơ: {maxMinutes} phút. Ước tính áp dụng giữa hai điểm bạn chọn.</small>}
      {(estimate.origin_offset_m > 0 || estimate.destination_offset_m > 0) && <small>
        Từ ghim tới đường có thể đi · đầu tuyến {estimate.origin_offset_m} m, cuối tuyến {estimate.destination_offset_m} m. Phần này nằm ngoài ước tính.</small>}
      </div> : route.isFetching ? "Đang tính đường đi…" : route.isError ? <p role="alert">
        {(route.error instanceof ApiError && route.error.payload.detail) || "Chưa tính được tuyến đường."} <button
          type="button" className="text-button" onClick={() => void route.refetch()}>Thử lại</button></p> : null}</div>
    {(["origin", "destination"] as const).map(role => <PlacePicker key={role === "origin" ? offerKey(lead) : role} account={account}
      label={role === "origin" ? "Điểm đi" : "Điểm đến"} initial={role === "origin" ? lead.street_address || "" : target || ""}
      selected={role === "origin" ? origin : destination} picking={picking === role}
      onSelect={p => select(role, p)} onPin={() => setPicking(picking === role ? null : role)} />)}
    <label className="journey-mode">Phương tiện <select value={mode} onChange={e => setMode(e.target.value as typeof mode)}>
      <option value="">Chọn phương tiện</option>{Object.entries(modes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
    <small className="subdued">Tra địa chỉ dùng Photon. Valhalla nhận hai tọa độ khi bạn chọn phương tiện. Ghim theo đường hoặc khu vực cần đối chiếu với chủ nhà.</small>
  </div>;
}

export function ListingJourney(props: PlannerProps) {
  const [open, setOpen] = useState(false);
  return <><button className="text-button" type="button" onClick={() => setOpen(true)}>Bản đồ và đường đi</button>
    <AquaDialog open={open} onClose={() => setOpen(false)} title="Bản đồ và đường đi" className="journey-dialog">
      {open && <JourneyPlanner {...props}/>}
    </AquaDialog></>;
}
