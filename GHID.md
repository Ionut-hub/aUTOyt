# aUTOyt – ghid de pornire (pas cu pas)

Ce face sistemul, singur, de 2 ori pe zi:
1. Se uită ce video-uri merg cel mai bine pe canalul tău (YouTube Analytics). Dacă nu ai date, ia ce e în trend pe YouTube.
2. Claude alege un subiect nou de documentar/poveste și scrie: scenariul (15–20 min), scenariul Short-ului, titlul, descrierea (fără capitole, fără surse) și hashtag-urile.
3. Vocea: voce feminină caldă în engleză (Microsoft „Ava”, gratuită). Opțional ElevenLabs pentru o voce și mai bună.
4. Imagini: filmări reale HD de pe Pexels (gratuite, fără probleme de copyright), montate cinematic.
5. Muzică de fundal care se lasă mai încet când vorbește vocea + efecte (whoosh între capitole, impact la început).
6. Video lung fără text pe ecran. Short vertical cu subtitrări mari, care spune că video-ul complet e pe canal și cere like și subscribe.
7. Urcă ambele pe YouTube cu setările tale, programate să apară exact la **05:00** și **17:00** ora Italiei.

**Actualizare:** nu mai ai nevoie de cheie Anthropic și nici de Pexels. Scenariile le scrie Claude printr-o sarcină programată (01:41 și 13:41), iar imaginile sunt istorice, din domeniul public (Wikimedia Commons), animate cu mișcare lentă de cameră. Pașii 1 și 2 de mai jos sunt opționali. Secretele obligatorii în GitHub: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

---

## Pasul 1 – Cheia Claude (Anthropic)
1. Intră pe https://console.anthropic.com și fă-ți cont.
2. **Billing** → adaugă card și pune credit (ex. 20 $).
3. **API Keys** → **Create Key** → copiază cheia (începe cu `sk-ant-`). O păstrezi pentru Pasul 5.

Cost estimat: ~0,30–0,60 $ pe rulare, adică ~20–35 $ pe lună pentru 2 video-uri pe zi.

## Pasul 2 – Cheia Pexels (gratuită)
1. Intră pe https://www.pexels.com/api/ → **Get Started** → fă-ți cont.
2. Copiază **API Key**.

## Pasul 3 – Accesul la YouTube (cel mai lung pas, ~10 minute)
1. Intră pe https://console.cloud.google.com cu **contul Google al canalului**.
2. Sus, lângă logo → **New Project** → nume `aUTOyt` → **Create**.
3. Meniu → **APIs & Services** → **Library**. Caută și apasă **Enable** pe:
   - **YouTube Data API v3**
   - **YouTube Analytics API**
4. **APIs & Services** → **OAuth consent screen** (sau „Google Auth Platform”):
   - User type: **External** → completezi numele aplicației (`aUTOyt`) și emailul tău.
   - La **Audience / Test users** adaugă emailul tău.
   - Apoi apasă **Publish app** (trece în „In production”). **Important:** fără asta, accesul expiră după 7 zile și sistemul se oprește.
5. **Credentials** → **Create credentials** → **OAuth client ID**:
   - Application type: **Web application**
   - La **Authorized redirect URIs** pune exact: `https://developers.google.com/oauthplayground`
   - **Create** → copiază **Client ID** și **Client secret**.
6. Mergi pe https://developers.google.com/oauthplayground
   - Rotița din dreapta sus ⚙️ → bifează **Use your own OAuth credentials** → lipește Client ID și Client secret.
   - În stânga, în căsuța „Input your own scopes”, lipește (toate 3, separate prin spațiu):
     `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly`
   - **Authorize APIs** → alegi contul canalului (dacă apare „Google hasn't verified this app” → **Advanced** → **Go to aUTOyt**) → **Allow**.
   - **Exchange authorization code for tokens** → copiază **Refresh token**.

## Pasul 4 – Setări în YouTube Studio (o singură dată)
Unele setări **nu pot fi puse prin API** (Google nu le oferă), așa că le pui o dată ca setări implicite:
1. Verifică telefonul canalului: https://www.youtube.com/verify — **obligatoriu**: fără asta YouTube nu acceptă video-uri mai lungi de 15 minute și nici thumbnail-uri personalizate.
2. YouTube Studio → **Settings** → **Upload defaults** → **Advanced settings**:
   - bifează **Allow automatic chapters**, **Allow automatic places (featured places)**, **Allow automatic concepts**
   - Video language: **English**, Category: **Film & Animation**
   - **Save**.

Ce pune sistemul automat la fiecare upload (video + Short): Not made for kids, fără restricție de vârstă, fără promovare plătită, conținut AI/alterat = Yes, limba engleză, categoria Film & Animation, titlu, descriere, tag-uri, thumbnail.

## Pasul 5 – GitHub
1. Fă-ți cont pe https://github.com (dacă nu ai).
2. Creează un repository nou (sau îl creez eu pentru tine) și urcă toate fișierele din acest folder.
3. În repository: **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Adaugă câte unul:

| Nume (exact așa) | Ce pui |
|---|---|
| `ANTHROPIC_API_KEY` | cheia de la Pasul 1 |
| `PEXELS_API_KEY` | cheia de la Pasul 2 |
| `YT_CLIENT_ID` | Client ID de la Pasul 3.5 |
| `YT_CLIENT_SECRET` | Client secret de la Pasul 3.5 |
| `YT_REFRESH_TOKEN` | Refresh token de la Pasul 3.6 |
| `ELEVENLABS_API_KEY` / `ELEVENLABS_VOICE_ID` | opțional, doar dacă vrei voce ElevenLabs |

## Pasul 6 – Primul test
1. În repository → tab-ul **Actions** → dacă cere, apasă **I understand… enable workflows**.
2. Stânga: **aUTOyt - daily documentaries** → **Run workflow** → bifează **Publish immediately** → **Run workflow**.
3. După ~30–60 min ai pe canal un video lung și un Short. De acum rulează singur în fiecare zi.

---

## Ce e bine să știi (sincer)
- **Programare:** GitHub pornește lucrul pe la 02:30 și 14:30 ora Italiei, iar video-urile se urcă „programate” ca să apară fix la 05:00 și 17:00 (Short-ul la 05:05 / 17:05, ca linkul spre video-ul lung să meargă).
- **Limite YouTube:** uploadurile au o cotă separată de 100 pe zi; noi folosim 4. Fără probleme.
- **Dacă video-urile rămân blocate pe „Private”:** unele proiecte Google noi trebuie să treacă un audit YouTube API. Formularul: https://support.google.com/youtube/contact/yt_api_form – îți explic dacă apare.
- **Repository public vs privat:** pe un repository **public** GitHub Actions e gratuit nelimitat (codul se vede, cheile NU — sunt secrete). Pe unul **privat** ai 2.000 minute gratuite/lună; noi folosim ~2.000–2.700, deci poate costa câțiva dolari/lună.
- **Monetizare:** YouTube nu monetizează conținut „repetitiv / produs în masă”. Fiecare video are alt subiect, scenariu original și montaj diferit, dar merită să te uiți din când în când la ce iese.
- **Vocea gratuită** (Microsoft) e un serviciu neoficial; dacă într-o zi nu mai merge, adaugi cheia ElevenLabs și sistemul o folosește automat.
- **Muzică proprie:** pune fișiere mp3 fără drepturi (ex. din YouTube Audio Library) în `assets/music/mysterious/`, `epic/`, `melancholic/`, `calm/`, `tense/`, `uplifting/` și vor fi folosite în locul muzicii generate.
