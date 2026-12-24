import {memo} from "react";

// Decorative streetscape. Day and night share geometry so changing themes
// changes the light without moving the composer or restarting the scene.
function Balcony({x,y,width}: {x:number; y:number; width:number}) {
  return <g transform={`translate(${x} ${y})`}>
    <path d={`M0 0h${width}v4H0z`} fill="#44315e" />
    <path d={`M2 -12h${width-4}`} stroke="#392955" strokeWidth="2"/>
    {Array.from({length: Math.floor(width/5)}, (_,i) =>
      <path key={i} stroke="#392955" strokeWidth="1.1" d={`M${3+i*5} -12V0`} />)}
  </g>;
}

function WindowPane({x,y,w=24,h=33}: {x:number; y:number; w?:number; h?:number}) {
  return <g transform={`translate(${x} ${y})`}>
    <rect x="-2" y="-2" width={w+4} height={h+4} rx="1" fill="#49376c"/>
    <rect width={w} height={h} fill="var(--glass)"/>
    <path d={`M0 0v${h}L${w*.34} 0ZM${w} 0v${h}L${w*.66} 0Z`} fill="var(--curtain)"/>
    <path d={`M0 8h${w}M${w/2} 0v${h}`} stroke="#463567" strokeWidth="1.75"/>
  </g>;
}

function Tree({x, y, scale=1}: {x:number;y:number;scale?:number}) {
  return <g transform={`translate(${x} ${y}) scale(${scale})`}>
    <path fill="var(--leaf)" d="M0-18c-21 0-35-25-23-47-1-24 21-42 35-29 18 15 7 26 21 42C47-32 23-12 0-18Z"/>
    <path fill="var(--leaf-light)" d="M-23-39C-42-65-15-111 4-97c-16 7 2 23-10 28-12 6-2 18-17 30Z"/>
    <path d="M1 0v-76M1-27l18-22M0-44l-13-15" stroke="#382957" strokeWidth="3" strokeLinecap="round"/>
  </g>;
}

function Flowers({x,y}: {x:number;y:number}) {
  return <g transform={`translate(${x} ${y})`}>
    <path d="M0 0q-3-12 8-9 10-16 19-4 13-3 14 12t-5 18Q30 3 21 0Z" fill="var(--leaf)"/>
    <path d="M2-4q-2-9 8-7 4-10 11-7 9-4 9 4 15-4 11 12-7-1-7 9-4-15-16-10T2-4" fill="#c94c82"/>
    <path d="M7-8h1m5-6h1m9 4h1m5 4h1m5-4h1m-1 8h1" stroke="#ff97ad" strokeWidth="5" strokeLinecap="round"/>
  </g>;
}

