export const JOBS = {
  snapshots: { silence: 90 * 60_000, runtime: 15 * 60_000 },
  replication: { silence: 120 * 60_000, runtime: 30 * 60_000 },
  restic: { silence: 30 * 60 * 60_000, runtime: 6 * 60 * 60_000 },
};

export function transition(previous, job, event, now) {
  const policy = JOBS[job];
  const state = previous
    ? { ...previous }
    : {
        job,
        incident: false,
        deadline: now + policy.silence,
        lastSuccess: null,
        lastEvent: "armed",
      };
  let notification = null;
  if (event === "arm") return { state, notification };
  if (event === "start") {
    if (!state.incident) state.deadline = Math.min(state.deadline, now + policy.runtime);
  } else if (event === "success") {
    if (state.incident) notification = "RECOVERED";
    state.incident = false;
    state.deadline = now + policy.silence;
    state.lastSuccess = now;
  } else if (
    event === "fail" ||
    (event === "timeout" && state.deadline !== null && now >= state.deadline)
  ) {
    if (!state.incident) notification = event === "fail" ? "FAILED" : "MISSED";
    state.incident = true;
    state.deadline = null;
  } else {
    return { state, notification };
  }
  state.lastEvent = event;
  state.lastEventAt = now;
  return { state, notification };
}
