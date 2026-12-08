/* A layered shield drawn on a registration grid. The figure is brand artwork. */
import { useId } from 'react'
export function Emblem() {
  const id = useId().replace(/:/g, '')
  const shield = 'M0 -95 L82 -65 L82 -5 C82 48 50 86 0 112 C-50 86 -82 48 -82 -5 L-82 -65 Z'
  return (
    <svg className="emblem" viewBox="0 0 480 330" aria-hidden="true">
      <defs>
        <pattern id={id + 'g'} width="26" height="26" patternUnits="userSpaceOnUse">
          <path d="M26 0H0V26" fill="none" stroke="#38445a" strokeWidth=".7" />
        </pattern>
        <pattern id={id + 'h'} width="5" height="5" patternUnits="userSpaceOnUse">
          <path d="M0 5L5 0" fill="none" stroke="#ff8b7e" opacity=".2" strokeWidth=".6" />
        </pattern>
        <linearGradient id={id + 'f'} x2=".85" y2="1" gradientUnits="objectBoundingBox">
          <stop stopColor="#35435d" />
          <stop offset=".55" stopColor="#25334d" />
          <stop offset="1" stopColor="#142139" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="478" height="328" fill={'url(#' + id + 'g)'} />
      <g fill="none" stroke="#48566a">
        <path d="M20 156H451M242 14V310" strokeDasharray="2 8" />
        <ellipse cx="243" cy="240" rx="120" ry="40" strokeDasharray="3 7" />
        <path d="M53 65h42l45 30m195 95 31 23h66M82 254h56l40-31" />
      </g>
      <g transform="translate(235 151) matrix(1 -.16 .38 .88 0 0)" strokeLinejoin="round">
        {[38, 31, 24, 17, 10].map((y, i) => (
          <path
            key={y}
            d={shield}
            transform={'translate(0 ' + y + ')'}
            fill={i % 2 ? '#25334d' : '#2f3b53'}
            stroke={i === 2 ? '#ff8b7e' : '#82706e'}
            strokeWidth="1.5"
          />
        ))}
        <path d={shield} fill={'url(#' + id + 'f)'} stroke="#ffb6a8" strokeWidth="2.7" />
        <path d={shield} transform="scale(.89)" fill={'url(#' + id + 'h)'} stroke="#bd756c" />
        <path
          d="M0 -52 37 -39 12 -28 -14 -37 -29 -31 21 -12 21 4 -23 27 -38 16 -3 -2 -46 -19 -46 -36Z"
          transform="translate(4 10)"
          fill="#ffb6a8"
        />
      </g>
      <g fill="#ff8b7e">
        <circle cx="52" cy="65" r="3" />
        <circle cx="432" cy="213" r="3" />
        <circle cx="82" cy="254" r="2.5" />
      </g>
      <g fill="none" stroke="#a39894" strokeWidth="1">
        <path d="M12 23V12h12m432 0h12v11M12 306v11h12m432 0h12v-11" />
      </g>
    </svg>
  )
}
