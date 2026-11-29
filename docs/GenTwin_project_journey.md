# GenTwin: idea se final tak, step by step

**Project:** GenTwin — Caterpillar 3406C generator sets ki predictive maintenance (digital twin + AI + web platform)
**Final Year Project:** BS Computer Science, Bahria University Islamabad · **Student:** Huzaifa Abbas (2 logon ki team)
**Supervisor:** Dr. Arif Ur Rahman · **Yeh file:** 20 Nov 2026 tak ka poora safar, aasan Roman Urdu mein

> Har number is file mein kisi script ke output se liya gaya hai. Poori English detail:
> `docs/twin_setup_summary.md` (progress log), `docs/model_comparison.md`, `docs/model_metrics_detailed.md`.
> Isi file ka English version (thesis ke liye): `docs/GenTwin_project_journey_EN.md`.

---

## Hissa 1: Masla aur idea

### 1.1 Masla kya tha?
Hospitals, factories, data centres aur jahazon mein diesel generators hote hain. Agar generator achanak kharab ho
jaye to bara nuqsan hota hai. **Predictive maintenance** ka matlab hai: kharabi hone se **pehle** pata chal jaye,
taa ke technician waqt par pahunch sake.

### 1.2 Hamari mushkil
- Hamare paas **koi generator nahi** tha, aur **koi budget nahi** tha.
- Is engine (Caterpillar 3406C) ka **koi public fault data nahi** tha. AI ko seekhne ke liye "kharab generator"
  ke misaal chahiye hote hain, jo humare paas nahi the.

### 1.3 Hamara hal: digital twin
Humne public data se generator ka ek **"digital twin"** banaya: ek computer model jo physics ke usoolon par
batata hai ke generator har load par kya readings dega.
1. Twin ko asli data (jahaz ka logbook) se **check** kiya.
2. Twin mein **10 kharabiyan (faults)** dalein aur unka data banaya (labelled dataset).
3. Us data par **AI models** train kiye.
4. AI ko **asli jahaz ke logbook** par chala kar dekha.
5. Ek **web platform** banaya (supervisor ka idea): manager aur technician roles, Normal / Warning / High /
   Critical status, technician ki recommendation, aur technician ki report se AI ko feedback (closed loop).

Isay **grey-box** model kehte hain: physics (white box) + data se tuning (black box).

### 1.4 Pehle defense panel ke teen sawal, aur hamara jawab
| Panel ne kya manga | Humne kya kiya |
|---|---|
| Ek khaas generator model | Caterpillar 3406C (asli jahaz ARC Gloria par lage hue) |
| Asli dataset ka jawab | ARC Gloria ka asli logbook 2021–2025 + Aalto ka asli fault data |
| Model training | 10 faults ka dataset, AI training, 8 models ka muqabla |

---

## Hissa 2: Data kahan se aaya (sab public)

| Source | Kya hai | Hum ne kis kaam mein liya |
|---|---|---|
| **ARC Gloria logbook** (zenodo.org/records/18307281) | Colombian training ship ke 2 Caterpillar 3406C generators (port, starboard), 2021–2025, har ghante haath se likhi gauge readings | Twin ki tuning (port 2021), check (port 2023–25), doosre generator par test (starboard), AI ka real-data test |
| **Aalto Marine Engine Fault Dataset** (zenodo.org/record/19857425) | Finland ki university ka test-bench engine, 5 kharabiyan jaan boojh kar paida ki gayi | Faults ki direction aur size check karna (validation L3) |
| **Caterpillar spec sheets** LEHM1609, LEHM1604, LEHM5121 + 8 industrial sheets | Company ke apne fuel aur heat ke numbers | Fuel model aur heat split |
| ARC Gloria 1 Hz sensor data | Har second ka data (Sep–Dec 2025) | Abhi use nahi kiya (is mein load/kW nahi) — future work |

---

## Hissa 3: Data ko samajhna (Step 0 se 6)

**Step 0 — Spec sheets.** LEHM1609 main sheet bani (60 Hz, 1800 rpm, 260 ekW). Efficiency 75–100% load par
lagbhag 36–38%, 25% load par 28–31%.

