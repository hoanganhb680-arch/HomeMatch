export function Mark() {
  return <span className="mark" aria-hidden="true"><Icon name="house" size={21} /></span>;
}

const strokes = {
  landscape: "M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1ZM3 17l5-5 4 4 4-6 5 7M10 9a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  sun: "M21 12h1M2 12h1m9-10v1m0 18v1M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
  moon: "M20.8 13.6A9 9 0 0 1 10.4 3.2a9 9 0 1 0 10.4 10.4ZM17 3v5m-2.5-2.5h5",
  check: "m4 12 5 5L20 6",
  copy: "M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2ZM4 16q-1 0-1-2V5q0-2 2-2h9q2 0 2 2",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5",
  chat: "M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-8l-5 3v-3.2A3 3 0 0 1 3 15V7a3 3 0 0 1 3-3Z",
  memory: "M12 5C9 1 5 3 5 7c-4 1-4 8 0 9 0 5 5 7 7 3 2 4 7 2 7-3 4-1 4-8 0-9 0-4-4-6-7-2Zm0 0v14m-7-3q0-4 3-4m11-5q0 4-3 4",
  create: "M11 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6m1-9a2 2 0 0 0-3 0l-7 7-1 4 4-1 7-7a2 2 0 0 0 0-3Z",
  settings: "M3 7h5m4 0h9M3 17h9m4 0h5M8 4v6m8 4v6",
  map: "m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3Zm6-3v15M15 6v15",
  pin: "M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Zm-5 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  wallet: "M20 9V7H5a2 2 0 1 1 0-4h12v4M3 5v13q0 2 2 2h15v-5m1 0h-5a2.5 2.5 0 1 1 0-5h5Z",
  house: "M2 11 12 3l10 8m-17-2v12h5v-7h4v7h5V9",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  send: "M12 20V4m-7 7 7-7 7 7",
  compare: "M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 10h18M12 4v16",
  list: "M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5",
  exit: "M10 4H5a2 2 0 0 0-2 2v12q0 2 2 2h5m-1-8h12l-5-5m5 5-5 5",
  expand: "m6 9 6 6 6-6",
} as const;

export function Icon({name, size = 18}: {name: keyof typeof strokes; size?: number}) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" width={size} height={size}
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    <path d={strokes[name]} />
  </svg>;
}
