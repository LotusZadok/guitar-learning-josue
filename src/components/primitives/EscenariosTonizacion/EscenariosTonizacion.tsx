import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useChordPlayer } from '../../../hooks/useChordPlayer';
import { REFERENCE_OCTAVE } from '../../../hooks/useAudioEngine';
import { conducirVoces } from '../../../utils/conduccionVoces';
import { useUIStore } from '../../../stores/useUIStore';
import { formatChordSymbol, tonizacionEscenarios } from '../../../utils/noteCalculations';
import PlaybackButton from '../../shared/PlaybackButton/PlaybackButton';
import styles from './EscenariosTonizacion.module.css';

const NOTE_DURATION = 1.3;
const ARPEGGIO_GAP_MS = 130;

interface Props {
  /** Etiquetas de los dos escenarios; vienen de la sección (i18n). */
  labels: { mayor: string; menor: string };
}

// §3.8 · Los dos escenarios del profesor, lado a lado: el ii-V-I mayor y el
// ii°-V7-i de la relativa menor, todos con séptima (reunión 19/10/26). Grados y
// cifrados salen de la tónica activa vía `tonizacionEscenarios`.
export default function EscenariosTonizacion({ labels }: Props) {
  const lang = useTranslation().i18n.language;
  const tonic = useUIStore((s) => s.tonic);
  const { playChord, at, clear } = useChordPlayer(NOTE_DURATION);
  const escenarios = useMemo(() => tonizacionEscenarios(tonic), [tonic]);
  const [modo, setModo] = useState<'mayor' | 'menor'>('mayor');
  const [playing, setPlaying] = useState<'bloque' | 'arpegio' | null>(null);
  const [activo, setActivo] = useState<number | null>(null);

  const grados = escenarios[modo];
  // Reunión 2/12/26 (#26, #27): el escenario encadenado suena con conducción de
  // voces y el bajo una octava abajo; cada tarjeta suelta sigue en fundamental.
  const conducidos = useMemo(
    () =>
      conducirVoces(grados.map((g) => g.chord.members.map((m) => m.chromatic)), REFERENCE_OCTAVE).map(
        ({ bajo, voces }) => [bajo, ...voces],
      ),
    [grados],
  );

  const playCard = useCallback(
    (idx: number) => {
      if (playing) return;
      clear();
      setActivo(idx);
      playChord(grados[idx].chord.members, ARPEGGIO_GAP_MS);
      at(() => setActivo(null), NOTE_DURATION * 1000);
    },
    [clear, playChord, at, grados, playing],
  );

  const playAll = useCallback(
    (mode: 'bloque' | 'arpegio') => {
      if (playing) return;
      clear();
      setPlaying(mode);
      const gap = mode === 'arpegio' ? ARPEGGIO_GAP_MS : 0;
      // Cada acorde entra cuando el anterior terminó, para que no se mezclen (#51).
      let entrada = 0;
      conducidos.forEach((notas, idx) => {
        at(() => {
          setActivo(idx);
          playChord(notas, gap);
        }, entrada);
        entrada += (notas.length - 1) * gap + NOTE_DURATION * 1000;
      });
      at(() => {
        setPlaying(null);
        setActivo(null);
      }, entrada);
    },
    [clear, at, conducidos, playChord, playing],
  );

  return (
    <div className={styles.wrap}>
      <div className={styles.selector} role="group" aria-label={`${labels.mayor} / ${labels.menor}`}>
        {(['mayor', 'menor'] as const).map((k) => (
          <button
            key={k}
            type="button"
            className={k === modo ? styles.chipActive : styles.chip}
            aria-pressed={k === modo}
            onClick={() => setModo(k)}
            disabled={playing != null}
          >
            {labels[k]}
          </button>
        ))}
      </div>

      <div className={styles.row}>
        {grados.map((g, i) => (
          <button
            key={g.roman}
            type="button"
            className={`${styles.card} ${activo === i ? styles.cardActive : ''}`}
            onClick={() => playCard(i)}
            disabled={playing != null}
            aria-label={formatChordSymbol(g.chord.cifrado, lang)}
          >
            <span className={styles.roman}>{g.roman}</span>
            <span className={styles.cifrado}>{formatChordSymbol(g.chord.cifrado, lang)}</span>
          </button>
        ))}
      </div>

      <div className={styles.audioRow}>
        <PlaybackButton
          mode="bloque"
          onClick={() => playAll('bloque')}
          playing={playing === 'bloque'}
          disabled={playing != null}
        />
        <PlaybackButton
          mode="arpegio"
          onClick={() => playAll('arpegio')}
          playing={playing === 'arpegio'}
          disabled={playing != null}
        />
      </div>
    </div>
  );
}
