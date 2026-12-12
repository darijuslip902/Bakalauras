# Programinės įrangos klaidų automatinio klasifikavimo ir prioritizavimo sistema

Internetinis prototipas: klientas arba testuotojas be paskyros pateikia klaidą, sistema vietiniais ML modeliais pasiūlo kategoriją, sudėtingumą ir prioritetą, o prisijungęs programuotojas peržiūri, patvirtina arba pataiso klasifikaciją ir valdo būseną. GitHub Issues naudojami atskirai mokymo duomenims; GitHub įrašai nekeičiami.

Technologijos: Python, FastAPI, Jinja2, HTML/CSS, SQLite, scikit-learn (TF-IDF + Logistic Regression), pytest. Claude API naudojamas tik atskirame mokymo duomenų žymėjimo CLI, ne svetainėje.

## Galutinė projekto būsena (2026-12-12)

Projektas užbaigtas kaip akademinis vienos organizacijos prototipas; 0–5D ir 6A–6E realizacija sujungta į `main` (paskutinis PR #18, 2026-12-02). Dėstytojas patvirtino esamą programą 2026-12-12. Naujos funkcijos neplanuojamos. Ankstesnės etapų / darbo šakų pastabos žemiau paliktos kaip kūrimo istorija, o ne dabartinė projekto būsena. Paskutinio funkcionalumo etapo ataskaitoje nurodyta `690 passed` (Claude aplinka); šio dokumentacijos pakeitimo metu automatinių testų nepaleista. Modelio versija `20261113-125330`; vertinimo rezultatai – sutapimas su DI sugeneruotomis etaloninėmis žymomis, ne nepriklausomas žmogaus įvertintas tikslumas.
- 40 024 importuoti GitHub įrašai; 23 884 sėkmingos DI anotacijos (19 412 tinkamų, 4 472 netinkamų).
- 18 267 mokymo ir validacijos pavyzdžiai; 1 120 atrinktų testo įrašų, iš jų 901 tinkamas (visi 901 su DI etalonu); 30 pilotinių įrašų.
- 243 artimi testo dublikatai pašalinti iš mokymo. Bendra DI žymėjimo kaina 4,5948 USD.
- Trys apmokyti modeliai ir jų ataskaitos saugomi GitHub; SQLite DB, jos kopijos, .env ir .venv – tik lokaliai.
- Testo accuracy / macro-F1: kategorija 64,26 % / 62,22 %; sudėtingumas 69,70 % / 69,14 %; prioritetas 65,93 % / 48,20 %. P0 F1 = 0. Metrikos rodo atitikimą Claude žymoms, ne nepriklausomai žmogaus patvirtintai tiesai. Ankstesnio ir naujo modelio metrikos iš skirtingų testų nėra tiesiogiai palyginamos.

## 6 etapas

- **6A (sujungta į main):** DB naudotojų paskyros, vieša testuotojo registracija, saugus prisijungimas, rolės (`tester`, `developer`, `admin`) ir savo pranešimų peržiūra. Žr. skyrių „Naudotojų paskyros ir rolės (6A)“.
- **6B (sujungta į main):** naudotojų valdymas `/admin/users`, programuotojų specializacijos (kategorijos), programuotojo darbo aplinka `/developer/dashboard` ir automatinis paskirstymas pagal kategoriją. Žr. skyrių „Programuotojai ir paskirstymas (6B)“.
- **6C (sujungta į main):** klaidos prisiėmimas, programuotojo kategorijos keitimas, vidiniai komentarai, veiksmų istorija. Žr. skyrių „Prisiėmimas, komentarai ir istorija (6C)“.
- **6D (sujungta į main):** vientisas responsyvus dizainas – šoninė navigacija pagal rolę, mobilusis meniu, dviejų kolonų klaidos detalės, spalvotos būsenų / prioritetų žymos. Žr. skyrių „Sąsajos dizainas (6D)“.
- **6E (sujungta į main, PR #18):** programuotojo klasifikacijos patvirtinimas, skydelių statistika ir darbo krūvis, klaidų ir naudotojų paieška / filtrai / rikiavimas / puslapiavimas, „Nauja (24 val.)“ indikatorius. Žr. skyrių „Darbo skydeliai, paieška ir klasifikacijos patvirtinimas (6E)“. Multi-tenancy atidėtas; kol kas **vienai įmonei vienas diegimas**.

`.env` administratorius išlieka ir automatiškai perkeliamas į `users` lentelę (žr. toliau). Plačiau – [planuose](docs/IMPLEMENTATION_PLAN.md) ir [architektūroje](ARCHITECTURE.md).

## Vietinis paleidimas

Rekomenduojamas Python 3.12 ar naujesnis palaikomas leidimas.

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1
# Windows CMD:
# .venv\Scripts\activate.bat

python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Vietinis adresas: http://127.0.0.1:8000 (sveikatos patikrinimas: http://127.0.0.1:8000/health).

Testai (naudoja laikiną duomenų bazę ir netikrą GitHub, todėl vietinio `data/` failo nekeičia):

```bash
python -m pytest
```

## Administratoriaus ir prisijungimo konfigūravimas

Pradinis administratorius aprašomas `.env` faile. Numatytojo slaptažodžio nėra: kol nenustatyti žemiau esantys kintamieji, prisijungti ir registruotis neįmanoma (puslapiai `/login` ir `/register` parodo „nesukonfigūruota“). Nuo 6A visos paskyros saugomos DB lentelėje `users`, o `.env` administratorius į ją perkeliamas (žr. „Naudotojų paskyros ir rolės (6A)“).

| Kintamasis | Paskirtis |
|---|---|
| `ADMIN_USERNAME` | Prisijungimo vardas, pvz., `admin`. |
| `ADMIN_PASSWORD_HASH` | Slaptažodžio PBKDF2-SHA256 maišas (ne pats slaptažodis!). |
| `SESSION_SECRET_KEY` | Atsitiktinis bent 32 simbolių raktas, kuriuo pasirašomas sesijos slapukas. |
| `SESSION_COOKIE_SECURE` | `true` produkcinėje HTTPS aplinkoje. Lokaliai per HTTP palikti tuščią (per HTTPS atėjusioms užklausoms `Secure` įjungiamas automatiškai). |

Žingsniai (Windows PowerShell, projekto kataloge, aktyvavus `.venv`):

1. Sukurkite `.env` failą iš pavyzdžio:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Sugeneruokite slaptažodžio maišą ir sesijos raktą. Komanda paprašys slaptažodžio du kartus (bent 10 simbolių; rašant jis nerodomas):
   ```powershell
   python -m app.auth
   ```
3. Atidarykite `.env` (pvz., `notepad .env`), įrašykite `ADMIN_USERNAME=admin` ir įklijuokite dvi komandos išvestas eilutes `ADMIN_PASSWORD_HASH=...` bei `SESSION_SECRET_KEY=...` vietoje tuščių. Išsaugokite failą.
4. Paleiskite serverį `uvicorn app.main:app --reload` ir atidarykite http://127.0.0.1:8000/login.

Programa `.env` failą nuskaito pati paleidimo metu; jei kintamasis jau nustatytas aplinkoje, jis turi pirmenybę. `.env` yra `.gitignore` sąraše, todėl į GitHub nepatenka. Niekada neįrašykite tikrų reikšmių į `.env.example`, kodą ar Git istoriją. Pakeitus `SESSION_SECRET_KEY`, visos sesijos nustoja galioti.

## Naudotojų paskyros ir rolės (6A, 6B)

| Rolė | Ką gali |
|---|---|
| svečias (neprisijungęs) | Pateikti klaidą viešoje formoje `/report`; nieko kito nemato |
| `tester` | Užsiregistruoti `/register`; pateikti klaidą; matyti **tik savo** pranešimus ir jų būsenas (`/my/reports`) |
| `developer` | `/developer/dashboard`: mato jam priskirtų kategorijų klaidas; gali prisiimti klaidą, keisti savo prisiimtos klaidos būseną ir patvirtinti / koreguoti kategoriją, prioritetą bei sudėtingumą; taip pat pateikia ir peržiūri savo pranešimus |
| `admin` | Visa esama vidinė aplinka: `/dashboard` (visos klaidos ir paskirstymo indikatoriai), klaidų detalės ir valdymas, `/import`, `/dashboard/training-data`, naudotojų valdymas `/admin/users` |

- **Registracija** visada sukuria `tester` paskyrą; bet koks `role` formos laukas ignoruojamas. Vardas (3–40 lotyniškų raidžių, skaičių, `. _ -`) ir el. paštas unikalūs nepriklausomai nuo raidžių dydžio; slaptažodis bent 10 simbolių, saugomas tik PBKDF2-SHA256 maiša. Vardas, sutampantis su `ADMIN_USERNAME`, rezervuotas.
- **Teisės tikrinamos serveryje** kiekvienai užklausai (`require_admin` / `require_login`), ne tik paslepiant nuorodas. Testuotojas, atidaręs administratoriaus URL, gauna 403; svetimo pranešimo URL – 404.
- **Sesijos** slapuke tik naudotojo ID; rolė ir aktyvumas kaskart skaitomi iš DB, todėl rolės pakeitimas ar paskyros išjungimas galioja iš karto, o pakeitus slaptažodį senos sesijos nebegalioja.
- **Prisijungimo, registracijos ir viešos klaidos formos** (`/report`, tiek svečiui, tiek prisijungusiam) apsaugotos CSRF (dvigubo pateikimo slapukas): be galiojančio žetono pranešimas neišsaugomas (403). Vieša forma veikia ir be paskyrų konfigūracijos.
- **Nukreipimas po prisijungimo:** `next` priimamas tik jei tai saugus vidinis kelias (be `..`, `%2e`, `\`, išorinių adresų), kurį ta rolė gali atidaryti. Administratorius grįžta į norimą vidinį puslapį; testuotojas – tik į `/my/reports…` ar `/report`, kitaip į `/my/reports`; programuotojas dar ir į `/developer/…`, kitaip į `/developer/dashboard` (senas `next=/dashboard` ignoruojamas). Po 10 nesėkmingų bandymų tam pačiam vardui iš to paties IP 15 min. prisijungti neleidžiama (ribojimas atmintyje, vienam serverio procesui).
- **Pranešimo savininkas:** prisijungusio naudotojo pranešimas susiejamas su jo paskyra (`reporter_user_id` imamas tik iš sesijos). Svečių ir visi seni pranešimai lieka be savininko ir niekam nepriskiriami.
- Slaptažodžio atkūrimo el. paštu nėra (tam reikia pašto infrastruktūros); slaptažodį gali pakeisti administratorius komandine eilute.

## Programuotojai ir paskirstymas (6B)

**Programuotojo paskyra:** naudotojas užsiregistruoja `/register` (visada testuotojas) → administratorius puslapyje **Naudotojai** (`/admin/users`) pakeičia rolę į „Programuotojas“ → pažymi vieną ar kelias kategorijas ir paspaudžia „Išsaugoti“. Viena kategorija gali turėti kelis programuotojus. Kategorija „Kita“ nepriskiriama – tokios klaidos visada lieka administratoriui. Tame pačiame puslapyje keičiama rolė, išjungiama / aktyvuojama paskyra ir matoma, kurios kategorijos neturi programuotojo. Slaptažodžiai ir jų maišos nerodomi.

**Kaip klaida patenka į eilę (kategorijų eilės, be konkretaus darbuotojo priskyrimo):**

1. Žmogaus nustatyta kategorija (administratoriaus patvirtinta arba programuotojo pakeista) visada turi pirmenybę.
2. Kitaip – **naujausias** kategorijos prognozės paleidimas, jei jis sėkmingas. **Nuo 6C žemas modelio įvertis (< 0,40) ar nepatikimas lietuviško teksto apdorojimas (`needs_review`) paskirstymo neblokuoja** – klaida patenka į eilę, bet pažymima įspėjimu „Nepatikima kategorija“ programuotojo ir administratoriaus aplinkoje. Prioriteto ir sudėtingumo prognozių patikimumas rodomas atskirai. Slenksčiai nekeisti.
3. „Kita“, nenustatyta kategorija arba nepavykęs naujausias prognozės paleidimas (be žmogaus kategorijos) → **administratoriaus peržiūra**.

Klaidą mato visi aktyvūs tos kategorijos programuotojai. Administratoriaus sąraše rodomi skaičiai ir filtras „Paskirstymas“: *Programuotojų eilėje*, *Nėra programuotojo* (kategorija be aktyvaus programuotojo), *Reikia administratoriaus peržiūros*. Patvirtinus ar pakeitus kategoriją, pakeitus specializacijas, rolę ar aktyvumą, matomumas pasikeičia iš karto (skaičiuojama kiekvienos užklausos metu, pranešimai nekopijuojami). Pakeitus programuotojo rolę į kitą, jo specializacijos pašalinamos.

**Apsaugos:** visos teisės tikrinamos serveryje; svetimos kategorijos klaidos URL ar būsenos POST programuotojui grąžina 404; visos keičiančios formos turi CSRF žetoną; paskutinio aktyvaus administratoriaus rolės pakeisti ar paskyros išjungti negalima (ir per CLI); savo paskyros rolės / aktyvumo administratorius svetainėje nekeičia.

## Darbo skydeliai, paieška ir klasifikacijos patvirtinimas (6E)

**Programuotojo klasifikacijos patvirtinimas.** Programuotojas patvirtina arba koreguoja kategoriją, prioritetą ir sudėtingumą tik tos klaidos, kuri yra jo specializacijų eilėje **ir kurią jis pats prisiėmė** (neprisiimtai – lieka 6C kategorijos keitimas su priežastimi; kito programuotojo klaidai – 403, kitos kategorijos – 404). Formos pradinės reikšmės: žmogaus reikšmės, kitaip galiojanti modelio prognozė, kitaip reikia pasirinkti pačiam. Galima patvirtinti prognozę nieko nekeičiant, pakoreguoti bet kurį lauką arba patvirtinti nepatikimai pažymėtą, bet teisingą kategoriją (įspėjimas dingsta). Kategorija nepasikeitus – individualus priskyrimas išlieka. Pakeitus kategoriją – privaloma priežastis (5–500 simbolių), priskyrimas panaikinamas, klaida pereina į naujos kategorijos eilę (arba administratoriui, jei „Kita“ / nėra programuotojo), programuotojas grąžinamas į darbo aplinką. Viskas vykdoma vienoje `BEGIN IMMEDIATE` transakcijoje (teisės, kategorija ir priskyrimas tikrinami jos viduje); įrašoma į `classification_confirmations` (kas, kada, ankstesnės ir naujos reikšmės, tuometinė prognozė) ir `bug_activity_log`. Prognozės nekeičiamos; identiškas pakartotinis patvirtinimas istorijos nedubliuoja. **Patvirtinta** = visos trys žmogaus reikšmės ir naujausias patvirtinimo įrašas sutampa su jomis – po vėlesnio kategorijos koregavimo būsena vėl „Laukia patvirtinimo“.

**Administratoriaus skydelis (`/dashboard`).** Paspaudžiami rodikliai: iš viso, naujos, taisomos, išspręstos, nepatvirtinta klasifikacija, reikia administratoriaus peržiūros. Suskleidžiamame bloke – pasiskirstymas pagal kategoriją (ta pati efektyvi kategorija kaip paskirstyme: žmogaus, kitaip naujausio sėkmingo paleidimo prognozė), prioritetą (žmogaus, kitaip modelio) ir būseną; nenustatytos reikšmės rodomos atskirai („Nenustatyta“). Darbo krūvis: aktyvūs programuotojai (ir be klaidų), specializacijos, šiuo metu priskirtos neišspręstos / iš jų taisomos / **šiuo metu priskirtos išspręstos** (tai ne visų laikų produktyvumas; perskyrus klaidą ji skaičiuojama naujam atsakingam). Rodoma 8, visi – per nuorodą. Reitingų nėra.

**Programuotojo skydelis.** Rodikliai tik iš jo kategorijų eilių: visos, laisvos neišspręstos, mano aktyvios, mano išspręstos, mano su nepatvirtinta klasifikacija (kortelės pritaiko tą patį filtrą). „Reikia dėmesio“ – iki 5 neišspręstų: jam priskirtos P0/P1, laisvos P0/P1, kitos; tada prioritetas, seniausios, ID. Kitiems priskirtos nerodomos.

**Testuotojas (`/my/reports`).** Tik savo pranešimų skaičiai (iš viso, naujos, taisomos, išspręstos), paieška pagal ID / pavadinimą, būsenos filtras, rikiavimas pagal datą, puslapiavimas. Svečio pranešimai paskyrai nepriskiriami.

**Klaidų sąrašai.** Paieška pagal ID (`123` arba `#123`), pavadinimą ir aprašymą; filtrai: būsena (ir „Neišspręstos“), kategorija, prioritetas, sudėtingumas, klasifikacijos patvirtinimas, paskirstymas, priskyrimas (administratoriui – priskirtos / nepriskirtos; programuotojui – visos / nepriskirtos / mano). Rikiavimas: naujausios, seniausios, aukščiausias / žemiausias prioritetas (P0→P3, nenustatytas visada gale), neseniai atnaujintos; papildomas ID kriterijus. 25 įrašai puslapyje (`LIMIT` / `OFFSET`), bendras skaičius su tomis pačiomis sąlygomis, filtrai išsaugomi puslapių nuorodose, neteisingas puslapis → 1, per didelis → paskutinis. **„Nauja (24 val.)“** – klaida sukurta per paskutines 24 valandas (pagal `created_at`, UTC); perskaitymų sekimo nėra.

**Naudotojai (`/admin/users`).** Serverio pusės paieška pagal vardą ir el. paštą (dalinė, tikslus atitikmuo taip pat randamas, didžiosios / mažosios raidės nesvarbios, `%` ir `_` ekranuojami), filtrai pagal rolę ir aktyvumą, rikiavimas (naujausiai / seniausiai užsiregistravę, vardas A–Z / Z–A; numatytasis – naujausi), 25 puslapyje DB lygiu. Po rolės / aktyvumo / specializacijų veiksmo grįžtama į tą patį paieškos, filtrų ir puslapio kontekstą; jei naudotojas nebeatitinka filtro, tai pasakoma pranešime. Kategorijų eilės – suskleidžiamame bloke.

## Sąsajos dizainas (6D)

- **Šablonai:** `base.html` (dokumento karkasas, CSS, `app.js`), `public_base.html` (svečio antraštė: Pradžia, Pateikti klaidą, Prisijungti, Registruotis), `internal_base.html` (šoninė navigacija pagal rolę, viršutinė juosta su puslapio pavadinimu ir naudotoju, atsijungimas). `/report` ir patvirtinimo puslapis prisijungusiam rodomi vidinėje aplinkoje, svečiui – viešoje.
- **Navigacija:** administratorius – Klaidų valdymas, Naudotojai, GitHub importas, Mokymo duomenys, Pateikti klaidą, Mano pranešimai; programuotojas – Darbo aplinka, Pateikti klaidą, Mano pranešimai; testuotojas – Pateikti klaidą, Mano pranešimai. Visur – atsijungimas. Teisės ir toliau tikrinamos serveryje.
- **Komponentai:** `_macros.html` (būsenų, prioritetų, paskirstymo žymos, pranešimai, tuščios būsenos, filtrų laukai), `_workflow.html` (komentarai, veiksmų istorijos laiko juosta, nepatikimos klasifikacijos įspėjimas), `_icons.html` (savos paprastos SVG piktogramos), `_auth.html` (slaptažodžio laukas su „Rodyti“).
- **CSS (`app/static/styles.css`):** kintamieji spalvoms, tarpams, šriftams, rėmeliams; sisteminiai šriftai, be CDN ir karkasų. Prioritetai: P0 raudona, P1 oranžinė, P2 gintarinė, P3 pilka; būsenos: Nauja pilka, Taisoma mėlyna, Išspręsta žalia; nepatikima kategorija – gintarinis įspėjimas. Spalva visada su tekstu. Automatinė prognozė – kursyvu / brūkšniniu rėmeliu.
- **Responsyvumas:** ≥1024 px – šoninė juosta; mažesniame ekrane ji paslepiama ir atidaroma meniu mygtuku (Esc uždaro); ≤760 px lentelės virsta kortelėmis, detalių dvi kolonos – viena. Patikrinta 390 / 768 / 1280 / 1920 px be viso puslapio horizontalaus slinkimo.
- **JavaScript (`app/static/app.js`, be priklausomybių):** mobilusis meniu, slaptažodžio rodymas, simbolių skaitiklis. Be JS svetainė veikia (slaptažodžio mygtukas tada nerodomas).

## Prisiėmimas, komentarai ir istorija (6C)

- **Prisiėmimas:** programuotojas klaidos detalėse spaudžia „Prisiimti klaidą“ (tik nepriskirtą savo kategorijos klaidą; būsena nekeičiama). Kiti tos kategorijos programuotojai klaidą mato su atsakingo vardu, bet perimti negali. Būseną keisti galima tik prisiėmus; savo klaidos galima „Atsisakyti“. Darbo aplinkoje filtrai: *Visos mano kategorijų*, *Nepriskirtos*, *Mano prisiimtos*.
- **Administratorius** klaidos detalėse priskiria, pakeičia ar panaikina atsakingą (sąraše – tik aktyvūs tos kategorijos programuotojai).
- **Kategorijos keitimas:** programuotojas (nepriskirtos arba savo klaidos) pasirenka naują kategoriją ir įrašo priežastį. Kategorija tampa žmogaus nustatyta, prioritetas / sudėtingumas nepatvirtinami, modelio prognozė išsaugoma, individualus priskyrimas panaikinamas, būsena nekeičiama. Klaida iškart pereina į naujos kategorijos eilę (arba administratoriui, jei „Kita“ / nėra programuotojo); programuotojas grąžinamas į darbo aplinką su pranešimu.
- **Vidiniai komentarai** (iki 2000 simbolių) ir **veiksmų istorija** (prisiėmimas, atsisakymas, priskyrimai, būsena, kategorija, automatinis priskyrimo panaikinimas – su autoriumi, ankstesne ir nauja reikšme, laiku ir paaiškinimu) rodomi administratoriaus ir programuotojo detalėse. Testuotojas jų nemato.
- **Vientisumas:** išjungus programuotoją, pakeitus jo rolę ar specializacijas, administratoriui pakeitus kategoriją ar pakartotinei klasifikacijai pakeitus kategoriją, nebegaliojantys priskyrimai panaikinami automatiškai (su istorijos įrašu).

### Esamo administratoriaus išsaugojimas

`.env` administratorius (`ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`) perkeliamas į `users` lentelę su **tuo pačiu vardu ir ta pačia maiša** (slaptažodis nepasikeičia) ir role `admin`:

- automatiškai – pirmą kartą prisijungus tuo vardu ir teisingu slaptažodžiu; arba
- rankiniu būdu (rekomenduojama, kartu sukuriama DB atsarginė kopija `data\backups\`):
  ```bat
  python -m tools.users bootstrap-admin
  ```

Perkėlimas idempotentiškas: jei administratorius jau yra – niekas nekeičiama. Jei vardas jau priklauso ne administratoriaus paskyrai – niekas neperrašoma, pranešama apie konfliktą. Po perkėlimo slaptažodis tikrinamas pagal DB, todėl vėlesnis `ADMIN_PASSWORD_HASH` pakeitimas `.env` faile slaptažodžio **nebekeičia** – naudokite `python -m tools.users set-password <vardas>`. `.env` kintamųjų netrinkite: jie reikalingi sesijų raktui ir administratoriaus vardo rezervavimui.

### Naudotojų administravimas (Windows CMD)

```bat
python -m tools.users list
python -m tools.users set-role jonas developer
python -m tools.users set-role jonas admin
python -m tools.users deactivate jonas
python -m tools.users activate jonas
python -m tools.users set-password jonas
```

Nuo 6B tą patį (ir specializacijas) galima atlikti svetainėje `/admin/users`. Abu keliai naudoja tas pačias apsaugas: paskutinio aktyvaus administratoriaus `set-role` / `deactivate` atmetami (išėjimo kodas 2), `list` rodo ir specializacijas.

## Vidinės aplinkos naudojimas

- **Klaidų sąrašas** (`/dashboard`): visi pranešimai, įskaitant išspręstus, naujausi viršuje. Paieška ieško pavadinime ir aprašyme (didžiosios / mažosios raidės nesvarbu). Filtrai pagal būseną, kategoriją, prioritetą ir sudėtingumą; reikšmė „Dar nenustatyta“ randa įrašus be žymos.
- **Klaidos detalės** (paspaudus pavadinimą): visas aprašymas, laikai (UTC) ir žymos. Čia keičiama būsena: Nauja (`new`), Taisoma (`in_progress`), Išspręsta (`resolved`). Perėjus į „Išspręsta“ užpildomas išsprendimo laikas; atidarius iš naujo jis išvalomas. Įrašai niekada netrinami.
- **Mokymo duomenys**, **GitHub importas** (`/import`) ir **Atsijungti** – viršutinėje navigacijoje.
- Sesija galioja 8 valandas. Visi būseną keičiantys veiksmai (būsenos keitimas, importas, atsijungimas) apsaugoti CSRF žetonu.

## Mokymo duomenų žymėjimas

GitHub issues savaime nėra patikimi mokymo duomenys: GitHub etiketės (`bug`, `priority: high` ir pan.) skirtingose repozitorijose reiškia skirtingus dalykus, o dalis issues yra ne klaidos, bet funkcijų pasiūlymai ar klausimai. Todėl modelio mokymui naudojamos žmogaus žymos (jei yra) arba Claude DI žymos (gairės – [docs/DATA_LABELING.md](docs/DATA_LABELING.md)); GitHub etiketės rodomos tik informacijai.

1. Importuokite issues puslapyje **GitHub importas** (`/import`).
2. Atidarykite **Mokymo duomenys** (`/dashboard/training-data`). Viršuje matyti eiga: iš viso importuota, visiškai pažymėta (visi trys laukai), iš dalies pažymėta (1–2 laukai), nepažymėta, paruošta mokymui. Išskleidus „Anotacijų skaičius pagal lauką ir klasę“ matyti kiekvienos klasės pavyzdžių skaičius.
3. Sąrašą galima filtruoti pagal žymėjimo būseną, tinkamumą mokymui ir repozitoriją, ieškoti pavadinime / aprašyme, rikiuoti nuo naujausių arba seniausių (pagal GitHub sukūrimo datą); rodoma po 25 įrašus puslapyje.
4. Spauskite **Kitas nepažymėtas** arba įrašo pavadinimą. Detaliame puslapyje perskaitykite aprašymą ir pasirinkite:
   - **Tinkamumas mokymui:** Neįvertinta (numatyta) / Tinka mokymui / Netinka mokymui (pvz., funkcijos pasiūlymas ar klausimas);
   - **Kategoriją**, **Sudėtingumą**, **Prioritetą** – neaiškų lauką palikite „Nežinoma / nepažymėta“ (saugoma kaip `NULL`).
5. **Išsaugoti** – lieka tame pačiame įraše; **Išsaugoti ir kitas** – pereina prie kito nepažymėto įrašo. „Kitas nepažymėtas“ praleidžia visiškai pažymėtus ir „Netinka mokymui“ įrašus.

Žymos saugomos tik šios sistemos `github_issues` lentelėje kartu su šaltiniu (`annotation_source = manual`) ir laiku (`annotated_at`); GitHub nekeičiamas. Pakartotinis importas atnaujina tik GitHub duomenis (pavadinimą, aprašymą, etiketes), bet ne žmogaus žymas. Mokymui naudojami tik įrašai, pažymėti „Tinka mokymui“ ir turintys visas tris reikšmes (statistikoje – „Paruošta mokymui“). Klientų pranešimai (`bug_reports`) į mokymo duomenis nepatenka.

## Mokymo duomenų paruošimas ir modelių mokymas (5A–5B)

Šie įrankiai paleidžiami komandinėje eilutėje, ne svetainėje. Visos komandos – **Windows CMD**, projekto kataloge, aktyvavus aplinką (`.venv\Scripts\activate.bat`). Pažymėtos **MOKAMA** – siunčia užklausas į Claude API (tik su `--execute` ir patvirtinimu „taip“); visos kitos nemokamos.

**Kodėl DI žymėjimas.** Rankiniu būdu pažymėti tūkstančius issues per daug laiko, todėl (darbo vadovui pritarus) žymas vieną kartą sugeneruoja Claude modelis (numatytasis – pigiausias `claude-haiku-5-5`). GitHub etiketės nėra patikimos žymos, o DI žymos taip pat gali klysti – todėl:
- **bandomasis rinkinys** (~30 įrašų) – žmogus pažymi, DI pažymi, palyginama → pasirenkamas DI modelis ir matoma faktinė kaina. Šie įrašai **nenaudojami galutiniam vertinimui** (jie panaudoti sprendimui);
- **galutinis testavimo rinkinys** (~120 įrašų, atrenkamas prieš DI žymėjimą, proporcingai pagal projektus) – **niekada nenaudojamas mokymui**. Rankinio žymėjimo atsisakyta, todėl jo etalonas yra Claude žymos (žmogaus žyma, jei yra, turi pirmenybę). Metrikos tada rodo atitikimą DI žymoms, ne žmogaus patvirtintai tiesai; ataskaita tai nurodo. Pilot rinkinyje DI ir žmogaus žymų sutapimas (2026-11-10, 29 įrašai): kategorija 62 %, sudėtingumas 55 %, prioritetas 72 %;
- žmogaus žyma visada turi pirmenybę prieš DI žymą; klasės niekada nepriskiriamos dirbtinai.

### 0. Pasiruošimas

1. `.env` faile: `ANTHROPIC_API_KEY=` (raktas iš console.anthropic.com; Claude Pro prenumerata nėra API kreditas), `AI_TOTAL_BUDGET_USD=10` (bendras DI išlaidų limitas). `GITHUB_TOKEN` palikite tuščią – viešiems issues jo nereikia, rinkimo įrankiai jo pagal nutylėjimą nenaudoja.
2. Atsarginė DB kopija:

```bat
copy data\bakalauras.sqlite3 data\bakalauras.backup.sqlite3
```

### 1. Patikrinti šaltinius (nemokama)

Projektų sąrašas – `tools\sources.json` (13 įvairių sričių projektų: redaktorius, UI biblioteka, duomenų analizė, DB, stebėsena, konteineriai, infrastruktūra, Python, debesų saugykla, paieška, BI). Kiekvieno projekto „bug“ etiketė vadinasi skirtingai, todėl pirmiausia:

```bat
python -m tools.collect --check
```

Eilutės su `!!` – etiketė negrąžina issues arba projektas nepasiekiamas: pataisykite etiketę arba pašalinkite eilutę (`notepad tools\sources.json`) ir patikrinkite dar kartą.

### 2. Rinkimas, filtravimas ir rinkinių atranka (nemokama)

```bat
python -m tools.pipeline
```

Importuoja ~3 000 issues (be autentifikacijos), atmeta dublikatus, per trumpus ir ne klaidų etiketėmis (enhancement, question, duplicate…) pažymėtus įrašus, atrenka testavimo (120) ir bandomąjį (30) rinkinius ir parodo DI žymėjimo kainos įvertį. Jei matote „užklausų limitas“ – GitHub leidžia ~60 užklausų per valandą be paskyros; po valandos paleiskite tą pačią komandą. Rinkimas tęstinis: visiškai surinkti šaltiniai (repozitorija + etiketė) įsimenami DB lentelėje `collection_progress` ir kitą kartą praleidžiami (rodoma „praleistas – jau surinktas“), todėl tęsiama nuo neužbaigto šaltinio, o API užklausos nešvaistomos. Ta pati repozitorija su skirtingomis etiketėmis (pvz. `bug` ir `security`) vedama atskirai. Jei DB buvo sukurta anksčiau (be šios lentelės), šaltinis laikomas surinktu, kai DB jau turi bent `limit` jį atitinkančių issues; esami duomenys nekeičiami ir nedubliuojami. Jei limitą šaltiniui padidinsite `tools\sources.json`, jis bus surinktas dar kartą, o viską iš naujo galima surinkti su `python -m tools.collect --refresh`.

### 3. Pažymėti bandomąjį rinkinį (svetainėje, ~30 įrašų)

`uvicorn app.main:app --reload` → prisijungti → **Mokymo duomenys** → **Kitas nepažymėtas** (pirmiausia siūlo bandomąjį rinkinį; filtras „Žmogaus rinkiniai → Tik bandomasis rinkinys“).

### 4. Bandomasis DI žymėjimas (MOKAMA, apie centus)

```bat
python -m tools.ai_label --subset pilot --limit 40 --max-cost-usd 0.10 --execute
```

```bat
python -m tools.class_report
```

`class_report` parodo DI ir jūsų žymų sutapimą bei **faktinę** vienos užklausos kainą. Jei sutapimas nepakankamas, galima išbandyti kitą modelį (pridėti `--model claude-sonnet-5-5` abiem komandoms) arba patikslinti taisykles (tada keičiama prompt versija; bandomasis rinkinys vis tiek lieka nenaudojamas galutiniam vertinimui).

### 5. Testavimo rinkinio DI žymėjimas (MOKAMA, apie 3 centai)

Rankinis testavimo rinkinio žymėjimas nebereikalingas. Pirmiausia dry-run (nemokama), tada žymėjimas:

```bat
python -m tools.ai_label --subset test --limit 120
```

```bat
python -m tools.ai_label --subset test --limit 120 --max-cost-usd 0.20 --workers 3 --execute
```

### 6. Masinis DI žymėjimas (MOKAMA)

Pirmiausia kainos įvertis pagal faktinę bandomojo paleidimo kainą (nemokama), tada žymėjimas:

```bat
python -m tools.ai_label --subset training --limit 3000
```

Pirmiausia nedidelė partija (kaina ir užklausų limitai), tada likusieji; `--workers` 1–8 (rekomenduojama 3–4). Programa rodo pažangą (pažymėta / liko / likęs laikas):

```bat
python -m tools.ai_label --subset training --limit 100 --max-cost-usd 0.20 --execute
```

```bat
python -m tools.ai_label --subset training --limit 3000 --max-cost-usd 1.50 --workers 4 --execute
```

Jei pasirinkote kitą modelį, pridėkite `--model ...` ir atitinkamai didesnį `--max-cost-usd`. Nutrūkus – paleiskite tą pačią komandą (tęsia nuo nepažymėtų, jau pažymėti neapmokami dar kartą).

### 7. Klasių analizė ir tikslinis papildymas

```bat
python -m tools.class_report
```

Rodo kiekvienos kategorijos, sudėtingumo ir prioriteto klasės mokymo bei testo pavyzdžių skaičių ir trūkumą iki tikslo (numatyta 40). Jei trūksta:

```bat
python -m tools.collect --augment
```

```bat
python -m tools.ai_label --limit 2000 --max-cost-usd 2 --execute
```

```bat
python -m tools.class_report
```

`--augment` importuoja papildomus issues tik iš `tools\sources.json` „augment“ šaltinių trūkstamoms klasėms (pažymimi `source_kind = augmentation`; į bandomąjį ir testavimo rinkinius nepatenka). Klasę vis tiek nustato DI – jei jos pavyzdžių nepadaugėja arba šaltinio nėra (pvz. sudėtingumui), trūkumas lieka ir aiškiai nurodomas ataskaitoje.

### 8. Modelių mokymas ir galutinė ataskaita (nemokama)

```bat
python -m tools.train_models
```

Sukuriami `models\category_label.joblib`, `models\complexity_label.joblib`, `models\priority_label.joblib`, `models\training_report.md` (skaitoma ataskaita: duomenų kilmė, DI metodika ir kaina, klasių pasiskirstymas, accuracy, macro-F1 su 95 % intervalais, kiekvienos klasės precision / recall / F1, klaidų matricos, daugumos klasės baseline, apribojimai) ir `models\training_report.json`. Jei duomenų per mažai, laukas pažymimas `insufficient_data`. Bet kada eigą galima peržiūrėti `python -m tools.check_data`. Apmokyti modeliai ir ataskaitos saugomi GitHub; DB nekeliama.

**DI sąnaudų saugikliai:** dry-run pagal nutylėjimą; `--limit`; šio paleidimo riba `--max-cost-usd`; bendras `AI_TOTAL_BUDGET_USD` (skaičiuojamas iš DB); prieš kiekvieną užklausą tikrinama blogiausio atvejo kaina; faktinė kaina iš API `usage`; netinkamas atsakymas kartojamas daugiausia kartą; po API klaidos sustojama. Kainos įverčiai nėra garantija – patikimiausias yra faktinis bandomojo paleidimo rezultatas.

## Papildomas duomenų importas (5D – atlikto eksperimento atkūrimas)

5D tikslas – gerokai padidinti mokymo rinkinį (≥ 15 000 tinkamų pavyzdžių, ≥ 1 000 kiekvienai kategorijai) ir iš naujo apmokyti **tuos pačius** TF-IDF + LogisticRegression modelius. 5D importas, žymėjimas ir mokymas baigti. Toliau pateikiamos istorinio eksperimento atkūrimo komandos, kurių nereikia vykdyti norint paleisti svetainę. Ankstesnė modelių versija `20261110-143223` yra Git istorijoje.

Kas pakeista infrastruktūroje (naujo įrankio nekurta):
- `tools\sources_5d.json` – 54 šaltiniai (repozitorija + etiketė), suskirstyti pagal kategorijas ir P0 (laukas `hint` tik planavimui; galutinę klasę nustato Claude žymėjimas). Visi patikrinti `collect --check --counts` (2026-11-13); 10 probleminių pašalinta, limitai neviršija faktinio kiekio (limitų suma 40 161);
- vieno šaltinio limitas padidintas nuo 1 000 iki 3 000 (30 puslapių po 100);
- `--check --counts` papildomai parodo bendrą issues skaičių (Search API) ir įspėja, jei jo mažiau nei `limit`;
- prieš importą automatiškai kuriama DB kopija `data\backups\bakalauras-<laikas>.sqlite3` (esamas failas nekeičiamas; išjungti: `--no-backup`);
- `tools.collect --use-token` dabar pats užkrauna projekto `.env` (anksčiau `GITHUB_TOKEN` iš `.env` nebuvo skaitomas, jei DB dar neatidaryta); trūkstant žetono – aiški klaida, o ne tylus perėjimas prie ~60 užklausų per valandą. Pranešime nurodoma, ar naudojama autentifikacija; pats žetonas niekada nerodomas;
- pakartotinis importas **neperrašo** testo, bandomojo ir DI pažymėtų įrašų teksto, o `imported_at` lieka pirmojo importo (pagal jį atskiriami seni ir nauji įrašai); persidengiantys šaltiniai dublikatų nekuria;
- mokymo tekstai, beveik vienodi (kosinuso panašumas ≥ 0,9) testo tekstams, pašalinami iš mokymo (`excluded_test_near_duplicates` ataskaitoje); testo rinkinys nekeičiamas.

Ką paleisti (Windows CMD, projekto kataloge, aktyvavus `.venv`):

```bat
git fetch origin
git checkout main
git pull
copy data\bakalauras.sqlite3 data\bakalauras.backup.sqlite3
```

1. Sukurkite **tik skaitymo** GitHub žetoną be jokių teisių (github.com → Settings → Developer settings → Personal access tokens → Tokens (classic) → nepažymėkite jokių „scopes“) ir įrašykite į `.env`: `GITHUB_TOKEN=ghp_...`. Be žetono limitas ~60 užklausų per valandą, todėl 15 000 issues užtruktų daug valandų; su žetonu – 5 000 per valandą (visam importui reikia ~400 užklausų). Žetonas niekada nerodomas žurnaluose.
2. Patikra (nemokama, nieko neįrašo į DB, ~5 min.):

```bat
python -m tools.collect --sources tools\sources_5d.json --check --counts --use-token
```

Eilutės su `!!` – etiketė neteisinga arba šaltinis nepasiekiamas: pataisykite `tools\sources_5d.json` (`notepad tools\sources_5d.json`) arba pašalinkite šaltinį ir kartokite. Šaltinių sąrašas jau patikrintas 5D metu.
3. Importas (nemokama, tęstinis – nutrūkus paleiskite tą pačią komandą):

```bat
python -m tools.collect --sources tools\sources_5d.json --use-token
```

4. Kokybės patikra, testavimo rinkinio papildymas iki ~1 120 ir DI žymėjimo kainos įvertis (dry-run, API nekviečiamas):

```bat
python -m tools.check_data
python -m tools.pipeline --skip-import --test-size 1120 --test-new-since 2026-11-13
```

(`2026-11-13` – diena, kurią pradėtas 5D importas; naudokite pirmo importo datą.) Testo rinkinys papildomas ~1 000 įrašų, atrenkamų atsitiktinai (su seed, proporcingai pagal repozitorijas) **tik iš nuo tos datos importuotų, dar nepažymėtų** įrašų – seni mokymui naudoti įrašai į testą nepatenka. Senieji 120 testo ir 30 bandomojo įrašų nekeičiami. Be `--test-new-since` esamo testo rinkinio didinti atsisakoma. Dėl to retų kategorijų (dokumentacija, saugumas) teste gali būti per mažai pavyzdžių; papildomas balansuotas testas nėra įgyvendintas.

5D žymėjimas ir mokymas atlikti. Kartojant eksperimentą mokamas žymėjimas leidžiamas tik naudotojui patvirtinus biudžetą.

## Automatinė klasifikacija svetainėje (5C)

Pateikus klaidą viešoje formoje (`/report`), svetainė išsaugo pranešimą ir iškart paleidžia tris vietinius modelius (`models/category_label.joblib`, `complexity_label.joblib`, `priority_label.joblib`, sukurti `python -m tools.train_models`). Kiekvieno lauko prognozė išsaugoma SQLite lentelėje `prediction_runs` (prognozuota reikšmė, modelio įvertis, ar rekomenduojama peržiūra, metodas, modelio versija, laikas). Žmogaus patvirtintos žymos (`bug_reports.category_label` ir kt.) **niekada neperrašomos**. Klientas mato tik patvirtinimą, o ne prognozes.

### Klasifikacijos peržiūra ir patvirtinimas (galutinė 6E realizacija)

- **Administratorius:** puslapiuose `/dashboard` ir `/dashboard/reports/{id}` mato visas klaidas, automatinę prognozę bei žmogaus patvirtintas reikšmes; gali patvirtinti / koreguoti klasifikaciją ir klasifikuoti iš naujo. Pakartotinis automatinis klasifikavimas žmogaus žymų nekeičia.
- **Programuotojas:** `/developer/dashboard` mato tik savo specializacijų klaidas. Visą klasifikaciją (kategoriją, prioritetą, sudėtingumą) gali patvirtinti / taisyti tik **savo prisiimtai** klaidai (`/developer/reports/{id}`); neprisiimtai klaidai gali pataisyti tik kategoriją su priežastimi. Svetimų kategorijų klaidos neprieinamos.
- **Patvirtinimas:** forma užpildoma žmogaus reikšmėmis, o jei jų nėra – galiojančiomis modelio prognozėmis. Leidžiama patvirtinti nieko nekeičiant. Įrašai saugomi `classification_confirmations` ir veiksmų istorijoje. Pakeitus kategoriją programuotojui priskyrimas panaikinamas ir klaida perskirstoma; prioritetą / sudėtingumą pakeitus priskyrimas išlieka. Tas pats patvirtinimas be pakeitimų istorijos nedubliuoja.
- **Klasifikacijos būsena „Patvirtinta“** remiasi žmogaus reikšmėmis ir aktualiu patvirtinimo įrašu; vėliau pakeitus kategoriją atitinkamai grąžinama „Laukia patvirtinimo“.
- **Įverčiai ir modelio versija:** pasiekiami techninės informacijos bloke; modelio `predict_proba` reikšmė nėra kalibruota teisingumo tikimybė.

### Lietuviškas tekstas (5C)
Modeliai mokyti anglų kalba, todėl prieš prognozę tekstas aptinkamas ir, jei lietuviškas, išverčiamas **vietiniu žodynu** (`app/services/lt_translation.py`: ~230 programinės įrangos terminų kamienų, frazės, be mašininio vertimo modelio). Anglų tekstas neverčiamas. DB originalus pavadinimas ir aprašymas nekeičiami; vertimas naudojamas tik modelio įvesčiai, o kalba ir būdas išsaugomi `prediction_runs.input_language / translation_method`. Papildomų paketų, atsisiuntimų ar papildomos atminties nereikia (veikia Windows). Pasirinkta žodynas, o ne vertimo modelis (pvz. Marian/NLLB – šimtai MB ir `torch`), nes projekto priklausomybių rinkinys liktų tas pats, o rezultatas deterministinis.
**Apribojimai:** vertimas žodynu nėra pilnas vertimas – atpažįstami tik žinomi terminai. Jei atpažinta mažiau nei 3 terminai, prognozė žymima „apytiksle / nepatikima“ (visada rekomenduojama peržiūra). Ne lietuvių ir ne anglų kalbos nepalaikomos. Vertinimas mano paties sukurtais pavyzdžiais (autorius tas pats kaip žodyno, žymas parinkau pats, imtys mažos): 38 lietuviški pavyzdžiai – kategorijos sutapimas su laukiama 0.18 be vertimo → 0.82 su žodynu; 12 laisvos formos kontrolinių – 0.17 → 0.50. Tai rodo, kad žodynas padeda, bet neįrodo tokio paties tikslumo realiems naudotojų tekstams; sudėtingumo prognozės nepagerėjo.

Svarbu:
- **Modelio įvertis nėra tikimybė ir negarantuoja tikslumo.** Tai didžiausia `predict_proba` reikšmė, kalibracija netikrinta. „Rekomenduojama peržiūra“ rodoma, kai įvertis žemesnis už lauko slenkstį (kategorija 0.40, sudėtingumas 0.60, prioritetas 0.60; `REVIEW_THRESHOLDS` faile `app/services/prediction_service.py`). Slenksčiai parinkti pagal 112 testo įrašų su Claude žymomis, todėl yra orientaciniai.
- **Modelių kokybė** (testas, etalonas – Claude žymos, ne žmogaus): macro-F1 kategorija 0,6222, sudėtingumas 0,6914, prioritetas 0,4820 (`models/training_report.md`). Prognozės yra rekomendacijos ir dažnai klysta, todėl jas turi peržiūrėti programuotojas. Prioriteto modelio `P0_critical` klasė yra mokymo rinkinyje, bet galutiniame 901 įrašo DI etalono teste P0 F1 = 0 (tik 2 P0 pavyzdžiai).
- **Jei modelių failų nėra arba jų nepavyksta įkelti** (pvz. kita scikit-learn versija), pranešimas vis tiek išsaugomas, o detalių puslapyje rodoma aiški priežastis ir komanda `python -m tools.train_models`. Svetainė veikia toliau.
- Modelių katalogas keičiamas per `MODELS_DIR` (`.env`). Modelių failai įkeliami tik iš šio vietinio katalogo (joblib naudoja pickle – nenaudokite svetimų failų).

Greita patikra administratoriaus aplinkoje: paleiskite `uvicorn app.main:app --reload`, atidarykite http://127.0.0.1:8000/report, pateikite klaidą (pvz. pavadinimas „Login button does nothing“, aprašymas anglų kalba), prisijunkite ir atidarykite `/dashboard` bei pranešimo detales.

## Saugumas ir apribojimai

- Pradinė versija skirta vietiniam akademiniam prototipui, vienai organizacijai. Vieša forma priima pranešimus be paskyros, o visi kiti puslapiai reikalauja prisijungimo (automatinis testas tikrina, kad kiekvienas ne viešas maršrutas be prisijungimo nukreipiamas į `/login`), administravimo puslapiai – `admin` rolės.
- Sesija saugoma pasirašytame (HMAC-SHA256) `HttpOnly`, `SameSite=Lax` slapuke be serverio pusės saugyklos: atsijungus slapukas ištrinamas naršyklėje, bet jei kas nors būtų jį pavogęs anksčiau, jis galiotų iki 8 val. pabaigos (arba kol nepakeistas slaptažodis / `SESSION_SECRET_KEY`).
- Slaptažodžio spėjimų ribojimas (6A) laikomas serverio atmintyje: jis išsivalo perkrovus serverį ir neveikia tarp kelių procesų. Registracijos dažnis neribojamas. Prieš viešą diegimą tai reikėtų sustiprinti.
- GitHub prieigos žetonas, jei reikalingas, pateikiamas per aplinkos kintamąjį GITHUB_TOKEN; jo negalima įrašyti į kodą, duomenų bazę, žurnalus ar Git istoriją.
- Sistema nekeičia GitHub Issues, jų etikečių ar priskirtų programuotojų.
- Kategorijos, prioritetas ir sudėtingumas yra rekomendacijos, o ne automatiškai patvirtinti faktai.

## Apmokyti modeliai repozitorijoje
`models/*.joblib` (modelio versija `20261113-125330`) ir `models/training_report.*` įkelti į Git, kad projektą būtų galima tęsti be ZIP failų. Failai priklauso nuo scikit-learn versijos; jei jų nepavyksta įkelti, permokykite: `python -m tools.train_models`. `joblib` naudoja pickle – nenaudokite svetimų modelių failų. SQLite duomenų bazė (`data/`) į Git **neįkeliama**.

## Galutinės versijos patikrinimas ir demonstravimas

- **Gynimo scenarijus:** svečias pateikia klaidą → administratorius mato klasifikaciją / statistiką → pagal kategoriją klaida pasirodo programuotojo eilėje → programuotojas ją prisiima, patvirtina ar pataiso klasifikaciją, pakeičia būseną, parašo vidinį komentarą → administratoriaus ir programuotojo detalėse matoma veiksmų istorija; testuotojas mato tik savo pranešimų būsenas.
- **Aplinka:** `python -m venv .venv`, `python -m pip install -r requirements.txt`, nukopijuoti `.env.example` į `.env`, sugeneruoti prisijungimo konfigūraciją su `python -m app.auth`; paleisti `python -m uvicorn app.main:app --reload`. Pirmąjį administratorių pagal poreikį sukurti `python -m tools.users bootstrap-admin`.
- **Testai:** `python -m pytest`. Paskutinio 6E PR (#18) autoriaus ataskaitoje nurodyta `690 passed`; ši dokumentų užbaigimo šaka testų neperleidžia. Prieš gynimą rekomenduojama paleisti visą rinkinį savo kompiuteryje.
- **Svarbu:** `data/` SQLite DB, `.env`, prieigos raktai ir virtuali aplinka neįtraukiami į Git. Vietinė DB kopijuojama atskirai; per `git pull` jos nepakeisti ar neištrinti. Naudokite tik patikimus `models/*.joblib` failus.
- **Ribos:** akademinis prototipas vienai organizacijai, ne viešam produkciniam diegimui be papildomos saugumo ir našumo patikros. Registracijos spartos ribojimo, el. pašto slaptažodžio atkūrimo, kelių organizacijų bei realaus laiko pranešimų nėra.
- **Vertinimo šaltinis:** [`models/training_report.md`](models/training_report.md) ir [`models/training_report.json`](models/training_report.json); rezultatai apskaičiuoti nuo DI žymų, ne nuo nepriklausomo žmogaus etalono.
