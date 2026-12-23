import { block, button, el, iconButton, labelled, removeAt, select, seatSelect, textArea } from "../dom.js";
import { SEATS } from "../model.js";
import { FORM } from "../strings.js";

const LIST_SLOTS = 3;
const MAX_FOULS = 4;

const numberOptions = (count) => Array.from({ length: count }, (_, i) => ({ value: i + 1, label: String(i + 1) }));

function tagArgsControls(tag, key) {
  if (!tag || tag.args === "none") return [];
  const slots = tag.args === "list" ? LIST_SLOTS : 1;
  return Array.from({ length: slots }, (_, i) => seatSelect(SEATS, null, "—", () => {}, `${key}-arg-${i}`));
}

function speechTags(form, meta, onChange) {
  const part = el("div", "part");
  part.append(el("h4", "part-title", FORM.extra.tags));
  form.speechTags.forEach((t, i) => {
    const row = el("div", "row row-item");
    const args = t.args?.length ? ` (${t.args.join(", ")})` : "";
    row.append(el("span", "chip", `день ${t.day}: ${t.speaker} — ${t.tag}${args}`),
      iconButton(`Убрать тег ${t.tag}`, () => onChange({ ...form, speechTags: removeAt(form.speechTags, i) }), `tag-del-${i}`));
    part.append(row);
  });
  const lastDay = form.decision?.number ?? 1;
  const day = select(numberOptions(lastDay), lastDay, () => {}, "tag-day");
  const speaker = seatSelect(SEATS, null, FORM.extra.tagSpeaker, () => {}, "tag-speaker");
  const tagSelect = select(meta.tags.map((t) => ({ value: t.id, label: t.text.replace("{seat}", "N") })), meta.tags[0]?.id, () => {}, "tag-tag");
  const argsBox = el("span", "inline-args");
  const refresh = () => argsBox.replaceChildren(...tagArgsControls(meta.tags.find((t) => t.id === tagSelect.value), "tag"));
  tagSelect.addEventListener("change", refresh);
  refresh();
  const row = el("div", "row row-add");
  row.append(day, speaker, tagSelect, argsBox, button(FORM.extra.addTag, () => {
    if (!speaker.value) return;
    const args = [...argsBox.querySelectorAll("select")].map((s) => Number(s.value)).filter((n) => n > 0);
    const entry = { day: Number(day.value), speaker: Number(speaker.value), tag: tagSelect.value, ...(args.length ? { args } : {}) };
    onChange({ ...form, speechTags: [...form.speechTags, entry] });
  }, "btn btn-small"));
  part.append(row);
  return part;
}

function agreement(form, onChange) {
  const part = el("div", "part");
  part.append(el("h4", "part-title", FORM.extra.agreement));
  form.agreement.forEach((a, i) => {
    const row = el("div", "row row-item");
    row.append(el("span", "chip", `ночь ${a.night}: ${a.seat ?? FORM.extra.agreementNone}`),
      iconButton(`Убрать договорённость ночи ${a.night}`, () => onChange({ ...form, agreement: removeAt(form.agreement, i) }), `agr-del-${i}`));
    part.append(row);
  });
  const night = select(numberOptions(form.decision?.number ?? 1), form.decision?.number ?? 1, () => {}, "agr-night");
  const seat = seatSelect(SEATS, null, FORM.extra.agreementNone, () => {}, "agr-seat");
  const row = el("div", "row row-add");
  row.append(night, seat, button(FORM.extra.addAgreement, () => {
    const entry = { night: Number(night.value), seat: seat.value ? Number(seat.value) : null };
    onChange({ ...form, agreement: [...form.agreement.filter((a) => a.night !== entry.night), entry] });
  }, "btn btn-small"));
  part.append(row);
  return part;
}

function facts(form, onChange) {
  const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
  return labelled(FORM.extra.facts, textArea(form.tableFacts.join("\n"), FORM.extra.factsPlaceholder,
    (text) => onChange({ ...form, tableFacts: lines(text) }), "table-facts"));
}

function fouls(form, onChange) {
  const part = el("div", "part");
  part.append(el("h4", "part-title", FORM.extra.fouls), el("p", "block-note", FORM.extra.foulsNote));
  const grid = el("div", "seat-grid seat-grid-tight");
  const options = [{ value: "", label: "—" }, ...Array.from({ length: MAX_FOULS + 1 }, (_, i) => ({ value: i, label: String(i) }))];
  for (const seat of SEATS) {
    grid.append(labelled(String(seat), select(options, form.fouls[seat] ?? "", (raw) => {
      const rest = Object.fromEntries(Object.entries(form.fouls).filter(([key]) => key !== String(seat)));
      onChange({ ...form, fouls: raw === "" ? rest : { ...rest, [seat]: Number(raw) } });
    }, `foul-${seat}`)));
  }
  part.append(grid);
  return part;
}

export function render(container, form, meta, onChange) {
  const set = block(FORM.extra.legend, "extra", { note: FORM.extra.optional });
  set.append(speechTags(form, meta, onChange), agreement(form, onChange), facts(form, onChange), fouls(form, onChange));
  container.append(set);
}
