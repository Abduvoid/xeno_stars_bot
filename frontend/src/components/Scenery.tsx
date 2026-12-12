/**
 * The winter night behind the whole app: moon, stars, snowy mountains, a pine forest and snowdrifts.
 * One static SVG on a fixed layer: painted once, never animated, no image download.
 */
const PINE = "M0-60 14-36H7l15 21H11l19 24H5v11H-5V9h-25l19-24h-11l15-21h-7Z";

function Pines({ items, fill }: { items: [number, number, number][]; fill: string }) {
  return <g fill={fill}>{items.map(([x, y, s]) => <path key={x} d={PINE} transform={`translate(${x} ${y}) scale(${s})`} />)}</g>;
}

export function Scenery() {
  return (
    <div aria-hidden className="scenery">
      <svg className="absolute inset-x-0 top-0 h-[55%] w-full" viewBox="-200 0 800 420" preserveAspectRatio="xMidYMin slice">
        <defs>
          <radialGradient id="halo"><stop offset="0" stopColor="#dbeeff" stopOpacity=".55" /><stop offset="1" stopColor="#dbeeff" stopOpacity="0" /></radialGradient>
        </defs>
        <path fill="#2dd4bf" opacity=".10" d="M-220 120C-140 60-80 130-20 90C70 20 150 140 240 70S370 40 420 80C480 40 540 120 620 70v60C540 160 480 100 420 140C350 90 310 130 230 150S80 90-20 170C-80 210-150 130-220 180Z" />
        <path fill="#818cf8" opacity=".12" d="M-20 150C60 100 160 200 260 130s120-20 160 10v50c-60-30-90 0-170 30S70 150-20 220Z" />
        <circle cx="318" cy="92" r="70" fill="url(#halo)" />
        <circle cx="318" cy="92" r="24" fill="#eaf6ff" />
        <circle cx="310" cy="86" r="5" fill="#cfe2f3" /><circle cx="326" cy="100" r="3.5" fill="#cfe2f3" />
        <g fill="#fff" opacity=".8">
          {[[24, 40], [70, 96], [118, 30], [163, 74], [212, 22], [252, 118], [372, 40], [40, 170], [140, 140], [384, 160], [96, 220], [300, 190]]
            .map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1.3" />)}
        </g>
      </svg>
      <svg className="absolute inset-x-0 bottom-0 h-[68%] w-full" viewBox="-200 0 800 520" preserveAspectRatio="xMidYMax slice">
        {/* far mountains with snow caps */}
        <path fill="#1c3b66" d="M-220 320-130 190-70 270-20 300 70 150l60 90 70-140 80 130 50-70 110 150 70-100 90 130v190H-220Z" />
        <path fill="#bcdcf5" opacity=".85" d="m70 150 27 40-15-6-10 12-13-9-17 9ZM200 100l34 56-18-9-13 17-15-13-17 12ZM330 160l29 39-17-6-10 11-12-10-14 8Z" />
        {/* nearer ridge */}
        <path fill="#14294a" d="M-220 330C-150 280-90 370-20 340C50 270 100 330 160 300s110-60 260 30c70-50 130 40 200 10v190H-220Z" />
        <Pines fill="#0f2240" items={[[-170, 330, .9], [-120, 340, .65], [-70, 326, .8], [450, 320, .85], [505, 336, .65], [560, 316, .95], [18, 318, .8], [46, 326, .6], [72, 320, .9], [288, 298, .7], [318, 292, 1], [352, 308, .75], [386, 318, .95]]} />
        {/* snow hills */}
        <path fill="#5f8fbd" opacity=".55" d="M-220 400c60-40 130 20 200-15c80-55 150 10 230-15s130-30 210 5s130-20 180 0v155H-220Z" />
        <Pines fill="#0a1a33" items={[[-150, 430, 1.35], [-80, 448, 1], [480, 440, 1.15], [555, 420, 1.55], [4, 420, 1.5], [44, 440, 1.1], [356, 428, 1.25], [398, 412, 1.7]]} />
        <path fill="#9cc4e6" opacity=".7" d="M-220 460c60-30 130 20 200-5c90-45 170 20 260-5s130-10 180 5s130-15 200 0v80H-220Z" />
        <path fill="#e6f4ff" opacity=".9" d="M-220 495c60-20 130 17 200-3c70-30 130 8 210-4s150-30 230 2s130-12 180 4v36H-220Z" />
      </svg>
    </div>
  );
}
