import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { castVote, dayView, voteChain, writeRound } from "../js/voting.js";

const CASES = JSON.parse(readFileSync(new URL("../../tests/fixtures/voting_cases.json", import.meta.url), "utf8"));
const LIVING = [1, 3, 4, 5, 6, 7, 8, 9];
const sorted = (seats) => [...seats].sort((a, b) => a - b);
const round = (...pairs) => pairs.map(([target, voters]) => ({ target, voters }));
const TIE = round([4, [1, 3, 5, 6]], [7, [4, 7, 8, 9]]);

test("shared vote-chain cases", () => {
  for (const item of CASES) {
    const chain = voteChain(item.rounds, item.living, item.liftVoters);
    const got = { ...chain, tied: sorted(chain.tied), out: sorted(chain.out) };
    assert.deepEqual(got, item.expected, item.name);
  }
});

test("castVote keeps a voter on one target and does not mutate", () => {
  const before = structuredClone(TIE);
  const moved = castVote(TIE, 1, 7);
  assert.deepEqual(moved, round([4, [3, 5, 6]], [7, [1, 4, 7, 8, 9]]));
  assert.deepEqual(castVote(moved, 1, null).map((b) => b.voters.includes(1)), [false, false]);
  assert.deepEqual(TIE, before);
});

const day = (votes, liftVoters = null) => ({ day: 2, votes, liftVoters });

test("a revote holds only the tied seats", () => {
  const first = round([4, [1, 3, 5, 6]], [7, [4, 7, 8, 9]], [9, []]);
  const view = dayView(day([first]), [4, 7, 9], LIVING, true);
  assert.deepEqual(view.rounds[1].map((b) => b.target), [4, 7]);
  assert.equal(view.chain.step, "round");
  assert.equal(dayView(day([first]), [4, 7, 9], LIVING, false).rounds.length, 1);
});

test("moving a vote away and back shows the old revote and lift", () => {
  const full = day([TIE, TIE], [1, 3, 5, 8, 9]);
  const view = dayView(full, [4, 7], LIVING, true);
  assert.deepEqual(view.lift, [1, 3, 5, 8, 9]);
  const away = writeRound(full, view, 0, castVote(TIE, 1, 7));
  const changed = dayView(away, [4, 7], LIVING, true);
  assert.equal(changed.rounds.length, 1);
  assert.equal(changed.lift, undefined);
  const back = writeRound(away, changed, 0, castVote(changed.rounds[0], 1, 4));
  assert.deepEqual(dayView(back, [4, 7], LIVING, true), view);
});

test("writeRound drops later rounds only for another tie", () => {
  const three = round([4, [1, 3]], [7, [4, 5]], [9, [6, 7]]);
  const stored = day([three, TIE, TIE], [1]);
  const view = dayView(stored, [4, 7, 9], [1, 3, 4, 5, 6, 7], true);
  assert.equal(view.rounds.length, 2);
  const next = writeRound(stored, view, 1, view.rounds[1]);
  assert.equal(next.votes.length, 2);
  assert.equal(next.liftVoters, null);
  assert.equal(stored.votes.length, 3);
});

test("the first round follows the nominations", () => {
  const view = dayView(day([round([4, [1]])]), [4, 7], LIVING, false);
  assert.deepEqual(view.rounds[0], round([4, [1]], [7, []]));
});
