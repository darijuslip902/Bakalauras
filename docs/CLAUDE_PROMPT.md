# Claude Code darbo užklausos

Projektas užbaigtas kaip akademinis vienos organizacijos prototipas; 0–5D ir 6A–6E realizacija sujungta į `main` (paskutinis PR #18, 2026-12-02). Dėstytojas patvirtino esamą programą 2026-12-12. Naujos funkcijos neplanuojamos. Ankstesnės etapų / darbo šakų pastabos žemiau paliktos kaip kūrimo istorija, o ne dabartinė projekto būsena. Paskutinio funkcionalumo etapo ataskaitoje nurodyta `690 passed` (Claude aplinka); šio dokumentacijos pakeitimo metu automatinių testų nepaleista. Modelio versija `20261113-125330`; vertinimo rezultatai – sutapimas su DI sugeneruotomis etaloninėmis žymomis, ne nepriklausomas žmogaus įvertintas tikslumas.

Ankstesnės Claude Code užklausos ir etapų gairės toliau saugomos **tik kaip istorinis darbo žurnalas**. Naujos plėtros užduoties nėra.

## Aktualus darbo principas

Dirbk tik pagal naują naudotojo užduotį. Perskaityk CLAUDE.md, ARCHITECTURE.md ir aktualią docs/IMPLEMENTATION_PLAN.md dalį. Patikrink git status, pradėk nuo naujausios main versijos ir naudok atskirą šaką. Nekeisk apmokytų modelių, vietinės DB, autentifikacijos ar svetainės be aiškaus reikalavimo. Mokamų API užklausų nevykdyk be leidimo. Testų rezultatus pateik tik faktiškai juos paleidęs. Jei užduotis tik dokumentacinė, keisk tik esamus dokumentus.

## Ankstesnė planuota užklausa (istorinė, nevykdyti automatiškai)

6E sujungtas PR #18. Programą dėstytojas patvirtino. Be naujo naudotojo prašymo 7 etapo kodo pakeitimų nepradėti; šiame dokumentacijos PR tik suderinti aprašymai. Išsaugoti 6A–6E teisių tikrinimą, vienintelę `routed_reports_sql` apibrėžtį ir `workflow_service` / `classification_service` transakcijas.

Istoriškai: 6A – users, tik tester registracija, `.env` admin perėjimas, `reporter_user_id`, „Mano pranešimai“ (įgyvendinta). 6B – `developer_categories`, `/admin/users`, `/developer/dashboard`, paskirstymas pagal kategoriją (įgyvendinta). 6C – prisiėmimas, kategorijos keitimas, komentarai, veiksmų istorija; `needs_review` tik įspėjimas (įgyvendinta).

## Istorinės užklausos (nebevykdyti)

### Pirmoji užklausa Claude Code

Įklijuok šį tekstą Claude Code, atsidaręs šią repozitoriją. Architektūros specifikacijos jau yra repozitorijoje, todėl nekopijuok jų visų į pokalbį.

---

Dirbk tiesiogiai šiame projekte. Pirmiausia perskaityk `CLAUDE.md` ir tik aktualias `ARCHITECTURE.md` bei `docs/IMPLEMENTATION_PLAN.md` dalis. Patikrink `git status --short` ir išsaugok visus esamus pakeitimus.

Įgyvendink tik **0 etapą** iš `docs/IMPLEMENTATION_PLAN.md`: minimalų FastAPI karkasą, paleidimo / sveikatos patikrinimo maršrutą, minimalų Jinja2 puslapį ir testą(-us), kad būtų galima patikrinti priėmimo kriterijus. Kai kurie konfigūracijos failai jau sukurti – juos peržiūrėk ir papildyk tik jei būtina, neperrašyk be reikalo.

Taupydamas laiką ir tokenus:
- nesukurk visos sistemos vienu kartu ir neįgyvendink 1–5 etapų;
- nekurk nenaudojamų failų ar abstrakcijų;
- nepridėk naujų priklausomybių, jei esamų pakanka;
- neskaityk iš naujo visos repozitorijos po kiekvieno pakeitimo;
- nepaleisk gyvų GitHub API ar kitų interneto užklausų testuose;
- nesukurk fiktyvių issues ar dirbtinių mokymo rezultatų;
- nedaryk commit ar push.

Prieš pakeitimus pateik trumpą planą, tada įgyvendink. Paleisk tik svarbius etapo testus ir pabaigoje trumpai nurodyk, kurie failai pakeisti, kokios komandos tikrai paleistos, testų rezultatus ir vieną kitą etapą. Jei testai nepraeina, pataisyk priežastį. Neklausk nereikalingų klausimų; priimk paprastus, architektūrą atitinkančius techninius sprendimus.

---

## Kitos užklausos po sėkmingo 0 etapo

Kiekvienam etapui atskira užklausa – taip lengviau tikrinti rezultatus ir išvengti didelės, nepatikrinamos vienkartinės generacijos.

- **1 etapas:** „Įgyvendink tik 1 etapą iš docs/IMPLEMENTATION_PLAN.md. Laikykis CLAUDE.md ir ARCHITECTURE.md. Paleisk etapui skirtus testus, taisyk klaidas, neužsiimk kitais etapais.“
- **2 etapas:** „Įgyvendink tik 2 etapą iš docs/IMPLEMENTATION_PLAN.md. Laikykis CLAUDE.md ir ARCHITECTURE.md. Paleisk etapui skirtus testus, taisyk klaidas, neužsiimk kitais etapais.“
- **3 etapas:** „Įgyvendink tik 3 etapą iš docs/IMPLEMENTATION_PLAN.md. Laikykis CLAUDE.md, ARCHITECTURE.md ir docs/EVALUATION_PLAN.md. Paleisk etapui skirtus testus; neleisk duomenų nutekėjimo.“
- **4 etapas:** „Įgyvendink tik 4 etapą iš docs/IMPLEMENTATION_PLAN.md. Palygink modelį su baseline, bet nerašyk neišmatuotų metrikų. Paleisk testus.“
- **5 etapas:** „Atlik tik 5 etapo užbaigimo patikrą. Nekeisk architektūros ir nepridėk funkcijų be reikalo. Paleisk visus testus, peržiūrėk saugumą ir atnaujink README pagal faktinį kodą.“
