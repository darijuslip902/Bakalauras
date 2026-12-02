# Claude Code taisyklės

## Dabartinė būklė (2026-12-02, po 6D, 6E šakoje)

0–5D etapai baigti, PR #11 sujungtas į main. Modelių versija `20261113-125330`. 6 etapas patvirtintas kaip vienos organizacijos sąsajos / paskyrų / kategorijų darbai. 6A–6D sujungti į main (PR #14–#17); 6E įgyvendintas šakoje `claude/phase-6e-final-functionality` (PR laukia sujungimo); 7 etapas nepradėtas; statistikos puslapis neprivalomas. P0 paliekamas, nors jo atpažinimas silpnas.

- 40 024 importuoti GitHub įrašai; 23 884 sėkmingos DI anotacijos (19 412 tinkamų, 4 472 netinkamų).
- 18 267 mokymo ir validacijos pavyzdžiai; 1 120 atrinktų testo įrašų, iš jų 901 tinkamas (visi 901 su DI etalonu); 30 pilotinių įrašų.
- 243 artimi testo dublikatai pašalinti iš mokymo. Bendra DI žymėjimo kaina 4,5948 USD.
- Trys apmokyti modeliai ir jų ataskaitos saugomi GitHub; SQLite DB, jos kopijos, .env ir .venv – tik lokaliai.
- Testo accuracy / macro-F1: kategorija 64,26 % / 62,22 %; sudėtingumas 69,70 % / 69,14 %; prioritetas 65,93 % / 48,20 %. P0 F1 = 0. Metrikos rodo atitikimą Claude žymoms, ne nepriklausomai žmogaus patvirtintai tiesai. Ankstesnio ir naujo modelio metrikos iš skirtingų testų nėra tiesiogiai palyginamos.

## Projekto tikslas
Įgyvendinti šioje repozitorijoje aprašytą bakalauro darbo prototipą. Reikalavimų šaltiniai pagal prioritetą:
1. `ARCHITECTURE.md` – privaloma architektūra ir duomenų ribos.
2. `docs/IMPLEMENTATION_PLAN.md` – įgyvendinimo etapai ir jų priėmimo kriterijai.
3. `docs/EVALUATION_PLAN.md` – mokslinis vertinimas.
4. `docs/DATA_LABELING.md` – anotavimo susitarimai.
5. `README.md` – paleidimo ir naudotojo instrukcijos.

Jei dokumentai prieštarauja vienas kitam, nekurk naujų prielaidų: pažymėk prieštaravimą, pasiūlyk mažiausią sprendimą ir atnaujink atitinkamą dokumentą tik jei dabartinė užduotis tai leidžia.

## Įgyvendintas produkto funkcionalumas
- Vieša forma leidžia klientui / testuotojui be paskyros pateikti klaidos pavadinimą ir aprašymą.
- Programuotojas / koordinatorius prisijungia prie vidinės aplinkos, mato visus pranešimus, filtruoja / ieško, keičia būsenas new, in_progress, resolved ir peržiūri išspręstų klaidų istoriją.
- Naujas pranešimas automatiškai klasifikuojamas tik jei paruoštas tinkamas modelis. Jei duomenų nepakanka, pranešimas vis tiek išsaugomas, o prognozės trūkumas aiškiai rodomas.
- Prognozė ir žmogaus pataisyta / patvirtinta žyma visada saugomos atskirai.
- Vieši GitHub Issues naudojami atskirai mokymo duomenims; integracija nekeičia GitHub pusėje esančių issues.
- Klientui nereikia paskyros ir jis negali peržiūrėti kitų pranešimų. Atsakingo programuotojo automatinis parinkimas neįtrauktas (6C: tik rankinis prisiėmimas / administratoriaus priskyrimas).
- Įgyvendinimo etapus skaityti iš docs/IMPLEMENTATION_PLAN.md. 0–5D baigti; 6A sujungtas (naudotojų paskyros DB, registracija tik `tester`, `require_admin` esamiems vidiniams maršrutams, „Mano pranešimai“); 6B įgyvendintas (`developer_categories`, `/admin/users`, `/developer/dashboard`, paskirstymas pagal kategoriją SQL lygmeniu); 6C įgyvendintas (`workflow_service`: atominis prisiėmimas, programuotojo kategorijos keitimas, `bug_comments`, `bug_activity_log`; `needs_review` tik įspėjimas, ne paskirstymo blokas); 6D įgyvendintas (bendri šablonai `base` / `public_base` / `internal_base`, `_macros.html`, `_workflow.html`, CSS kintamieji, šoninė navigacija pagal rolę, responsyvumas); 6E įgyvendintas (programuotojas patvirtina visą savo prisiimtos klaidos klasifikaciją per bendrą `classification_service`; statistika ir darbo krūvis agreguotomis užklausomis; klaidų ir naudotojų paieška / filtrai / rikiavimas / puslapiavimas po 25 per `query_bug_reports`, `query_users`, `pagination.py`; „Nauja (24 val.)“). 7 – tik galutinė patikra. Modelių statistikos puslapis neprivalomas. Nekeisti modelių ar DB atliekant vien dokumentacijos darbus.

## 6A architektūriniai reikalavimai (galioja ir toliau)

