# Įgyvendinimo planas

Laikytis etapų eilės. Vienoje Claude Code sesijoje įgyvendinti tik vieną etapą, paleisti su juo susijusius testus ir užrašyti faktinius rezultatus. Neperrašyti jau veikiančio 0 etapo karkaso.

## Galutinė projekto būklė (2026-12-12)

Projektas užbaigtas kaip akademinis vienos organizacijos prototipas; 0–5D ir 6A–6E realizacija sujungta į `main` (paskutinis PR #18, 2026-12-02). Dėstytojas patvirtino esamą programą 2026-12-12. Naujos funkcijos neplanuojamos. Ankstesnės etapų / darbo šakų pastabos žemiau paliktos kaip kūrimo istorija, o ne dabartinė projekto būsena. Paskutinio funkcionalumo etapo ataskaitoje nurodyta `690 passed` (Claude aplinka); šio dokumentacijos pakeitimo metu automatinių testų nepaleista. Modelio versija `20261113-125330`; vertinimo rezultatai – sutapimas su DI sugeneruotomis etaloninėmis žymomis, ne nepriklausomas žmogaus įvertintas tikslumas.
- 40 024 importuoti GitHub įrašai; 23 884 sėkmingos DI anotacijos (19 412 tinkamų, 4 472 netinkamų).
- 18 267 mokymo ir validacijos pavyzdžiai; 1 120 atrinktų testo įrašų, iš jų 901 tinkamas (visi 901 su DI etalonu); 30 pilotinių įrašų.
- 243 artimi testo dublikatai pašalinti iš mokymo. Bendra DI žymėjimo kaina 4,5948 USD.
- Trys apmokyti modeliai ir jų ataskaitos saugomi GitHub; SQLite DB, jos kopijos, .env ir .venv – tik lokaliai.
- Testo accuracy / macro-F1: kategorija 64,26 % / 62,22 %; sudėtingumas 69,70 % / 69,14 %; prioritetas 65,93 % / 48,20 %. P0 F1 = 0. Metrikos rodo atitikimą Claude žymoms, ne nepriklausomai žmogaus patvirtintai tiesai. Ankstesnio ir naujo modelio metrikos iš skirtingų testų nėra tiesiogiai palyginamos.

## 0 etapas – minimalus projekto pagrindas (ATLIKTA)
**Tikslas:** pakartojama aplinka ir paleidžiamas FastAPI karkasas.

Atlikta: FastAPI programos kūrimo funkcija create_app(), GET /health, Jinja2 pagrindinis puslapis GET /, CSS, pytest konfigūracija ir pradiniai testai.

## 1 etapas – SQLite ir GitHub importas (ATLIKTA)
**Tikslas:** paruošti duomenų saugyklą ir importuoti viešus GitHub issues mokymo duomenims.

Darbai:
- sukurti SQLite inicializaciją ir atskirti lenteles sistemos pranešimams (bug_reports) bei iš GitHub importuotiems mokymo įrašams (github_issues);
- GitHub klientas priima tik normalizuotą owner/repo, naudoja HTTPS, paginaciją ir ribotą importą;
- atpažinti pull request ir jų neimportuoti;
- pakartotinis importas nedubliuoja įrašų ir neperrašo žmogaus patvirtintų žymų;
- UI leidžia įvesti repozitoriją, paleisti importą, matyti rezultatą ir klaidų pranešimus;
- automatiniuose testuose naudoti mock'us, ne gyvą GitHub tinklą.

Priėmimas: testai tikrina paginaciją, HTTP klaidas, PR filtrą, dublikatų prevenciją, anotacijų išsaugojimą ir savavališkų hostų atmetimą.

## 2 etapas – vieša klaidos pateikimo forma (ATLIKTA)
**Tikslas:** klientas / testuotojas gali pateikti klaidą be paskyros.

Darbai:
- sukurti viešą HTML formą su pavadinimu ir išsamiu aprašymu;
- validuoti privalomus laukus ir teksto ilgius serverio pusėje;
- išsaugoti pateiktą įrašą bug_reports lentelėje, priskirti new būseną ir sukūrimo laiką;
- parodyti pateikimo patvirtinimą, bet neatskleisti kitų įrašų;
- viešai nerodyti vidinio sąrašo, prognozių ar anotavimo veiksmų.

Priėmimas: teisingas įrašas išsaugomas, neteisinga forma atmetama su aiškiu pranešimu, o po pateikimo klientas negali pasiekti kitų pranešimų.

## 3 etapas – programuotojo prisijungimas ir klaidų valdymo aplinka (ATLIKTA)
**Tikslas:** programuotojas / koordinatorius gali saugiai tvarkyti pateiktas klaidas.

Darbai:
- sukurti vieną administratoriaus / koordinatoriaus prisijungimą, tinkamą vietiniam bakalauro prototipui; slaptažodį imti iš aplinkos kintamojo arba tikrinti saugų maišą, niekada nelaikyti atviro teksto kode;
- apsaugoti visus vidinius sąrašo, detalių, būsenų keitimo, anotavimo, mokymo ir vertinimo maršrutus;
- sukurti vidinį klaidų sąrašą, detalių puslapį, paiešką ir filtrus pagal būseną, kategoriją, prioritetą ir sudėtingumą;
- leisti keisti būseną new, in_progress, resolved; išspręsti įrašai lieka istorijoje;
- rodyti aiškias būsenas ir klaidų pranešimus.

Priėmimas: neautentifikuoti prašymai į vidinius maršrutus nukreipiami į prisijungimą arba atmetami; prisijungęs naudotojas gali peržiūrėti ir keisti būsenas; išspręsti įrašai nedingsta iš istorijos. Testuoti autentifikavimą ir leidimus.

## 4 etapas – rankinis GitHub įrašų žymėjimas (ATLIKTA)
**Tikslas:** sukurti patikimą mokymo duomenų pagrindą.

Darbai:
- GitHub issue detalių puslapyje atskirai pasirinkti kategoriją, sudėtingumą ir prioritetą;
- nežinomas žymas palikti NULL;
- saugoti anotavimo šaltinį ir laiką;
- rodyti anotacijų skaičių kiekvienam laukui ir klasei;
- neleisti automatiškai laikyti GitHub etikečių teisingomis žymomis be žmogaus patvirtinimo.

Priėmimas: galima išsaugoti ir vėl atverti žymas; vieno lauko redagavimas netrina kitų; sistemos klientų pateikti pranešimai netampa mokymo duomenimis be patvirtinimo.

## 5A etapas – mokymo duomenų paruošimas, DI žymėjimas ir mokymo infrastruktūra (ATLIKTA)
**Tikslas:** paruošti 2 000–3 000 kokybiškų GitHub issues mokymo rinkinį ir mokymo / vertinimo CLI, nekeičiant svetainės veikimo. Sprendimą mokymo duomenis žymėti išoriniu DI API patvirtino darbo vadovas.

Atlikta:
- masinis importas iš kelių repozitorijų su GitHub etikečių filtru (`python -m tools.import_issues`);
- kokybės patikra (per trumpas aprašymas, dublikatai) ir ataskaita (`python -m tools.check_data`);
- žmogaus testavimo rinkinio atsitiktinė atranka (`python -m tools.select_test_set`, `github_issues.is_test_set`); svetainėje – filtras ir „Kitas nepažymėtas“ šiuos įrašus siūlo pirmus;
- DI žymėjimas (`python -m tools.ai_label`): `claude-haiku-5-5`, JSON schema, `effort: low`, prompt caching, dry-run pagal nutylėjimą, `--limit`, paleidimo ir bendras biudžetas, kaina iš `usage`, pakartotinis paleidimas be dublikatų, žymos atskiroje `ai_annotations` lentelėje;
- trijų TF-IDF + LogisticRegression modelių mokymas, išsaugojimas (`models/*.joblib`) ir vertinimas su baseline, DI validacijos dalimi ir žmogaus testavimo rinkiniu (`python -m tools.train_models`);
- testai be tikrų API užklausų.

Realus mokamas žymėjimas ir modelių mokymas – 5B etape, tik naudotojui leidus.

## 5B etapas – automatizuotas duomenų paruošimas, DI žymėjimas ir modelių mokymas (ATLIKTA)
**Tikslas:** kuo mažiau rankinio darbo surinkti 2 000–3 000 kokybiškų GitHub issues, juos pažymėti DI, išmokyti ir įvertinti tris modelius.

Atlikta (programinė dalis):
- `tools/sources.json` – 13 įvairių projektų su jų „bug“ etiketėmis ir papildymo šaltiniai retoms klasėms; `python -m tools.collect --check` – nemokama etikečių patikra;
- tęstinis rinkimas: `tools.collect` neberenka iš naujo jau surinktų šaltinių. Problema: kiekvienas paleidimas iš naujo apdorojo visus šaltinius (pvz. 2 299 atnaujinti, 28 nauji) ir sunaudojęs GitHub API limitą (~60 užklausų per valandą be paskyros) sustodavo ties `elastic/elasticsearch`. Sprendimas: nauja lentelė `collection_progress` (repozitorija + etiketė → pasiektas `limit`), įrašoma tik po sėkmingo viso šaltinio importo; kitas paleidimas tokius šaltinius praleidžia ir tęsia nuo neužbaigto, o nepavykę šaltiniai renkami iš naujo. Ta pati repozitorija su skirtingomis etiketėmis vedama atskirai; didesnis `limit` sukelia pakartotinį rinkimą. Senesnėje DB (be lentelės) šaltinis laikomas surinktu, kai DB jau turi bent `limit` atitinkančių issues. Esami duomenys nekeičiami (lentelė tik pridedama), `--refresh` surenka viską iš naujo. Testai: `tests/test_ml_pipeline.py` (praleidimas, tęsimas po limito, etiketės, senos DB įrašai, migracija, CLI);
- `python -m tools.pipeline` – rinkimas be autentifikacijos, filtras (dublikatai, per trumpi, ne klaidų etiketės), galutinio testavimo (~120) ir atskiro bandomojo (~30) rinkinių atranka proporcingai pagal projektus prieš DI žymėjimą, kainos įvertis;
- bandomasis rinkinys (`is_pilot_set`) DI modelio pasirinkimui ir faktinei kainai; galutiniam vertinimui nenaudojamas;
- `python -m tools.class_report` – visų trijų užduočių klasių kiekiai, trūkumai, DI ir žmogaus žymų sutapimas bandomajame rinkinyje;
- `python -m tools.collect --augment` – tikslinis papildymas tik trūkstamoms klasėms (`source_kind = augmentation`, į bandomąjį / testavimo rinkinius nepatenka); klasės dirbtinai nepriskiriamos;
- `models/training_report.md` – duomenų kilmė, DI metodika ir kaina, metrikos su bootstrap 95 % intervalais, klaidų matricos, baseline, automatiniai apribojimai.

Istorinė 5B būklė prieš žymėjimą: pagrindinis rinkimas (13 `base` šaltinių, 2 906 įrašai; 25 šaltiniai `sources.json` = 13 `base` + 12 `augment`, o `augment` naudojamas tik su `--augment`). Duomenų analizė (2026-11-09, žr. [DATA_QUALITY_REPORT.md](DATA_QUALITY_REPORT.md)): 2 774 įrašai praėjo kokybės patikrą; žmogaus žymų, DI žymų ir testavimo / bandomojo rinkinių dar nėra; DI žymėjimas visam rinkiniui su `claude-haiku-5-5` įvertintas ~$0.7–1.4.

Etikečių filtro pataisa atlikta (2026-11-09): komponentų etiketės `feature: ...`, `Needs Discussion` / `under-discussion` ir `*-unsupported` nebelaikomos ne klaidos požymiu; tinkamų įrašų dabar 2 884 (buvo 2 774). Tuomet likę žingsniai (dabar atlikti): patikrinti pataisą naudotojo kompiuteryje, tada atrinkti testavimo / bandomąjį rinkinį ir tik po to pradėti DI žymėjimą.

Istoriniai 5B žingsniai (atlikti): filtro peržiūra, testavimo (~120) ir bandomojo (~30) rinkinių atranka (`python -m tools.pipeline --skip-import`), jų žymėjimas, bandomasis ir masinis DI žymėjimas, tikslinis `--augment` (tik po DI žymėjimo ir tik trūkstamoms klasėms), mokymas ir ataskaitos įvertinimas.

### 5B papildymas – DI žymėjimo paruošimas (užsakovo „5C“, 2026-11-10)
Pavadinimų pastaba: šiame plane „5C“ yra modelių integracija į svetainę (žemiau, nekeičiama); čia aprašytas DI žymėjimo paruošimas, kurį užsakovas vadino „5C“. Rankinio žymėjimo atsisakyta: mokymo ir testavimo žymas kuria Claude (`claude-haiku-5-5`, prompt `v1`). Būklė DB: 2 906 issues, 2 884 praėjo kokybės patikrą, pilot 30 (visi pažymėti DI ir, anksčiau, žmogaus), test 120 (dar nežymėti), mokymui 2 734.

Atlikta (kodas + testai; mokamų užklausų nebuvo):
- DI atsakymas kiekvienam įrašui: tinkamumas, kategorija, sudėtingumas, prioritetas (JSON schema + papildoma validacija); „unsuitable“ įrašams klasių žymos nesaugomos.
- Tęstinumas: rezultatas į `ai_annotations` rašomas po kiekvieno atsakymo; pažymėti įrašai praleidžiami, nesėkmingi bandomi iki `MAX_ATTEMPTS` (2); Ctrl+C išsaugo padarytą darbą.
- Klaidos: įrašo klaida (400/413/422) pažymi tik tą įrašą; raktas, limitai, tinklas, 5xx stabdo paleidimą; 5 nesėkmės iš eilės stabdo paleidimą (pvz. pasibaigus kreditams).
- Progresas su likusio laiko įverčiu ir rinkinių (pilot / test / training) pažangos lentele; biudžetas: šio paleidimo riba + bendra riba, įskaitant vykdomų užklausų rezervą.
- Ribotas lygiagretumas: `--workers 1–8` (numatyta 1); į DB rašo tik pagrindinė gija.
- Testavimo rinkinys: etalonas – žmogaus žymos, kai jų nėra – DI žymos (`label_source`); ataskaita aiškiai nurodo, kad metrikos rodo atitikimą DI žymoms. Test įrašai į mokymą nepatenka (patikra `load_datasets`, išimtis jei pažeista).
- Mokymas gali naudoti vien Claude žymas (testas „issue → DI žymos → mokymas“ su imituotu klientu).

Atlikta vėliau naudotojo kompiuteryje: `ai_label --subset test`, `--subset training`, tada `class_report` ir `train_models`.

## 5C etapas – modelių integracija į svetainę (ATLIKTA)
**Tikslas:** sistema automatiškai pasiūlo kategoriją, prioritetą ir, jei duomenų pakanka, sudėtingumą naujiems klientų pranešimams, naudodama tik lokaliai išmokytus modelius (be DI API).

Darbai:
- įkelti `models/*.joblib` (5B); jei modelio nėra arba laukas `insufficient_data` – pranešimą vis tiek priimti ir parodyti, kad automatinė prognozė negalima;
- po naujo viešo pranešimo išsaugojimo paleisti paruošto modelio prognozę ir išsaugoti ją atskirai nuo žmogaus patvirtintų žymų;
- kiekvienai prognozei išsaugoti modelio pateiktą pasitikėjimo įvertį, aiškiai atskiriant jį nuo patvirtinto tikslumo; jei įvertis nėra kalibruotas, sąsajoje jo nepateikti kaip garantuotos teisingumo tikimybės;
- nustatyti ir dokumentuoti peržiūros slenkstį: kai prognozės pasitikėjimo įvertis žemesnis už slenkstį, automatiškai pažymėti įrašą „Rekomenduojama peržiūra“, bet neatimti iš sistemos automatinio klasifikavimo galimybės;
- vertinti kiekvieną lauką (kategoriją, prioritetą, sudėtingumą) atskirai, nes vieno lauko prognozė gali būti patikimesnė už kito;
- programuotojui leisti pataisyti prognozę, išsaugant prognozę ir patvirtintą reikšmę atskirai;
- fiksuoti modelio versiją ir prognozės metodą.

**Būsena (2026-11-10):** įgyvendinta – modelių įkėlimas (`app/services/prediction_service.py`, katalogas `MODELS_DIR`), automatinė klasifikacija po viešo pranešimo išsaugojimo, lentelė `prediction_runs` (atskirai nuo patvirtintų žymų), pasitikėjimo įvertis su įspėjimu, kad tai ne kalibruota tikimybė, lauko slenksčiai ir „Rekomenduojama peržiūra“, modelio versija ir metodas, aiškus pranešimas be modelių / su sugadintais modeliais (svetainė veikia), prognozės sąraše (filtrai) ir detalėse, mygtukas „Klasifikuoti iš naujo“. **Neįgyvendinta (galimi 6 etapo darbai, nepatvirtinti):** slenksčių pagrindimas nepriklausomais duomenimis, modelio būsenos puslapis.

**5C užbaigimas (2026-11-10):** įgyvendinta (1) programuotojo klasifikacijos patvirtinimo forma „Patvirtinti klasifikaciją“ (`POST /dashboard/reports/{id}/classification`, lentelė `classification_confirmations`, patvirtintos žymos turi pirmenybę sąrašuose / filtruose, perklasifikavimas jų nekeičia); (2) lietuvių kalbos palaikymas – aptikimas ir vertimas vietiniu žodynu tik modelio įvesčiai, originalas DB nekeičiamas, nepatikimas vertimas žymimas; (3) modelio įverčiai pašalinti iš pagrindinio vaizdo (lieka DB ir sutraukiamoje techninėje skiltyje), aiškiai atskirta „Laukia patvirtinimo“ / „Patvirtinta“; (4) tvarkingesnis `/dashboard` (viena klasifikacijos būsenos žyma vietoje trijų „auto“) ir detalių išdėstymas; (5) pataisytas `test_report_detail_shows_all_fields` pagal naują struktūrą (patvirtintos žymos `<dt>` dabar klasifikacijos kortelėje; patikros papildytos, ne sumažintos). **Dokumentų suderinimas:** 6 etapo punktas apie pasitikėjimo įverčio rodymą sąrašuose / detalėse pakeistas sprendimu įverčių pagrindiniame vaizde nerodyti.

Priėmimas: testai patikrina prognozės formatą, automatinį naujo pranešimo klasifikavimą, modelio nebuvimo atvejį, prognozės ir anotacijos atskyrimą bei žemo pasitikėjimo žymos nustatymą. Neteigiama, kad score yra kalibruota tikimybė, jei kalibracija nepatikrinta.

## 5D etapas – mokymo duomenų išplėtimas ir modelių kokybės gerinimas (ATLIKTA)
**Tikslas:** padidinti mokymo duomenų kiekį ir subalansuoti kategorijas; tuos pačius tris TF-IDF + LogisticRegression klasifikatorius apmokyti iš naujo (metodas ir parametrai nekeičiami, kad būtų matoma duomenų kiekio įtaka). Svetainė, autentifikavimas, klasifikacijos patvirtinimas ir lietuvių kalbos apdorojimas nekeičiami.

**Pradinė būklė (užsakovo duomenys, 5C-final):** 2 906 importuoti, 2 608 tinkami mokymui, pilotas 30, testas 120 (112 tinkami). Kategorijos: backend_api 1 442, ui 436, database_data 217, build_deployment 160, security 119, performance 109, other 106, documentation 19. Macro-F1 (etalonas – Claude žymos): kategorija 0.4924, sudėtingumas 0.6094, prioritetas 0.5896. Prioriteto klasės `P0_critical` mokymo duomenyse praktiškai nėra.

**Tikslai:** ≥ 15 000 tinkamų mokymo pavyzdžių, ≥ 1 000 kiekvienai iš 8 kategorijų, daugiau `P0_critical`, ~1 000 papildomų testo pavyzdžių.

**Importo planas (`tools/sources_5d.json`: 54 šaltiniai, visi patikrinti `collect --check --counts` 2026-11-13; limitai – viršutinės ribos, ne garantuoti kiekiai):**

| Kategorija / tikslas | Trūksta iki 1 000 (esama) | Šaltinių limitų suma | Pagrindiniai šaltiniai (etiketė) |
|---|---:|---:|---|
| ui | 564 | 3 600 | flutter (team-framework), angular (type: bug/fix), PowerToys (Issue-Bug) |
| backend_api | 0 | 2 178 | spring-boot, aspnetcore, grpc, nest (217), express (161) |
| database_data | 783 | 4 500 | typeorm, sequelize, supabase, ClickHouse, tidb (type/bug), cockroach (C-bug), drizzle |
| security | 881 | 5 000 | keycloak, spring-security, vault, openssl, next-auth, zaproxy, trivy |
| performance | 891 | 5 300 | pandas, dotnet/runtime, rust (I-slow), go, pytorch, vscode (freeze-slow-crash-leak) |
| build_deployment | 840 | 5 416 | webpack, vite, gradle, bazel, helm, pnpm, moby, cargo, nx |
| documentation | 981 | 6 621 | mdn/content, kubernetes/website, vuejs/docs, vscode-docs, home-assistant.io, docker/docs, dotnet/docs, angular (area: docs) |
| other | 894 | 3 000 | home-assistant/core, rust (C-bug), godot |
| P0 | ~0 | 4 546 | kubernetes (priority/critical-urgent), flutter (P0), tidb (severity/critical), rust (P-critical, 257), cockroach (release-blocker), pytorch (high priority) |

Visų limitų suma 40 161 (sąmoningai su atsarga: dalis etikečių turės mažiau issues, dalis pasikartos su esamais ar tarpusavyje, dalį atmes kokybės filtras ir DI „netinka“). Pirmoji patikra (naudotojo kompiuteryje) rado 10 probleminių šaltinių (vscode [ui-glitch], material-ui [bug 🐛], vuejs/core, prisma, redis, DependencyCheck, flutter [severe: performance], docker/compose, obs-studio, ClickHouse [critical bug]) – jie pašalinti, nest / express / rust P-critical limitai sumažinti iki faktinio kiekio. Etiketės yra tik kandidatų atrankai: kategoriją, sudėtingumą, prioritetą ir tinkamumą nustato Claude žymėjimas pagal `docs/DATA_LABELING.md`; P0 nepriskiriamas vien dėl žodžio „critical“ ar saugumo temos. Jei po žymėjimo kuriai nors kategorijai trūks 1 000, naudojamas esamas `collect --augment` (tikslinis papildymas).

**Apsauga nuo senų duomenų pakeitimo (5D, 2 dalis):** pakartotinis importas neperrašo testo, bandomojo ir DI pažymėtų įrašų teksto bei žymų, `imported_at` lieka pirmojo importo; papildomas ~1 000 testo įrašų atrenkamas tik iš nuo nurodytos datos importuotų nepažymėtų įrašų (`--test-new-since`), o esamo testo didinimas be šios datos atmetamas; `tools.collect --use-token` užkrauna `.env`.

**Infrastruktūros pakeitimai (minimalūs, naujo įrankio nekurta):** šaltinio limitas iki 3 000 (30 puslapių), `collect --check --counts` (Search API, `count_issues`), automatinė DB atsarginė kopija prieš importą (`tools/_common.backup_database`, `--no-backup`), artimų dublikatų (kosinuso panašumas ≥ 0,9, `HashingVectorizer` be žodyno) pašalinimas iš mokymo vs. testas (`app/ml/leakage.py`, `training.load_datasets`). Jau buvo: tęstinis rinkimas (`collection_progress`), tikslių dublikatų, PR, trumpų ir ne klaidų įrašų filtravimas, `ON CONFLICT` įrašymas (esami įrašai ir anotacijos nekeičiami), testo / pilotinių rinkinių atskyrimas.

**Istorinė eiga (užbaigta):** (1) importo paruošimas – **atlikta** (programinė dalis, testai); (2) naudotojas paleidžia `--check --counts`, taisome šaltinius; (3) importas; (4) testo rinkinio papildymas ir kainos dry-run; (5) mokamas žymėjimas – tik su naudotojo patvirtinimu; (6) `class_report`, prireikus tikslinis papildymas; (7) `train_models` su tais pačiais parametrais, naujų modelių failai ir ataskaitos saugomi atskirai (nekeičiant `models/` iki palyginimo), palyginimas senų ir naujų tame pačiame testo rinkinyje (accuracy, macro-F1, weighted-F1, klasių precision / recall / F1, confusion matrix).

**Priėmimas:** testai patvirtina limitų, `--counts`, atsarginės kopijos ir artimų dublikatų elgesį; testo įrašai niekada nepatenka į mokymą; esama DB ir anotacijos nekeičiamos. Rezultatų (kokybės pagerėjimo) neteigiama, kol nėra naujo mokymo.

## 6 etapas – vienos organizacijos paskyros, paskirstymas ir UX (ĮGYVENDINTA, PR #14–#18)

Darbo vadovas pasiūlė išbaigti svetainę, registraciją / prisijungimą ir klaidų paskirstymą. Nuspręsta pradėti **vienos organizacijos** sprendimu. Multi-tenancy neįgyvendinti dabar; toks funkcionalumas būtų atskiras vėlesnis projektavimo etapas. 0–5D kodas išlieka kaip yra. Modelių atnaujinimas ir papildomas mokamas DI žymėjimas neplanuojami. Plačiau žr. ARCHITECTURE.md 13 skyrių.

### 6A – paskyros, registracija, prisijungimas, rolės (ĮGYVENDINTA, PR #14 sujungtas į main)

Tikslas: pereiti nuo vienos .env vidinės paskyros prie saugios naudotojų lentelės. Viešai registruojantis priskirti tik `tester`; `developer` / `admin` teises gali suteikti tik administratorius. Apsaugoti visus esamus vidinius GET/POST maršrutus nuo testuotojų ir neprisijungusių asmenų. Užtikrinti esamo administratoriaus saugų idempotentišką perkėlimą ar bootstrap be duomenų praradimo, pasirašytas/atšaukiamas sesijas, CSRF ir slaptažodžių PBKDF2. Susieti prisijungusio testuotojo naujai pateiktą įrašą su jo `user_id`, leisti matyti tik savo įrašus; svečių pranešimai lieka anoniminiai. 6A nereiškia viso UI perpiešimo: tik tvarkingos prisijungimo/registracijos/mūsų paskyros bazinės formos.

Priėmimas: migracija pakartojama be duomenų praradimo; egzistavęs admin gali prisijungti; testuotojas negali pasiekti nei vieno seno vidinio sąrašo, detalių, importo, anotacijų ar POST; negali išsiregistruoti kaip admin; aktyvumo / rolės pakeitimas iš karto panaikina senas teises; išlieka viešas /report; visi testai su laikina DB, nėra mokamų API.

**Įgyvendinta (2026-11-27):** `users` lentelė ir `bug_reports.reporter_user_id` (pakartotinai vykdoma migracija `init_db`); `.env` administratoriaus idempotentiškas perkėlimas (automatiškai prisijungiant arba `python -m tools.users bootstrap-admin` su DB kopija), konfliktas nieko neperrašo; `/register` (visada `tester`), `/login`, `/logout` su formų CSRF ir bandymų ribojimu; sesijoje `user_id`, rolė / aktyvumas / slaptažodis tikrinami DB kiekvienos užklausos metu; `require_admin` visiems esamiems vidiniams GET/POST, programuotojui iki 6B jie uždrausti (403); `/my/reports` ir `/my/reports/{id}` su SQL nuosavybės tikrinimu (svetimas – 404); navigacija pagal rolę; CLI `tools.users` rolėms, aktyvumui ir slaptažodžiui. Testai: `tests/test_users.py` (55) ir pritaikyti `tests/test_auth.py`, `tests/auth_utils.py`, `tests/conftest.py` (numatytoji DB testuose visada laikina). Neįgyvendinta: slaptažodžio atkūrimas el. paštu, naudotojų valdymo UI, registracijos dažnio ribojimas.

**PR #14 peržiūros pataisos:** `POST /report` tikrina formų CSRF žetoną (svečiui ir prisijungusiam; vieša forma veikia be registracijos ir be paskyrų konfigūracijos); po prisijungimo `next` leidžiamas tik saugus ir rolei prieinamas kelias (testuotojas / programuotojas nebenukreipiami į `/dashboard`, administratorius grįžta į teisėtą vidinį puslapį), `safe_next_path` papildomai atmeta dot segmentus ir `\\`.

### 6B – programuotojų specializacijos ir klaidų kategorijų matomumas (ĮGYVENDINTA, PR #15 sujungtas į main; paskirstymo taisyklė pakeista 6C)

Administratorius gali priskirti programuotojui 1+ kategorijas, ta pati kategorija gali turėti kelis programuotojus. Programuotojas mato tik savo kategorijų klaidas, admin visas. Žmogaus patvirtinta kategorija turi pirmenybę prieš automatinę. „Kita“, nepatikimi / nenustatyti atvejai turi patekti administratoriui, o ne dingti. Tikrinti serverio lygmenyje list/detail/POST. Tai kategorijų eilės, **ne vieno darbuotojo automatinis paskyrimas**.

**Įgyvendinta (2026-11-28):** lentelė `developer_categories` (idempotentiška migracija); `/admin/users` – naudotojų sąrašas be maišų, rolė, aktyvumas, specializacijos (CSRF, serverio validacija, paskutinio aktyvaus administratoriaus apsauga servise ir CLI, specializacijų pašalinimas pakeitus `developer` rolę); paskirstymas SQL lygmeniu (patvirtinta kategorija → naujausia `ok` prognozė be `needs_review` → kitaip administratoriaus peržiūra; `other` visada peržiūrai); `/developer/dashboard`, detalės ir būsenos keitimas tik savo kategorijų klaidoms (kitaip 404); administratoriaus sąraše paskirstymo skaičiai, stulpelis ir filtras, detalėse paskirstymo būsena; navigacija ir `next` pagal rolę. Testai: `tests/test_routing.py` (68); `tests/test_users.py` pritaikyti 3 testai (programuotojo pradinis puslapis, nebėra „kitame etape“ pranešimo, rolės keitimo testui pridėtas antras administratorius dėl naujos apsaugos).

### 6C – konkrečios klaidos prisiėmimas, komentarai, auditavimas (ĮGYVENDINTA, PR #16 sujungtas į main)

Programuotojas iš savo kategorijos klaidų gali prisiimti konkrečią klaidą; kiti mato prisiėmimo būseną, neperrašo savavališkai. Numatyti komentarai ir būsenų / paskyrimų pakeitimų istorija, nesugadinant esamos `classification_confirmations` istorijos.

**Įgyvendinta (2026-11-29):** paskirstymas nebeblokuojamas dėl `needs_review` (žemas įvertis / nepatikimas vertimas tik įspėjimas; `other`, nėra kategorijos ar nepavykęs naujausias paleidimas – administratoriui); `assigned_user_id`, `bug_comments`, `bug_activity_log` (idempotentiška migracija); atominis prisiėmimas / atsisakymas, administratoriaus priskyrimas tik tinkamam programuotojui, būsena tik prisiimtai klaidai; programuotojo kategorijos keitimas su priežastimi (žmogaus kategorija, priskyrimas panaikinamas, prognozė ir kiti laukai nepaliečiami); vidiniai komentarai; chronologinė istorija; automatinis nebegaliojančių priskyrimų panaikinimas (išjungimas, rolė, specializacijos, administratoriaus kategorija, perklasifikavimas). Testai: `tests/test_workflow.py` (35); `tests/test_routing.py` pritaikyti 4 testai dėl sąmoningai pakeistos paskirstymo taisyklės ir prisiėmimo reikalavimo.

### 6D – visų puslapių išbaigtas responsyvus dizainas (ĮGYVENDINTA, PR #17 sujungtas į main)

Vieninga navigacija pagal rolę, prisijungimas, registracija, vieša klaidos forma, mano klaidos, programuotojo ir administratoriaus darbo aplinkos; neperkrautas modernus dizainas, aiškus tekstas ir mobilioji versija. Tik FastAPI/Jinja2/CSS/šiek tiek JS, be React.

**Įgyvendinta (2026-11-30):** `base.html` / `public_base.html` / `internal_base.html` (šoninė navigacija pagal rolę, viršutinė juosta, mobilusis meniu); CSS dizaino sistema su kintamaisiais; perdaryti visi puslapiai (pradinis, prisijungimas / registracija su slaptažodžio rodymu, `/report`, administratoriaus ir programuotojo sąrašai bei detalės dviem kolonomis, laiko juosta, naudotojų valdymas, mano pranešimai, importas, mokymo duomenys, klaidų puslapiai). Plati administratoriaus lentelė sutraukta iki 7 stulpelių; ≤760 px – kortelės. Logika, DB ir modeliai nepakeisti. Testai: pritaikyti 3 vizualinio teksto patikrinimai (rolės pavadinimas didžiąja raide, „nustatyta žmogaus“ žyma).

### 6E – darbo apžvalgos ir patogumas (ĮGYVENDINTA, PR #18 sujungtas į main)

Matomi tik autorizuoti skaičiai ir sąrašai, asmeninės apžvalgos, paieška / prioritetų rikiavimas / naujų klaidų indikatoriai. Atskiro modelių statistikos puslapio nereikalaujama.

**Patvirtintas papildymas (2026-11-30):** naudotojų paieška pagal vardą ir el. paštą, filtrai pagal rolę ir aktyvumą, puslapiavimas po 25, rikiavimas pagal registracijos datą.

**Įgyvendinta (2026-12-02):** programuotojo visos klasifikacijos patvirtinimas savo prisiimtai klaidai (bendras servisas su administratoriumi, atominė transakcija, priežastis keičiant kategoriją, perskirstymas); administratoriaus rodikliai, pasiskirstymas ir darbo krūvis; programuotojo rodikliai ir „Reikia dėmesio“; testuotojo skaičiai; klaidų sąrašų paieška pagal ID / tekstą, papildomi filtrai, rikiavimas ir puslapiavimas po 25; naudotojų paieška, filtrai, rikiavimas, puslapiavimas ir konteksto išsaugojimas; „Nauja (24 val.)“ indikatorius. DB schema nekeista. Testai: `tests/test_final_functionality.py` (35, įskaitant 1000 naudotojų / 1000 klaidų rinkinį); pritaikyti 3 esami testai (`_ids` skaito tik sąrašo lentelę, nes atsirado blokas „Reikia dėmesio“; programuotojo detalėse dabar yra jo klasifikacijos forma).

## 7 etapas – kokybės patikros gairės (istorinis planas; naujų funkcijų neplanuojama)
**Tikslas:** kokybinė patikra, ne naujos funkcijos.

Galutinė dokumentacijos peržiūra: atlikta 2026-12-12; programa patvirtinta dėstytojo. Tai nėra pakartotinis nepriklausomas saugumo auditas ar naujas testų paleidimas. Toliau nurodytos rekomenduotos patikros prieš demonstravimą ar viešą diegimą.

Darbai:
- paleisti visą testų rinkinį ir taisyti realius defektus;
- patikrinti švarios aplinkos diegimą, autentifikavimą, serverio validaciją, logus ir paslapčių apsaugą;
- patikrinti, kad DB, modeliai, tokenai ir privatūs duomenys netyčia necommittinami;
- atnaujinti žinomų apribojimų sąrašą;
- užfiksuoti tik realiai gautus testų ir modelio vertinimo rezultatus.

Priėmimo kriterijai viešam diegimui: paleisti automatiniai testai, dokumentai atitinka kodą, nėra išgalvotų rezultatų. PR #18 autoriaus ataskaita: 690 testų praėjo; dokumentacijos šaka testų iš naujo nevykdė.

## Bendros taisyklės
- Vienu metu įgyvendinti tik nurodytą etapą.
- Nenaudoti naujų priklausomybių, jei funkciją galima paprastai įgyvendinti esamu rinkiniu arba standartine biblioteka.
- Nenaudoti React/Vue, Node, Docker, ORM, Redis, task queue, mokamos LLM API ar mikroservisų. Išimtis: vienkartinis mokymo duomenų žymėjimas Claude API per `tools/` (5A), ne svetainėje.
- GitHub integracija lieka tik skaitymo režimu.
- Automatiniuose testuose nenaudoti tikro tinklo.
- Kiekvieno etapo pabaigoje aiškiai atskirti paleistus testus nuo tų, kurie tik numatyti.