**Step 1 — Logbook ki dictionary.** Har ghante 18 columns: load (kW), RPM, frequency, current, exhaust, coolant,
oil temperature, oil pressure, fuel pressure, battery voltage, wagera. **Load = twin ka input**, baqi = check
karne wale targets. Fuel, boost pressure, vibration log **nahi** hote.

**Steps 2–4 — Logbook saaf kiya.** 16,182 rows; 214 ghalat rows (2.4%) hataye (jaise RPM 80002, oil 959 °C —
typing ki ghaltiyan). **8,845 saaf rows** bache. Ahem baatein jo mili:
- Generators **kam load** par chalte hain: aksar 75–150 kW (rating ka 29–58%).
- `Air_Temp` asal mein mahol ka temperature nahi, balke **charge-air** (engine mein jane wali hawa) lagta hai
  (taqreeban 81 °C).
- Exhaust gauge 5–10 °C ke qadmon mein parha jata hai, is liye 3–5 °C se kam ghalti mumkin hi nahi.
- Data ko pehle hi baant diya, taa ke tuning aur checking mix na hon:

| Hissa | Rows | Kaam |
|---|---|---|
| Port 2021 | 1,351 | Sirf tuning |
| Port 2023–2025 | 4,289 | Check (isi generator ke baad ke saal) |
| Starboard, saare saal | 3,205 | Check (doosra generator, twin ne kabhi nahi dekha) |

**Step 5 — 1 Hz data.** Is mein load nahi, is liye abhi kaam ka nahi; future work.

**Step 6 — Aalto fault data.** Air filter, injector, turbo, charge-air cooler, pump cavitation ke asli tajurbe.
Pata chala ke air filter ki kharabi se boost pressure girta hai aur exhaust garam hota hai — lekin itna kam ke
**logbook gauge par nazar nahi aata**. Isi se baad mein "sensor recommendation" ka idea nikla.

---

## Hissa 4: Digital twin banana (4 modules)

Har module ke liye: pehle model, phir sirf tuning data par fit, phir aise data par check jo kabhi nahi dekha.

| Module | Kya karta hai | Check | Nateeja |
|---|---|---|---|
| **1. Fuel** (`twin/engine.py`) | Load se fuel ka hisaab (friction, efficiency) | LEHM5121 sheet jo fitting mein nahi li | Sab se bari ghalti **4.6%** (had 5%) ✅ |
| **2. Heat split** (`twin/heat.py`) | Fuel ki energy kahan jati hai: exhaust, coolant, surface, aftercooler | 1500 rpm wali 5 sheets | Sab se bari ghalti fuel energy ka **1.3%** (had 2%) ✅ |
| **3. Temperatures** (`twin/temperatures.py`) | Exhaust, coolant, oil ka temperature | Port 2023–25 (4,289 readings) | Ghalti (RMSE): exhaust **16.7**, coolant **2.3**, oil **3.1** °C (had 18 / 2.7 / 3.5) ✅ |
| **4. Electrical** (`twin/electrical.py`) | Current aur frequency | Port 2023–25 + starboard | Current **11.6 A** (seedhi line ka best 11.5 A), frequency **0.09 Hz** ✅ |

Starboard (doosra generator) par ek dafa gauge offset theek karne ke baad temperatures 20.0 / 3.6 / 3.6 °C —
isay "transfer result" kaha, pass nahi.

**Sab modules mila kar = healthy twin** (`twin/simulate.py`): kisi bhi load par batata hai ke sehatmand generator
ki har gauge kya parhegi.

---

## Hissa 5: Kharabiyan (faults) aur dataset

### 5.1 Das faults
Har fault twin ka ek physical hissa badalta hai, severity 0 se 1 tak. Health class:
**Normal** (0), **Warning** (1/3 se kam), **High** (2/3 se kam), **Critical** (2/3 ya zyada).
Critical kahan se shuru ho, yeh published limits se tay kiya (jaise air filter 5.0 kPa, exhaust back pressure 6.7 kPa,
coolant 95 °C, oil pressure 40 psi).

| Code | Fault | Code | Fault |
|---|---|---|---|
| AF | Air filter clogging | OILC | Oil cooler fouling |
| INJ | Injector wear | OILP | Lube oil pressure loss |
| TC | Turbocharger / exhaust restriction | FUELF | Fuel filter clogging |
| CAC | Charge-air cooler fouling | BATT | Battery charging failure |
| COOL | Cooling-water pump / heat exchanger | SENS | Gauge drift |

