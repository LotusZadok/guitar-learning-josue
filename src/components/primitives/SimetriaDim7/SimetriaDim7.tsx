import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useAudioEngine, stopAllNotes } from '../../../hooks/useAudioEngine';
import { ALL, NOTE_COLORS } from '../../../data/notes';
import { useUIStore } from '../../../stores/useUIStore';
import { dim7DesdeNota, formatChordSymbol, formatNote, FAMILIAS_DIM7, tonicChromatic, type MiembroDim7 } from '../../../utils/noteCalculations';
import type { ChromaticNote } from '../../../types/music';
import PlaybackButton from '../../shared/PlaybackButton/PlaybackButton';
import styles from './SimetriaDim7.module.css';

// 3.2 · La simetría del dim7 sobre el círculo cromático. Cada dim7 es un
// cuadrado inscrito (4 notas cada 3 semitonos), así que solo existen tres: el
// mismo cuadrado rotado un semitono. Reemplaza las tres líneas de texto
// (C° = E♭° = G♭° = A° …) por el diagrama que las hace audibles.
const CX = 200, CY = 200, R = 140, NODE_R = 24;
const NOTE_DURATION = 1.4;
const ARPEGGIO_GAP_MS = 250;
const OCTAVE = 4; // identidad absoluta: la familia no depende de la tónica activa

// Las familias (grafía del método + enarmonía de cada nota alterada) viven en
// utils: FAMILIAS_DIM7.
const FAMILIES = FAMILIAS_DIM7;

const conEnarmonia = (m: MiembroDim7) => (m.enarmonia ? `${m.grafia}°/${m.enarmonia}°` : `${m.grafia}°`);

// Grafía neutra de los nodos que no son miembros de la familia activa (misma
// convención que el círculo de §2.8).
const IDLE_LABELS: Partial<Record<ChromaticNote, string>> = {
  'C#': 'C♯', 'D#': 'E♭', 'F#': 'F♯', 'G#': 'A♭', 'A#': 'B♭',
};

function nodePos(idx: number) {
  const rad = (idx * 30 - 90) * (Math.PI / 180);
  return { x: CX + R * Math.cos(rad), y: CY + R * Math.sin(rad) };
}
const NODES = ALL.map((note, i) => ({ note, ...nodePos(i) }));

// Cada familia es un cuadrado: sus 4 notas están cada 3 semitonos, así que la
// familia de una nota es su índice cromático módulo 3.
const familyOf = (note: ChromaticNote) => ALL.indexOf(note) % 3;
const squarePath = (family: number) =>
  FAMILIES[family].miembros
    .map((m, i) => `${i === 0 ? 'M' : 'L'} ${nodePos(ALL.indexOf(m.note)).x} ${nodePos(ALL.indexOf(m.note)).y}`)
    .join(' ') + ' Z';