export const Neighborhood = memo(function Neighborhood() {
  return <svg className="neighborhood" aria-hidden="true" viewBox="0 0 568 238" fill="none">
    <defs>
      <linearGradient id="evening-sky" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="var(--zenith)"/><stop offset="1" stopColor="var(--horizon)"/>
      </linearGradient>
      <linearGradient id="lamp-light" x1="0" y1="0" x2="0" y2="1">
        <stop stopColor="#ffd179" stopOpacity=".67"/><stop offset="1" stopColor="#ffb261" stopOpacity="0"/>
      </linearGradient>
    </defs>
    <path d="M61 217A224 207 0 0 1 509 217Z" fill="url(#evening-sky)"/>
    <g className="day-orb">
      <circle cx="367" cy="82" r="42" fill="#fff4bf" opacity=".3"/>
      <circle cx="367" cy="82" r="33" fill="#fffbdb"/>
    </g>
    <g className="night-orb" fill="#ffeabd">
      <path d="M367 43a29 29 0 1 0 32 39 33 33 0 0 1-32-39Z"/>
      <path d="M242 32v9m-4-5h8m58 9h8m-4-4v8m99 23h8m-4-4v8M173 70h8m-4-4v8" stroke="#fff6cb" strokeWidth="2" strokeLinecap="round"/>
      <circle cx="286" cy="27" r="1.8"/><circle cx="335" cy="55" r="1.6"/><circle cx="212" cy="61" r="2"/>
    </g>
    <g fill="#fff6ee" className="drifting-clouds">
      <path d="M94 97q3-6 22-7 4-17 22-14 22-27 41-3 19-3 22 15 23 0 28 9Z"/>
      <path d="M331 107q6-11 28-9 19-21 33-9 18-1 22 11l38 7Z"/>
      <path d="M184 61q3-6 13-4 9-12 19-1l23 5Z"/>
    </g>
    <g fill="var(--distant)">
      <path d="M48 217v-69h41v-32h37v31h39v-17h123v-17h38V91h17v48h41v-18h44V96h26v36h29v-13h14v98Z"/>
      <path d="M437 96V77h5v19M331 92V73h3v19"/>
      <path stroke="var(--horizon)" strokeWidth="3" strokeDasharray="3 6" d="M98 123v41m10-41v41m329-58v34m8-34v34m-38-10v30m-10-30v30"/>
    </g>
    <g className="swifts" stroke="var(--roof)" strokeWidth="2.3" strokeLinecap="round">
      <path d="M250 56q6-2 10 4 2-8 10-9m7 13q5 0 7 3 2-6 8-6m-12-18q4 0 6 4 2-5 8-5"/>
    </g>
    <Tree x={459} y={218} scale={1.16}/><Tree x={112} y={218} scale={1.07}/>
    <path d="M100 218v-80h68v80m211 0v-79h59v79" fill="var(--wall-cool)"/>
    <path d="M96 137h70m215 0h61" stroke="var(--roof)" strokeWidth="7"/>
    <WindowPane x={113} y={154} w={26} h={28}/><WindowPane x={404} y={148} w={20} h={32}/>
    <Balcony x={104} y={183} width={45}/><Balcony x={390} y={181} width={45}/>
    <path d="M144 218V98h76v120Z" fill="var(--wall-warm)"/>
    <path d="M145 98h75v14l-75-5Z" fill="#532e6a" opacity=".26"/>
    <path d="M135 99l18-18h63l14 18Z" fill="var(--roof)"/>
    <path d="M136 99h93m-86-6h80" stroke="#413165" strokeWidth="3"/>
    <WindowPane x={158} y={115} w={17}/><WindowPane x={186} y={115} w={17}/>
    <Balcony x={141} y={149} width={76}/><Flowers x={139} y={144}/>
    <WindowPane x={153} y={178} w={51} h={39}/>
    <path d="M141 156h73v4l8 15h-88Z" fill="#fc9969"/>
    <path d="M151 156h10l-3 19h-13Zm22 0h10v19h-12Zm22 0h10l6 19h-13Z" fill="#fff0c4"/>
    <path d="M135 175h86" stroke="#934164" strokeWidth="4"/>
    <path d="M309 218V113h85v105Z" fill="var(--wall-warm)"/>
    <path d="M310 117h84v10l-84-6Z" fill="#703e69" opacity=".22"/>
    <path d="M302 113h98l-12-14h-72Z" fill="var(--roof)"/>
    <path d="M305 114h93m-85-7h81" stroke="#443260" strokeWidth="3"/>
    <WindowPane x={326} y={129} w={47} h={27}/><Balcony x={310} y={157} width={84}/><Flowers x={356} y={153}/>
    <path d="M329 217v-33a20 20 0 0 1 40 0v33" fill="#3b315a"/>
    <path d="M334 217v-32a15 15 0 0 1 30 0v32" fill="var(--glass)"/>
    <path d="M349 170v47m-16-31h32" stroke="#39295c" strokeWidth="3"/>
    <path d="M209 218V94l54-32 53 32v124Z" fill="var(--wall-main)"/>
    <path d="M210 98l53-32 53 32v16l-53-37-53 35Z" fill="#553460" opacity=".18"/>
    <path d="M226 79V56h12v21" fill="var(--roof)"/>
    <path d="M199 99l64-43 64 43-5 8-59-39-59 39Z" fill="var(--roof)"/>
    <path d="M199 99l64-43 64 43" stroke="#6649ac" strokeWidth="4" strokeLinejoin="round"/>
    <circle cx="263" cy="90" r="8" fill="var(--glass)" stroke="#534076" strokeWidth="3"/>
    <WindowPane x={229} y={108} w={26} h={40}/><WindowPane x={272} y={108} w={26} h={40}/>
    <Balcony x={214} y={149} width={98}/><Flowers x={216} y={145}/>
    <WindowPane x={228} y={166} w={28} h={32}/>
    <path d="M269 218v-43a16 16 0 0 1 32 0v43Z" fill="#423166"/>
    <path d="M274 183v-8a11 11 0 0 1 22 0v8Z" fill="var(--glass)"/>
    <circle cx="275" cy="197" r="2" fill="#ffd79c"/>
    <g stroke="#413359" strokeWidth="1.4">
      <path d="M44 85q48 56 109 16M45 91q59 63 108 10m242 14q62 40 121-20m-121 20q58 56 121-14"/>
      <path d="M60 89v129m437-116v116M48 97h27m409 12h25" strokeWidth="4"/>
    </g>
    <Tree x={65} y={218} scale={.84}/><Tree x={494} y={218} scale={.83}/>
    <path d="M22 218q-3-25 23-21 5-18 26-10 10-20 27-8 10 4 9 16 35-16 34 23Zm348 0q5-18 21-14 1-22 19-19 26-8 31 18 12-9 24-1 35-20 55-6 22-3 25 22Z" fill="var(--leaf)"/>
    <path d="M50 218q22-21 36-6 19-16 25 6m291 0q11-18 22-12 14-18 29 12m21 0q9-15 21-9 6-18 28 9" fill="var(--leaf-light)"/>
    <g stroke="#42305e" strokeWidth="2.5" strokeLinecap="round">
      <path d="M13 219h542M102 226h76m40 4h81m45-4h89m17 0h14"/>
      <path d="M126 218v-65m-7 1 7-9 7 9Z" fill="#493565"/>
      <path d="M120 154h12l-2 10h-8Z" fill="var(--glass)"/>
      <circle cx="168" cy="209" r="9"/><circle cx="197" cy="209" r="9"/>
      <path d="M168 209l9-13h14l-8 13h-15m15 0-9-17m-4 0h7m20 17-7-20h7"/>
    </g>
    <path className="night-orb" d="M121 164h10l23 54H98Z" fill="url(#lamp-light)"/>
  </svg>;
});