### 5.2 Asli engine se check (validation L3)
Twin ke faults ko Aalto ke asli tajurbon se milaya: **32 me se 32** muqablon mein direction sahi (upar/neeche),
size ka ratio median 0.73. ✅

### 5.3 Kaunsa fault kaunsi gauge par dikhta hai (detectability)
- Logbook gauges par **dikhte hain:** CAC, COOL, OILP, FUELF, BATT, gauge drift.
- **Nahi dikhte:** air filter, injector, turbo (aur oil cooler / oil gauge drift sirf lambe trend se).
- **3 extra sensors** lagane se (fuel flow meter, exhaust thermocouple, boost gauge) air filter, injector, turbo
  bhi dikhne lagte hain. Yeh platform mein "kaunsa sensor lagayein" ki salah ban gaya.

### 5.4 Dataset kaise bara hua
| Version | Episodes (har ek 300 readings) | Readings | Kyun |
|---|---|---|---|
| v2 (Oct 2026) | 460: 60 healthy + 40 per fault | 138,000 | Pehla dataset |
| v3 (17 Nov) | 600: +140 healthy | 180,000 | False alarm ko 15 ki jagah 50 healthy machines par naapna |
| **v4 (19 Nov)** | **1,900: 400 healthy + 150 per fault** | **570,000** | Zyada training data aur 3 guna bara test set |

Har version mein purane episodes bilkul waise hi rahe (alag seeds: 2026, 2027, 2028), taa ke muqabla saaf ho.

---

## Hissa 6: AI models

### 6.1 Features (physics se)
Har gauge ke liye: **asli reading − healthy twin ki reading** (residual). Phir pichli 24 aur 6 readings ka average,
phailaav, shuru se tabdeeli, aur trend. Sirf **pichli** readings use hoti hain, future ki kabhi nahi.

### 6.2 Teen models
1. **Health class** — Normal / Warning / High / Critical
2. **Fault type** — 10 me se kaunsa fault (High se aage)
3. **Time to Critical** — kitne ghante baad Critical hoga

Har model do tarah: sirf logbook gauges, aur logbook + 3 sensors. Episodes ka 75% training, 25% test (test kabhi
training mein nahi gaya).

### 6.3 Pehla version (laptop, 18 Oct 2026, dataset v2, HistGradientBoosting)
Health 0.62 / 0.80 balanced accuracy, fault type 0.67 / 0.95.

---

## Hissa 7: Doosre PC par sab check kiya (17 Nov 2026)

Office PC par Python 3.12, Git aur libraries install kiye, aur scripts 00 se 12 dobara chalaye:
- Modules 1–4, faults aur v2 AI ke **saare numbers laptop se har digit tak same** aaye. ✅ (Reproducible.)
- Saved models scikit-learn **1.4.2** se bane the; naya version unhein khol nahi sakta tha → version pin kiya.
- Platform ke 30 automated checks (login, har page, alerts, technician bhejna, report, repair) pass.

**Ghaltiyan jo mili aur theek ki:**
1. **Early warning ka hisaab:** fault shuru hone se **pehle** ka alarm bhi "early warning" gina ja raha tha (51 me
   se 3 episodes). Ab woh false alarm gina jata hai.
2. Platform ke kuch pages ghalat number par crash hote the (error 500) → theek.
3. Ek code comment mein ghalat number tha → theek.
4. Docs ka demo-check purana tha (GEN-04 ka ghalat alert 7 July ko) → asal halat likhi.

---

## Hissa 8: AI v3 — imaandar hisaab aur behtar alarm rule (17 Nov)

- **Alarm rule validation par chuna gaya** (training ka 25%), test par kabhi nahi. 25 rules try kiye:
  "AI ko X% yaqeen ho ke High/Critical hai, lagatar N readings".
- Usool pehle se tay: sab se kam false alarms, aur ek din pehle wali warning 5 points se zyada na gire.
- Nateeja: false alarms bohat kam, warning thori der se — yeh **trade-off** hai aur docs mein khul kar likha.
- Platform har generator ke liye yahi rule use karta hai.

