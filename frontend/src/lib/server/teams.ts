import type { TeamRow } from '../matrix';

// The diagonal holds each civ's team appearances. Only store one triangle of pairs.
export class TeamCounts {
  private counts: Uint32Array;
  private wins: Uint32Array;
  private seen = new Int32Array(8);
  private sides = new Uint8Array(8);

  constructor(
    private names: string[],
    private bands: number,
    private focus: number | null,
  ) {
    this.counts = new Uint32Array(3 * bands * names.length ** 2);
    this.wins = new Uint32Array(this.counts.length);
  }

  addGame(view: DataView, start: number, size: number, civIndex: number[], band: number) {
    if (size !== 4 && size !== 6 && size !== 8) return;
    const width = this.names.length;
    const base = ((size / 2 - 2) * this.bands + band) * width * width;
    let used = 0;
    seats: for (let i = start; i < start + 4 * size; i += 4) {
      const side = view.getUint8(i + 2);
      if (!side) continue;
      const civ = civIndex[view.getUint16(i)];
      for (let j = 0; j < used; j++) {
        if (this.sides[j] === side && this.seen[j] === civ) continue seats;
      }
      this.seen[used] = civ;
      this.sides[used++] = side;
      const won = view.getUint8(i + 3);
      for (let j = 0; j < used; j++) {
        if (this.sides[j] !== side) continue;
        const other = this.seen[j];
        if (this.focus !== null && other !== civ && civ !== this.focus && other !== this.focus) continue;
        const key = base + Math.min(civ, other) * width + Math.max(civ, other);
        this.counts[key]++;
        this.wins[key] += won;
      }
    }
  }

  rows() {
    const rows: TeamRow[] = [];
    const width = this.names.length;
    this.counts.forEach((teams, key) => {
      if (!teams) return;
      const group = Math.floor(key / (width * width));
      const a = this.names[Math.floor(key / width) % width],
        b = this.names[key % width];
      rows.push({
        name: a < b ? a : b,
        partner: a < b ? b : a,
        size: 2 + Math.floor(group / this.bands),
        bucket: group % this.bands,
        teams,
        wins: this.wins[key],
      });
    });
    return rows;
  }
}