export default function SimetriaDim7() {
  const { i18n } = useTranslation();
  const isDe = i18n.language === 'de';
  const { playNote } = useAudioEngine();
  const tonicChrom = tonicChromatic(useUIStore((s) => s.tonic));
  const [active, setActive] = useState(() => familyOf(tonicChrom));
  // Reunión 2/12/26 (#16): la nota desde la que suena el acorde (la más grave).
  const [inicio, setInicio] = useState<ChromaticNote>(tonicChrom);
  const [playing, setPlaying] = useState<'bloque' | 'arpegio' | null>(null);
  const [sonando, setSonando] = useState<ChromaticNote[]>([]);
  const timers = useRef<number[]>([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  // Las tres familias son absolutas (el dim7 es simétrico: existen tres y no
  // dependen de la tonalidad), así que la tónica global no re-ancla el círculo.
  // Lo que sí hace es elegir de qué familia se habla: la tónica activa pertenece
  // a exactamente una. Un clic posterior manda hasta el próximo cambio de tónica.
  //
  // Ajuste en render (patrón documentado de React para "resetear estado cuando
  // cambia un prop") en vez de un efecto: el efecto pintaba un frame con la
  // familia vieja antes de corregirse.
  const [prevTonic, setPrevTonic] = useState(tonicChrom);
  if (prevTonic !== tonicChrom) {
    setPrevTonic(tonicChrom);
    setActive(familyOf(tonicChrom));
    setInicio(tonicChrom);
  }

  const elegirFamilia = (i: number) => {
    setActive(i);
    setInicio(FAMILIES[i].miembros[0].note);
  };

  const family = FAMILIES[active];
  const miembroDe = useCallback(
    (note: ChromaticNote) => family.miembros.find((m) => m.note === note),
    [family],
  );
  const labelOf = useCallback(
    (note: ChromaticNote) => formatNote(miembroDe(note)?.grafia ?? IDLE_LABELS[note] ?? note, i18n.language),
    [miembroDe, i18n.language],
  );

  const scrub = useCallback(
    (note: ChromaticNote) => playNote(note, OCTAVE, { duracion: NOTE_DURATION }),
    [playNote],
  );

  const play = useCallback(
    (mode: 'bloque' | 'arpegio') => {
      if (playing) return;
      timers.current.forEach(clearTimeout);
      timers.current = [];
      stopAllNotes();
      setPlaying(mode);
      const gap = mode === 'arpegio' ? ARPEGGIO_GAP_MS : 0;
      // Reunión 19/10/26: la nota que suena lleva el contorno dorado de los
      // constructores; en arpegio de a una, en bloque las cuatro.
      const notas = dim7DesdeNota(active, inicio);
      if (mode === 'bloque') setSonando(notas.map((n) => n.name));
      notas.forEach((n, i) => {
        timers.current.push(
          window.setTimeout(() => {
            playNote(n.name, n.octave, { duracion: NOTE_DURATION });
            if (mode === 'arpegio') setSonando([n.name]);
          }, i * gap),
        );
      });
      timers.current.push(
        window.setTimeout(
          () => {
            setPlaying(null);
            setSonando([]);
          },
          notas.length * gap + NOTE_DURATION * 1000,
        ),
      );
    },
    [active, inicio, playNote, playing],
  );

  return (
    <div className={styles.wrap}>
      <div className={styles.selector} role="group" aria-label={isDe ? 'Verminderte Familie' : 'Familia disminuida'}>
        {FAMILIES.map((f, i) => (
          <button
            key={f.simbolo}
            type="button"
            className={i === active ? styles.chipActive : styles.chip}
            aria-pressed={i === active}
            aria-label={`${isDe ? 'Familie' : 'Familia'} ${i + 1}: ${f.simbolo}${f.simboloEnarmonico ? `/${f.simboloEnarmonico}` : ''}`}
            onClick={() => elegirFamilia(i)}
          >
            {/* Reunión 2/12/26 (#16): "sólo pongámosle número… el uno, el dos y el tres". */}
            {i + 1}
          </button>
        ))}
      </div>

      <svg
        className={styles.svg}
        viewBox="0 0 400 400"
        role="group"
        aria-label={isDe
          ? `Chromatischer Kreis: der verminderte Septakkord ${family.simbolo} als eingeschriebenes Quadrat`
          : `Círculo cromático: el acorde disminuido ${family.simbolo} como cuadrado inscrito`}
      >
        {/* Las otras dos familias quedan de fondo: el mismo cuadrado, rotado. */}
        {FAMILIES.map((_, i) =>
          i === active ? null : (
            <path key={i} d={squarePath(i)} className={styles.squareIdle} />
          ),
        )}
        <path d={squarePath(active)} className={styles.square} />

        {NODES.map(({ note, x, y }) => {
          const member = familyOf(note) === active;
          const enarmonia = member ? miembroDe(note)?.enarmonia : undefined;
          const suena = sonando.includes(note);
          // Reunión 2/12/26 (#16): "si estamos en el uno, se podrían bloquear estas
          // notas de en medio para que no suenen cuando pasemos". La familia se
          // cambia solo con los botones 1, 2 y 3; el aviso dice con cuál.
          if (!member) {
            const aviso = isDe
              ? `${labelOf(note)}: gehört zu Familie ${familyOf(note) + 1}, wähle oben die ${familyOf(note) + 1}`
              : `${labelOf(note)}: es de la familia ${familyOf(note) + 1}, elija el ${familyOf(note) + 1} arriba`;
            return (
              <g key={note} className={styles.nodeBloqueado} role="img" aria-label={aviso}>
                <title>{aviso}</title>
                <circle cx={x} cy={y} r={NODE_R} fill="var(--surface)" stroke="var(--rule)" strokeWidth={1} />
                <text x={x} y={y} className={styles.noteText} fill="var(--muted)">
                  {labelOf(note)}
                </text>
              </g>
            );
          }
          return (
            <g
              key={note}
              className={suena ? `${styles.node} ${styles.nodeSonando}` : styles.node}
              style={{ transformOrigin: `${x}px ${y}px` }}
              tabIndex={0}
              role="button"
              aria-label={isDe
                ? `${labelOf(note)}${enarmonia ? `/${enarmonia}` : ''} (Teil von ${family.simbolo}): Ton abspielen`
                : `${labelOf(note)}${enarmonia ? `/${enarmonia}` : ''} (parte de ${family.simbolo}): reproducir nota`}
              onMouseEnter={() => scrub(note)}
              onClick={() => scrub(note)}
              onKeyDown={(e: KeyboardEvent<SVGGElement>) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  scrub(note);
                }
              }}
            >
              {suena && (
                <circle cx={x} cy={y} r={NODE_R + 6} fill="none" stroke="var(--amber)" strokeWidth={3} />
              )}
              <circle
                cx={x}
                cy={y}
                r={NODE_R}
                fill={NOTE_COLORS[note]}
                stroke="var(--paper)"
                strokeWidth={2.5}
              />
              <text
                x={x}
                y={enarmonia ? y - 5 : y}
                className={styles.noteText}
                fill="#fff"
              >
                {labelOf(note)}
              </text>
              {/* Enarmonía de la nota alterada, más chica debajo de la grafía del método. */}
              {enarmonia && (
                <text x={x} y={y + 8} className={styles.noteTextEnarmonia} fill="#fff">
                  {formatNote(enarmonia, i18n.language)}
                </text>
              )}
              {note === inicio && (
                <text x={x} y={y + NODE_R + 13} className={styles.tonicMark}>
                  T
                </text>
              )}
            </g>
          );
        })}
      </svg>

      {/* Reunión 2/12/26 (#16): los cuatro nombres son las cuatro caras del mismo
          acorde y eligen desde qué nota suena (esa queda como la más grave). */}
      <div className={styles.readout} role="group" aria-label={isDe ? 'Akkord ab diesem Ton' : 'Acorde desde esta nota'}>
        {family.miembros.map((m, i) => (
          <span key={m.note} className={styles.cara}>
            {i > 0 && <span aria-hidden="true">=</span>}
            <button
              type="button"
              className={m.note === inicio ? styles.chipActive : styles.chip}
              aria-pressed={m.note === inicio}
              onClick={() => setInicio(m.note)}
            >
              {conEnarmonia(m).split('/').map((c) => formatChordSymbol(c, i18n.language)).join('/')}
            </button>
          </span>
        ))}
      </div>

      <div className={styles.audioRow}>
        <PlaybackButton mode="bloque" onClick={() => play('bloque')} playing={playing === 'bloque'} disabled={playing != null} />
        <PlaybackButton mode="arpegio" onClick={() => play('arpegio')} playing={playing === 'arpegio'} disabled={playing != null} />
      </div>
    </div>
  );
}