---

## Hissa 9: Dataset v4 aur dobara training (19 Nov)

Dataset 3 guna (1,900 episodes). Test set ab **181 episodes jo Critical tak jate hain, 100 healthy, 380 faulty**.
Lagbhag har number behtar hua. Lekin naya model **asli logbook par zyada sensitive** nikla (alarms 7 → 17) —
asli data ke labels nahi, is liye isay "open point" likha.

---

## Hissa 10: 8 models ka muqabla (19 Nov)

### 10.1 Kaise (usool pehle se tay)
- 8 models: Logistic Regression, Random Forest, Extra Trees, HistGradientBoosting, LightGBM, XGBoost, MLP, 1D-CNN.
- Har model ko **barabar mauqa**: 6 settings × 5-fold GroupKFold, sirf training episodes par.
- Winner = sab se zyada balanced accuracy. 0.01 ke andar = barabar; phir Critical recall, phir kam false alarms,
  phir speed.
- Test set sirf aakhir mein, **ek dafa**.

### 10.2 Raat bhar chalne wala system
Run bohat lamba tha, is liye `RUN_MODEL_COMPARISON.bat` banayi: double-click se chalti hai, internet nahi chahiye,
PC ko sleep se rokti hai, crash par khud dobara chalti hai, aur har fold ke baad nateeja save karti hai. Asal run
14:54 par shuru hua, beech mein ruka, 16:49 par **wahin se dobara chala**, 21:28 par mukammal (480 tajurbe).

### 10.3 Nateeja (test balanced accuracy)
| Model | Logbook | +3 sensors |
|---|---|---|
| **XGBoost** | **0.652** | **0.836** |
| Random Forest | 0.649 | 0.833 |
| LightGBM | 0.650 | 0.834 |
| Extra Trees | 0.644 | 0.822 |
| HistGradientBoosting | 0.646 | 0.831 |
| 1D-CNN | 0.619 | 0.798 |
| MLP | 0.604 | 0.804 |
| Logistic Regression | 0.496 | 0.697 |

- **Logbook winner: XGBoost** (cross-validation 0.657; barabar models mein Critical recall sab se zyada, 0.726).
- **+3 winner (usool ke mutabiq): Random Forest** (0.835; XGBoost 0.836 se sirf 0.001 peeche, lekin Critical recall
  0.949 sab se zyada). Random Forest bohat bhaari hai (35.6 min training, 100 MB file).
- **Teen sabaq:** (1) tree models aapas mein lagbhag barabar; (2) deep learning (MLP, CNN) 0.04–0.06 peeche;
  (3) **sensors model se zyada ahem** — 3 sensors se har model +0.18.

### 10.4 Deep learning kyun peeche raha?
Data table jaisa hai (har ghante 10 gauges, ya 3 sensors ke saath 13), physics features pehle hi bana diye, classes tez "seemaon" se bani
hain, aur 1,420 training episodes deep learning ke liye kam hain. Imaandari: har model ko sirf 6 settings mili,
CNN sirf CPU par chala — zyada tuning se farq kuch kam ho sakta hai, lekin barabar shart par trees saaf behtar.

---

## Hissa 11: Tafseeli accuracy, precision, recall, F1 (20 Nov)

Naya script `09d_model_metrics.py`: saare 8 models ke confusion matrix aur har class ka precision / recall / F1
(kuch dobara train nahi hota). Sab se ahem baat: logbook par XGBoost jo **1,729 Critical readings ko Normal**
kehta hai, woh **saari** air filter (746), injector (723) aur turbo (260) ki hain — wahi faults jo logbook par
nazar nahi aate. 3 sensors ke saath ek bhi Critical reading Normal nahi kehlaati.

---

## Hissa 12: Platform par XGBoost (20 Nov) — aakhri model

Student ne dono sensor sets ke liye **XGBoost** chuna (+3 par Random Forest ke barabar, lekin 10 guna tez aur
halka). `twin/ml.py` mein laga, training dobara (28 minute), demo test.

