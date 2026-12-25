// Вкладка «Речи» любого дня: говорящий, плитка тега и при необходимости места, о ком речь.
import { commonBoard } from "../board/common.js";
import { button, el, iconButton, removeAt } from "../dom.js";
import { SEATS, farewellSeat, speakersAtDay } from "../model.js";
import { FORM, format } from "../strings.js";
import { fieldBox } from "./rows.js";

// Тип связи тега; теги без мест стрелок не дают.
const LINK_KIND = Object.freeze({
  accuses: "accuse", check_black: "accuse", suspects: "accuse", not_red: "accuse",
  distrusts_sheriff: "accuse", black_between: "accuse",
  defends: "defend", check_red: "defend", red_sure: "defend", red_lean: "defend",
  trusts_sheriff: "defend", fits_version: "defend", vote_intent: "intent",
});

// В день 1 проверок ещё не было и голосования нет.
const NOT_ON_DAY_ONE = Object.freeze(["check_red", "check_black", "vote_intent"]);

const tagText = (tag, args) => tag.text
  .replace("{seat}", args?.[0] ?? "…").replace("{list}", tag.args === "pair" ? `${args?.[0] ?? "…"} и ${args?.[1] ?? "…"}` : args?.length ? args.join(", ") : "…");

const sameTag = (a, b) => a.day === b.day && a.speaker === b.speaker && a.tag === b.tag
  && (a.args ?? []).join() === (b.args ?? []).join();

export function addTag(form, day, speaker, tag, args = []) {
  const entry = { day, speaker, tag, ...(args.length ? { args } : {}) };
  return form.speechTags.some((t) => sameTag(t, entry)) ? form : { ...form, speechTags: [...form.speechTags, entry] };
}

const pendingTag = ({ meta, ui }) => (ui.armed ? meta.tags.find((t) => t.id === ui.tag?.id) : undefined);

// Сохранить начатый тег и ждать следующий от того же игрока.
function commit({ step, ui, setForm, setUi }, id, args) {
  setUi({ tag: null });
  setForm((f) => addTag(f, step.number, ui.armed, id, args));
}

export function board(ctx) {
  const { form, ui, step, setUi } = ctx;
  const base = commonBoard(ctx);
  const pending = pendingTag(ctx);
  const chosen = ui.tag?.seats ?? [];
  const armed = ui.armed;
  const farewell = farewellSeat(form, step.number);
  // цель тега — любое другое место, в том числе выбывшее
  const seats = Object.fromEntries(Object.entries(base.seats).map(([n, seat]) => {
    const number = Number(n);
    const open = number === farewell ? { ...seat, gone: false, reason: "" } : seat;
    const view = pending ? { ...seat, gone: false, blocked: number === armed, reason: "" } : open;
    return [n, { ...view, armed: number === armed, selected: chosen.includes(number) }];
  }));
  const target = (seat) => {
    if (pending.args === "seat") return commit(ctx, pending.id, [seat]);
    const next = chosen.includes(seat) ? chosen.filter((s) => s !== seat) : [...chosen, seat].sort((a, b) => a - b);
    if (pending.args === "pair" && next.length === 2) return commit(ctx, pending.id, next);
    return setUi({ tag: { id: pending.id, seats: next } });
  };
  const done = pending?.args === "list" && chosen.length
    ? [{ key: "tag-done", label: FORM.speeches.done, onClick: () => commit(ctx, pending.id, chosen) }] : [];
  let prompt = FORM.speeches.who;
  if (pending) prompt = format(FORM.speeches.about, { tag: tagText(pending), n: armed });
  else if (armed) prompt = format(FORM.speeches.speaking, { n: armed });
  // все связи дня; речи выбранного игрока выделены
  const arrows = form.speechTags.filter((t) => t.day === step.number && LINK_KIND[t.tag])
    .flatMap((t) => (t.args ?? []).map((to) => ({ from: t.speaker, to, kind: LINK_KIND[t.tag], strong: t.speaker === armed })));
  return {
    ...base, seats, prompt, arrows, centre: done,
    onSeat: pending ? target : (seat) => setUi({ armed: armed === seat ? null : seat, tag: null }),
  };
}

function tiles(ctx) {
  const { meta, ui, step, setUi } = ctx;
  const grid = el("div", "tile-grid");
  const offered = meta.tags.filter((t) => step.number > 1 || !NOT_ON_DAY_ONE.includes(t.id));
  for (const tag of offered) {
    const node = button(tagText(tag), () => (tag.args === "none"
      ? commit(ctx, tag.id, [])
      : setUi({ tag: ui.tag?.id === tag.id ? null : { id: tag.id, seats: [] } })), "chip-btn tile", `tag-${tag.id}`);
    node.disabled = !ui.armed;
    node.setAttribute("aria-pressed", String(ui.tag?.id === tag.id));
    grid.append(node);
  }
  return grid;
}

function tagRows({ form, meta, step, setForm }) {
  const speakers = speakersAtDay(form, step.number);
  const entries = form.speechTags.map((entry, index) => ({ entry, index }))
    .filter(({ entry }) => entry.day === step.number)
    .sort((a, b) => a.entry.speaker - b.entry.speaker);
  return entries.map(({ entry, index }) => {
    const known = meta.tags.find((t) => t.id === entry.tag);
    const text = known ? tagText(known, entry.args) : entry.tag;
    const line = el("div", "row-line");
    line.append(el("strong", "proto-mark", String(entry.speaker)), el("span", "proto-text", text));
    if (!speakers.includes(entry.speaker)) line.append(el("span", "notice-inline", FORM.speeches.out));
    line.append(iconButton(format(FORM.speeches.remove, { n: entry.speaker, text }),
      () => setForm((f) => ({ ...f, speechTags: removeAt(f.speechTags, index) })), `tag-del-${index}`));
    return line;
  });
}

export function panel(container, ctx) {
  const rows = tagRows(ctx);
  container.append(
    el("p", "block-note", ctx.ui.armed ? FORM.speeches.pick : FORM.speeches.who),
    tiles(ctx),
    fieldBox(`days.${ctx.step.number}.speeches`, ...(rows.length ? rows : [el("p", "block-note", FORM.speeches.empty)])),
  );
}
