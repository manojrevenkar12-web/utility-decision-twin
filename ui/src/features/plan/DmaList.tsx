import type { Dma } from "../../data/types";

const THRESHOLD = 0.45;

/** One line per DMA: state, unexplained night flow, size. Alarm needs two of the last three nights over the level. */
export function DmaList({ dmas }: { dmas: Dma[] }) {
  const sorted = [...dmas].sort((a, b) => Number(b.alarm) - Number(a.alarm) || b.excess_ls - a.excess_ls);
  return (
    <section className="panel" aria-labelledby="dma-h">
      <header>
        <h2 id="dma-h">DMAs</h2>
        <span className="small soft">unexplained night flow</span>
      </header>
      <table className="facts num">
        <tbody>
          {sorted.map((d) => {
            const state = d.alarm ? "alarm" : d.excess_ls > THRESHOLD ? "watch" : "clear";
            return (
              <tr key={d.id}>
                <td><strong className={`st-${state}`}>{d.id}</strong> <span className="soft">{state}</span></td>
                <td className="soft">{d.km.toFixed(1)} km · {d.properties.toLocaleString()} homes</td>
                <td>{d.excess_ls.toFixed(2)} l/s</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