### 12.1 Aakhri test nateeje (144,000 test readings)
| | Logbook gauges | Logbook + 3 sensors |
|---|---|---|
| Accuracy | 0.683 | 0.811 |
| **Balanced accuracy** | **0.652** | **0.836** |
| Macro precision / recall / F1 | 0.711 / 0.652 / 0.663 | 0.856 / 0.836 / 0.836 |
| Critical precision / recall | 0.722 / 0.703 | 0.955 / 0.934 |
| Warning recall (sab se kamzor class) | 0.373 | 0.556 |
| Fault type pehchanna (balanced accuracy) | 0.731 | 0.976 |
| Critical tak ka waqt, ausat ghalti | 52.1 readings (andaze wala 64.5) | 41.8 readings |

### 12.2 Pehle se warning (181 episodes jo Critical tak jate hain)
| System | Critical se pehle | Ek din pehle | Healthy par false alarm (100 me se) |
|---|---|---|---|
| Gauge alarms (jahaz ki normal range) | 30% | 22% | 7 |
| **AI, logbook (tuned rule)** | **75%** | **70%** | **2** |
| **AI, logbook + 3 sensors** | **99%** | **94%** | **2** |

Purane model (HistGradientBoosting v4) se: health 0.638 → 0.652, Critical recall 0.661 → 0.703, ek din pehle
warning 65% → 70%. Purane models `models/backup_hgb_v4/` mein mehfooz hain.

### 12.3 Asli jahaz (ARC Gloria) par
75% Normal, 20% Warning, 5% High/Critical; 8,845 asli readings par **15 alarms** (tuned rule). Zyada flags August
mein (garmi ka mausam — twin mein samandar ke paani ka temperature nahi). Starboard 2025 ka oil pressure asal mein
kai dafa 40–42 psi tak gira (26 readings) — AI ne isay oil-pressure loss ki taraf ishara kiya. **Yeh technician ke
liye ishara hai, pakki tashkhees nahi.**

---

## Hissa 13: Web platform

`python scripts\12_run_platform.py` → http://127.0.0.1:5000 (manager / manager123, technician: ali / tech123).

- **Manager:** fleet view (annunciator panel), alerts, technician chunna, logbook, reports, simulation.
- **Technician:** apne jobs, logbook, jo mila us ki report.
- **Demo fleet:** 6 generators — ARC-P aur ARC-S (asli logbook, July–Sep 2025, ghante ba ghante), GEN-03 se GEN-06
  (twin se simulate; teen mein fault paida hota hai, ek sehatmand). Demo clock manager aage barhata hai.
- **Alert:** AI ka tuned alarm rule poora ho to alert khulta hai.
- **Technician recommendation (100 mein se):** skill 40, availability 20, kaam ka bojh 15, faasla 15, tajurba 10.
- **Closed loop:** technician batata hai "AI sahi tha / doosra fault / koi fault nahi" → label ban kar save hota hai
  (CSV download), retraining ke liye.
- **Demo check (XGBoost):** GEN-04 (oil cooler) 12 July 23:00, GEN-03 (pump) 13 July 00:00, GEN-05 (air filter)
  13 July 03:00 — sahi fault, Critical se 3–4 din pehle. 30 checks pass.

---

## Hissa 14: Hadein jo hum khud batate hain

1. AI ne kharabiyan **twin se** seekhi, asli kharab generators se nahi (asli labels mojood nahi).
2. Logbook gauges par air filter, injector, turbo **nazar nahi aate** — koi model yeh nahi bana sakta; 3 sensors hal hain.
3. **Warning class kamzor** hai (logbook recall 0.37): chhota fault gauge ki aam ghalti jitna hota hai.
4. Asli logbook par flags **ishare** hain, tashkhees nahi; garmi ke mausam ka asar twin mein nahi.
5. Twin ek engine model aur 1800 rpm ke liye hai; Aalto alag engine hai, is liye sirf direction aur andaza.
6. Tuned alarm rule = kam false alarm, lekin warning thori der se (trade-off).

---

## Hissa 15: Panel ke mumkin sawal (chhote jawab)

