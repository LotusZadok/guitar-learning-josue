import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useChordPlayer } from '../../../hooks/useChordPlayer';
import { REFERENCE_OCTAVE } from '../../../hooks/useAudioEngine';
import { conducirVoces } from '../../../utils/conduccionVoces';
import { useUIStore } from '../../../stores/useUIStore';
import { formatChordSymbol, secondaryDominants } from '../../../utils/noteCalculations';
import styles from './DominantesSecundarias.module.css';

const NOTE_DURATION = 1.3;
const ARPEGGIO_GAP_MS = 130;

// §3.8 · Las 5 dominantes secundarias (V/x → grado tonizado). Cada tarjeta reproduce
// la dominante y su resolución al grado, mostrando que cualquier grado puede
// tratarse como una tónica temporal. Datos vía Tonal.js (secondaryDominants).
export default function DominantesSecundarias() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const tonic = useUIStore((s) => s.tonic);
  const { playChord, at, clear } = useChordPlayer(NOTE_DURATION);
  const [active, setActive] = useState<number | null>(null);
  const rows = useMemo(() => secondaryDominants(tonic), [tonic]);

  const playRow = useCallback(
    (idx: number) => {
      if (active !== null) return;
      setActive(idx);
      clear();
      // Reunión 2/12/26 (#26, #27): la dominante y su resolución con conducción de
      // voces y el bajo una octava abajo. La resolución entra cuando la dominante
      // terminó, para que no se mezclen (#51).
      const [dom, destino] = conducirVoces(
        [rows[idx].dom.members, rows[idx].target.members].map((ms) => ms.map((m) => m.chromatic)),
        REFERENCE_OCTAVE,
      ).map(({ bajo, voces }) => [bajo, ...voces]);
      const entrada = (dom.length - 1) * ARPEGGIO_GAP_MS + NOTE_DURATION * 1000;
      playChord(dom, ARPEGGIO_GAP_MS);
      playChord(destino, ARPEGGIO_GAP_MS, entrada);
      at(() => setActive(null), entrada + (destino.length - 1) * ARPEGGIO_GAP_MS + NOTE_DURATION * 1000);
    },
    [active, playChord, at, clear, rows],
  );

  return (
    <ul className={styles.list}>
      {rows.map((r, i) => (
        <li key={r.notation}>
          <button
            type="button"
            className={`${styles.row} ${active === i ? styles.rowActive : ''}`}
            onClick={() => playRow(i)}
            disabled={active !== null}
            aria-label={`${t('common.resolves_to', { from: formatChordSymbol(r.dom.cifrado, lang), to: formatChordSymbol(r.target.cifrado, lang) })} (${r.notation})`}
          >
            <span className={styles.target}>{formatChordSymbol(r.target.cifrado, lang)}</span>
            <span className={styles.arrow} aria-hidden="true">↑</span>
            <span className={styles.dom}>{formatChordSymbol(r.dom.cifrado, lang)}</span>
            <span className={styles.notation}>{r.notation}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