- Sistema skirta **vienai organizacijai**. Daugiau įmonių, company_id, multi-tenant, React, Docker ar mokami API – **ne šio etapo dalis**.
- 6A: DB users su `tester|developer|admin`, registruojasi **tik tester**, admin / developer tik administratoriaus valdomas vaidmuo. Prie naujų testuotojo pranešimų – reporter_user_id; senų anonimiškų įrašų nepriskirti jokiam naudotojui.
- Saugiai išsaugoti `.env` administratorių ir visas esamas SQLite lenteles. Nekeisti `models/*.joblib`, DI mokymo duomenų, ML metodų, jų ataskaitų.
- Sesijoje naudoti stabilų user_id; per kiekvieną autorizuotą užklausą tikrinti dabartinį naudotojo vaidmenį / aktyvumą DB. 6A turi užkirsti kelią `tester` patekti į dabartines /dashboard, /import, /dashboard/training-data ir jų POST; vien URL/HTML slėpimas nėra apsauga. 6B: programuotojas mato tik savo kategorijų klaidas (`require_role("developer")` + SQL sąlyga), svetima klaida – 404; paskutinio aktyvaus administratoriaus apsauga `user_service`.
- Vieša /report forma lieka; kategoriškai drausti role=admin/developer per viešą registracijos POST. Saugoti CSRF, PBKDF2, slapukų savybes ir esamus testus; reikalingus migracijų testus pridėti.
- 6A neįgyvendinti 6B–6E funkcijų, tik tiek UI, kiek būtina registracijai, prisijungimui ir saugiam naršymui. Atskirų etapo PR sujungimą vykdo naudotojas.

## Taupūs darbo principai
- Prieš keičiant kodą vykdyk `git status --short` ir patikrink tik su dabartine užduotimi susijusius failus.
- Kiekvienam prašymui įgyvendink **tik vieną aiškiai nurodytą etapą**. Neįgyvendink visos sistemos vienu kartu.
- Neskaitinėk visų failų iš naujo, jei reikiamą kontekstą galima gauti iš README, šio failo, plano ir konkrečių modulių.
- Prieš kurdamas kodą, trumpai pateik 3–6 veiksmų planą. Po to iškart vykdyk darbus; neklausk patvirtinimo dėl įprastų techninių detalių.
- Pirmiausia naudok esamas priklausomybes. Naują priklausomybę pridėk tik jei ji būtina ir paaiškink, kodėl standartinės bibliotekos ar jau įdiegtos priemonės neužtenka.
- Nepridėk React/Vue, Node, Docker, ORM, Redis, task queue, LLM API ar mikroservisų, nebent naudotojas aiškiai pakeistų reikalavimus.
- Išimtis (naudotojo ir darbo vadovo sprendimas, 5A etapas): Anthropic Claude API naudojamas tik vienkartiniam mokymo duomenų žymėjimui per `tools/` CLI (`app/ml/`). Svetainė (`app/routes`, `app/services`) DI API neimportuoja ir nekviečia; jokių mokymo ar mokamo žymėjimo mygtukų svetainėje. Mokamas užklausas vykdyti tik naudotojui aiškiai leidus; testuose API visada imituojamas.
- Nekurk iš anksto tuščių abstrakcijų ar katalogų, kurių dar nepasiekė įgyvendinimo etapas.
- Nekeisk failų, nesusijusių su dabartiniu etapu. Neperrašinėk viso failo mažam pakeitimui.
- Nenaudok interneto prieigos testuose; GitHub API atskirk nuo verslo logikos ir testuose ją mock'ink.
- Neįrašyk fiktyvių rezultatų, neegzistuojančių API atsakymų ar išgalvotų mokslinių metrikų.

## Kokybė ir saugumas
- Prieš keisdamas failą patikrink dabartinę jo versiją ir išsaugok naudotojo pakeitimus.
- Naudok tipų anotacijas ten, kur jos padeda suprantamumui, prasmingus pavadinimus ir trumpas funkcijas.
- SQL užklausos privalo būti parametrizuotos.
- GitHub integracija yra tik skaitymo. Nepridėk issue kūrimo, žymų rašymo ar assignee keitimo.
- Priimk tik normalizuotą viešos GitHub repozitorijos identifikatorių; neleisk savavališko URL fetch, kad būtų išvengta SSRF.
- Tokenai skaitomi tik iš aplinkos, niekada jų nerodyk loguose ar klaidų pranešimuose.
- Modelio duomenų split turi įvykti prieš Pipeline fit. Testų žymos negali būti panaudotos nei požymių žodynui kurti, nei hiperparametrams parinkti.
- Nežymėtos eilutės negali būti naudojamos prižiūrimo modelio mokymui. Jei duomenų mažai, aiškiai grąžink `insufficient_data`.
- Nevadink LogisticRegression `confidence` kalibruota tikimybe nepatikrinęs kalibravimo. Išsaugok prognozės metodą ir modelio versiją.
- Jei testas sugenda, išsiaiškink ir taisyk priežastį; nešalink testo ir nemažink jo kriterijų vien tam, kad praeitų.
- Nedaryk plačios refaktorizacijos be aiškios naudos dabartinei užduočiai.

## Darbo pabaigos atsakymas
Pateik tik:
1. kas įgyvendinta;
2. kokie failai pakeisti;
3. kokios testų komandos paleistos ir rezultatas;
4. tikros likusios problemos / kitas etapas.
Neskelbk, kad testai praėjo, jei jų nepaleidai. Nedubliuok ilgo projekto aprašymo.