- **Data kahan se?** — Public: Caterpillar sheets, ARC Gloria ka asli logbook, Aalto ka asli fault data.
- **Twin sahi kaise pata?** — Har module aise data par check kiya jo tuning mein nahi tha; sab targets pass.
- **AI ka test fair kaise?** — Episode ke hisaab se 75/25 split; settings validation par; test sirf ek dafa.
- **Kaunsa model aur kyun?** — 8 models barabar shart par; XGBoost logbook par best, +3 par barabar aur halka.
- **Deep learning kyun nahi?** — Try kiya; 4–6 points peeche, zyada false alarms; table data par trees behtar.
- **Asli data par kaam karta hai?** — 75% readings Normal, kuch flags garmi ke mausam mein, aur oil pressure ka ek
  asli ishara; labels nahi, is liye accuracy nahi naap sakte — yahi closed loop ka maqsad hai.

---

## Hissa 16: Files aur chalane ki tarteeb

```
python scripts\00_check_setup.py        # sab files aur libraries check
python scripts\03_calibrate_fuel.py     # Module 1
python scripts\04_heat_split.py         # Module 2
python scripts\05_temperatures.py       # Module 3
python scripts\06_electrical.py         # Module 4
python scripts\07_faults_check.py       # faults + Aalto check
python scripts\08_generate_dataset.py   # dataset v4 (570,000 readings)
python scripts\09_train_models.py       # XGBoost training (~28 min office PC)
RUN_MODEL_COMPARISON.bat                # 8 models ka muqabla (raat bhar, office PC)
python scripts\09d_model_metrics.py     # precision / recall / F1 / confusion matrix
python scripts\10_apply_to_arc.py       # asli logbook par AI
python scripts\11_setup_platform.py     # demo database
python scripts\12_run_platform.py       # platform
```

Ahem documents: `docs/twin_setup_summary.md` (poora log), `docs/model_comparison.md`,
`docs/model_metrics_detailed.md`, `docs/figures/` (saare graphs), `requirements-lock.txt` (library versions).

---

## Hissa 17: Waqt ki tarteeb (timeline)

| Tareekh | Kya hua |
|---|---|
| Oct 2026 (laptop) | Data samjha, twin ke 4 modules, 10 faults, dataset v2 (17 Oct), AI ka pehla version (18 Oct), platform |
| 17 Nov 2026 | Office PC par sab reproduce, ghaltiyan theek, AI v3 (imaandar early warning, validation rule) |
| 19 Nov 2026 | Dataset v4 (570,000 readings), 8 models ka muqabla (raat bhar run) |
| 20 Nov 2026 | Tafseeli metrics, platform par XGBoost |
| 29 Nov 2026 | Dost ka Next.js frontend + naya backend + XGBoost: poora platform (Hissa 18) |

## Hissa 18: Poora platform — dost ka frontend + asal backend + AI (29 Nov 2026)

Dost ne Next.js frontend banaya tha (manager aur technician ke 30 pages), lekin us mein sab kuch **nakli** tha: data
browser ke andar, "AI" random, faults hamare nahi. Ab:
- **Backend** (`backend/`, Flask + SQLite): login, generators, faults, work orders, technicians, parts, notifications —
  sab server ke database mein; usool server par (sirf manager assign kare, technician sirf apna kaam).
- **Asal AI:** har nayi reading par digital twin + XGBoost; alarm rule poora ho to **fault khud banta hai**.
- **Asal data:** ARC-P / ARC-S par jahaz ka asli logbook, GEN-03…06 twin se.
- **Closed loop:** "Fault rectified" par AI alert band, AI dobara seekhta hai, twin ka fault theek, label save.
- **Naye pages:** *AI Model* (asal accuracy, precision, recall, F1, confusion matrix) aur *Simulation*.
- **Test:** backend ke 22 checks pass; browser mein manager aur technician dono ka poora flow chala; AI ne wohi 3 faults
  pakre jo pehle platform ne (GEN-04 12 July, GEN-03 aur GEN-05 13 July).
- **Chalana:** `START_GENTWIN.bat` (tafseel: `docs/GenTwin_full_platform.md`).

## Aage kya baqi hai
1. Har module ko achhi tarah samajhna (MCQ ke saath) aur panel ke sawalon ki tayyari.
2. Thesis ke chapters, defense slides aur 5 minute ka demo script.
3. Future work: technician labels se dobara training; twin mein samandar ke paani ka temperature; 1 Hz data.
4. **Zaroori:** supervisor ko aur thesis mein batana ke kaam mein **AI (Claude) ki madad** li gayi.
