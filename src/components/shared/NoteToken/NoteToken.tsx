import type { KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { useAudioEngine } from "../../../hooks/useAudioEngine";
import { useFireGate } from "../../../hooks/useFireGate";
import { useUIStore } from "../../../stores/useUIStore";
import {
  noteShort,
  noteShortDE,
  notaCromatica,
  octaveAboveTonic,
  tonicChromatic,
} from "../../../utils/noteCalculations";
import { GANANCIA_POR_ROL } from "../../../utils/progresionArmonica";
import type { ChromaticNote } from "../../../types/music";
import styles from "./NoteToken.module.css";

// `data-note` selecciona el `--note-X` de la clase de altura: el sistema tiene 12
// hues, así que B♭, A♯ y C♭♭ comparten `a-sharp`, y C♭ va con `b`.
function dataNoteDe(nota: ChromaticNote): string {
  return nota.toLowerCase().replace("#", "-sharp");
}

export type DiatonicRole = "stable" | "medium" | "mediumTense" | "tense";

interface NoteTokenProps {
  /** Cualquier grafía: C, F#, Bb, y también Cb, E#, Fx o Bbb (reunión 2/12/26, #22). */
  note: string;
  /** When provided, overrides the per-note chromatic color with the diatonic function color. */
  diatonicRole?: DiatonicRole;
  /**
   * Octava en la que suena la nota. Sin este prop, la nota se ancla a la tónica
   * global: suena en la octava que la deja igual o por encima de la tónica
   * (principio "tónica = piso", reunión 9/6/26). Pasar octavas explícitas permite
   * que notas apiladas (p.ej. la fila de tríada en §2.6) suenen ascendentes.
   */
  octave?: number;
}

// Reunión 9/6/26: hacer clic en una nota SOLO la reproduce; ya no cambia la
// tónica global (eso confundía en prosa y tablas). La tónica se cambia únicamente
// desde el selector del sidebar. Se conserva el resaltado de la tónica activa.
export default function NoteToken({
  note,
  diatonicRole,
  octave,
}: NoteTokenProps) {
  const { i18n } = useTranslation();
  const isDe = i18n.language === "de";
  const { playNote } = useAudioEngine();
  // Un tap emite mouseenter + focus + click en el mismo instante: sin la
  // compuerta la nota suena tres veces (y un clic con mouse, dos).
  const fire = useFireGate();
  const tonic = useUIStore((s) => s.tonic);
  const display = isDe ? noteShortDE(note) : noteShort(note);
  const chromatic = notaCromatica(note);
  const dataNote = dataNoteDe(chromatic);
  const isTonic = chromatic === tonicChromatic(tonic);

  const handlePlay = () => {
    if (!fire()) return;
    playNote(note, octave ?? octaveAboveTonic(tonic, note), {
      ganancia: diatonicRole ? GANANCIA_POR_ROL[diatonicRole] : 1,
    });
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLSpanElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      handlePlay();
    }
  };

  return (
    <span
      className={`${styles.token}${isTonic ? ` ${styles.tokenTonic}` : ""}`}
      data-note={dataNote}
      data-diatonic={diatonicRole}
      role="button"
      tabIndex={0}
      aria-label={isDe ? `${display} anhören` : `Escuchar ${display}`}
      onMouseEnter={handlePlay}
      onFocus={handlePlay}
      onClick={handlePlay}
      onKeyDown={handleKeyDown}
    >
      {display}
    </span>
  );
}
