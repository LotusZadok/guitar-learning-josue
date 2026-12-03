export type ProseFragment =
  | { type: 'text'; value: string }
  | { type: 'note'; value: string; octave?: number };

export type ProseSegment = readonly ProseFragment[];
