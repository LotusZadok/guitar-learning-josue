import type { ReactNode } from 'react';
import styles from './FilaSemitonos.module.css';

// Reunión 22/11/26 (#21) y 2/12/26 (#18): las notas en una línea con los
// semitonos desde la tónica debajo (+3, +7…). Nació en el paso 2 de §1.7 y el
// profesor la quiere en todos los árboles: "todos los acordes son sumas de
// intervalos".
export interface CeldaSemitonos {
  clave: string;
  contenido: ReactNode;
  semis: number;
}

interface Props {
  celdas: CeldaSemitonos[];
  className?: string;
}

export default function FilaSemitonos({ celdas, className }: Props) {
  return (
    <ol className={className ? `${styles.fila} ${className}` : styles.fila}>
      {celdas.map((c) => (
        <li key={c.clave} className={styles.celda}>
          <span>{c.contenido}</span>
          <span className={styles.semis}>{c.semis > 0 ? `+${c.semis}` : ''}</span>
        </li>
      ))}
    </ol>
  );
}
