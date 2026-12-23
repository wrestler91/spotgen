// Общие данные тестов страницы: формы примеров и написанный вручную срез /api/meta.
import { readFileSync } from "node:fs";

const forms = JSON.parse(readFileSync(new URL("../../tests/fixtures/example_forms.json", import.meta.url), "utf8"));

export const EXAMPLES = Object.freeze(["peaceful", "sheriff", "mafia", "don"]);
export const exampleForm = (name) => structuredClone(forms[name]);
export const sheriffForm = () => exampleForm("sheriff");

const DAY = ["speeches", "nomination", "vote"];
const questionTypes = {};
for (const role of ["peaceful", "sheriff", "mafia", "don"]) {
  for (const stage of DAY) questionTypes[`${role}/day/${stage}`] = ["vote", "nominate", "free"];
  const night = { peaceful: [], sheriff: ["check", "free"], mafia: ["shoot", "free"], don: ["shoot", "check", "free"] };
  questionTypes[`${role}/night/night`] = night[role];
}

const topics = (role, ...slugs) => [...slugs, "raise-all"].map((slug) => ({ role, slug, title: slug }));

export const META = Object.freeze({
  questionTypes,
  questionDefaults: {
    vote: "В кого голосуете?", nominate: "Кого выставляете?", shoot: "Кого стреляете этой ночью?",
    check: "Кого проверяете этой ночью?", free: "Как сыграете?", lift: "Голосуете за подъём?",
  },
  topics: [
    ...topics("peaceful", "popil-3", "popil-2", "critical-round", "math-win"),
    ...topics("sheriff", "math-win"),
    ...topics("mafia", "shooting"),
    ...topics("don", "sheriff-search"),
  ],
  tags: [
    { id: "claim_sheriff", args: "none", text: "Вскрылся шерифом" },
    { id: "check_red", args: "seat", text: "Проверка {seat}: красный" },
    { id: "accuses", args: "seat", text: "Обвиняет {seat}" },
    { id: "defends", args: "seat", text: "Защищает {seat}" },
    { id: "vote_intent", args: "seat", text: "Будет голосовать в {seat}" },
    { id: "vague", args: "none", text: "Невнятная речь" },
  ],
});
