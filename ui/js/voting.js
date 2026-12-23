// Цепочка голосований дня: чистые функции. Тот же договор, что у spotgen/timeline.py;
// оба проверяются файлом tests/fixtures/voting_cases.json.

export const votesNeeded = (count) => Math.floor(count / 2) + 1;

export function leaders(round) {
  const top = Math.max(0, ...round.map((b) => b.voters.length));
  return round.filter((b) => b.voters.length === top).map((b) => b.target);
}

const sameSeats = (a, b) => a.length === b.length && a.every((seat) => b.includes(seat));
const bySeat = (a, b) => a - b;

export const isCast = (round) => (round ?? []).some((b) => b.voters.length > 0);

export function voteChain(rounds, living, liftVoters = null) {
  const alive = [...living].sort(bySeat).join();
  let tied = [];
  for (let index = 0; index < rounds.length; index += 1) {
    const voters = rounds[index].flatMap((b) => b.voters).sort(bySeat).join();
    if (voters !== alive) return { step: "round", index, tied, out: [], reason: "" };
    const top = leaders(rounds[index]);
    if (top.length === 1) return { step: "done", index, tied, out: top, reason: "leader" };
    if (sameSeats(top, tied)) {
      if (top.length === living.length) return { step: "done", index, tied, out: [], reason: "whole-table" };
      if (liftVoters === null) return { step: "lift", index, tied: top, out: [], reason: "" };
      const passed = liftVoters.length >= votesNeeded(living.length);
      return { step: "done", index, tied: top, out: passed ? top : [], reason: passed ? "lifted" : "stayed" };
    }
    tied = top;
  }
  return { step: "round", index: rounds.length, tied, out: [], reason: "" };
}

// Голос `voter` остаётся только за `target`; null — ни за кого.
export function castVote(round, voter, target) {
  return round.map((ballot) => {
    const voters = ballot.voters.filter((v) => v !== voter);
    return { ...ballot, voters: ballot.target === target ? [...voters, voter].sort(bySeat) : voters };
  });
}

const targetsOf = (round) => round.map((b) => b.target);
const blankRound = (targets) => targets.map((target) => ({ target, voters: [] }));

function viewRound(stored, expected, index) {
  if (stored && sameSeats(targetsOf(stored), expected)) return stored;
  if (index > 0) return blankRound(expected);
  // первый круг подстраивается под выставления: голоса за оставшихся кандидатов сохраняются
  return expected.map((target) => ({ target, voters: stored?.find((b) => b.target === target)?.voters ?? [] }));
}

// Что показывать и отправлять. Хранимые данные не меняются: неподходящий круг лишь не виден.
// `auto` — день сыгран, следующий обязательный круг добавляется пустым.
export function dayView(day, targets, living, auto) {
  const liftVoters = day.liftVoters ?? null;
  const rounds = [];
  let chain = voteChain(rounds, living, liftVoters);
  let expected = targets;
  while (targets.length > 0 && (auto || rounds.length < day.votes.length)) {
    rounds.push(viewRound(day.votes[rounds.length], expected, rounds.length));
    chain = voteChain(rounds, living, liftVoters);
    if (chain.step !== "round" || chain.index < rounds.length) break;
    expected = chain.tied;
  }
  const asked = chain.step === "lift" || chain.reason === "lifted" || chain.reason === "stayed";
  return { rounds, chain, lift: asked ? liftVoters : undefined };
}

// Новый день с заменённым кругом `index`.
export function writeRound(day, view, index, round) {
  const stored = day.votes[index];
  const otherTie = index > 0 && stored && isCast(stored) && !sameSeats(targetsOf(stored), targetsOf(round));
  const before = [...view.rounds.slice(0, index), round];
  if (otherTie) {
    return { ...day, votes: before, liftVoters: null };
  }
  return { ...day, votes: [...before, ...day.votes.slice(index + 1)] };
}
