import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Empty } from "../../components/State";
import type { Job, Snapshot } from "../../data/types";
import { motion as m } from "../../theme/tokens";

const KIND: Record<string, string> = { survey: "Acoustic survey", locate: "Locate a reported leak", burst: "Burst response", steptest: "Night step test", repair: "Repair" };
const CREW_DAY_H = 7.5;

export function PlanPanel({ snap, onFocusJob }: { snap: Snapshot; onFocusJob: (pipes: string[]) => void }) {
  const reduce = useReducedMotion();
  const hours = snap.plan.reduce((s, j) => s + j.hours, 0);
  return (
    <section className="panel plan" aria-labelledby="plan-h">
      <header>
        <h2 id="plan-h">Today's crew plan</h2>
        <span className="small soft num">{hours.toFixed(1)} h planned</span>
      </header>
      {snap.plan.length === 0 ? (
        <Empty>No crew work planned today: no DMA is in alarm and no public report is open.</Empty>
      ) : (
        <ol className="jobs">
          <AnimatePresence initial={!reduce}>
            {snap.plan.map((j, i) => (
              <motion.li key={j.ref} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
                transition={{ delay: reduce ? 0 : 0.9 + i * 0.05, duration: m.standard, ease: m.easeOut }}>
                <JobCard job={j} onFocus={() => onFocusJob(j.pipes)} onBlur={() => onFocusJob([])} />
              </motion.li>
            ))}
          </AnimatePresence>
        </ol>
      )}
      <p className="small soft note">
        Chosen by a mixed-integer programme (HiGHS): most expected water saved within crew hours, survey chunks of a DMA taken in risk order.
        Hover or tab to a job to see its pipes on the map.
      </p>
    </section>
  );
}

function JobCard({ job, onFocus, onBlur }: { job: Job; onFocus: () => void; onBlur: () => void }) {
  return (
    <button className="job" onMouseEnter={onFocus} onMouseLeave={onBlur} onFocus={onFocus} onBlur={onBlur}>
      <span className="job-top">
        <strong>{KIND[job.kind] ?? job.kind}</strong>
        <span className="num narrow">{job.ref}</span>
      </span>
      <span className="bar" aria-hidden>
        <span style={{ width: `${Math.min(100, (job.hours / CREW_DAY_H) * 100)}%` }} />
      </span>
      <span className="job-meta small soft num">
        {job.hours.toFixed(1)} h of a {CREW_DAY_H} h crew day · {job.pipes.length} pipes{job.value_m3 > 0 ? ` · worth ${Math.round(job.value_m3).toLocaleString()} m³` : ""}
      </span>
    </button>
  );
}
