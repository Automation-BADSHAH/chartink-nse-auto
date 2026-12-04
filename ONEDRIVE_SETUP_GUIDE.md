# OneDrive ke saath Daily Auto-Download — Poora Setup (Step-by-Step)

Yeh guide GitHub repo banane se lekar, files OneDrive mein automatically save
hone tak — har step cover karti hai. Kahin bhi atko toh wahi step dobara
padhna.

---

## STEP 1 — GitHub account aur repo banao

1. https://github.com kholo, agar account nahi hai toh free sign up kar lo.
2. Top-right corner mein **"+"** icon → **"New repository"**.
3. Repository name do, e.g. `chartink-nse-auto`.
4. **Private** select karo (zaroori — kyunki yeh tumhara trading automation hai).
5. **"Create repository"** button dabao.

---

## STEP 2 — Script files repo mein upload karo

Repo khulne ke baad:

1. **"Add file"** → **"Upload files"** button dabao.
2. In teeno files ko drag-drop karo (jo maine tumhe diya tha):
   - `chartink_nse_downloader_cloud.py`
   - `requirements.txt`
3. **"Commit changes"** dabao.

Ab `.github/workflows/daily-download.yml` wali file alag se daalni hogi
(kyunki folder structure banana padega):

4. Repo ke andar **"Add file"** → **"Create new file"**.
5. Naam wale box mein poora path type karo:
   ```
   .github/workflows/daily-download.yml
   ```
   (Jaise hi tum `/` type karoge, GitHub khud folders bana lega.)
6. Us file ka poora content paste karo (jo maine diya).
7. **"Commit changes"** dabao.

Ab repo mein yeh structure hona chahiye:
```
chartink-nse-auto/
├── chartink_nse_downloader_cloud.py
├── requirements.txt
└── .github/
    └── workflows/
        └── daily-download.yml
```

---

## STEP 3 — Chartink credentials Secrets mein daalo

1. Repo ke top menu mein **"Settings"** (repo ki settings, GitHub account
   ki nahi).
2. Left sidebar mein **"Secrets and variables"** → **"Actions"**.
3. **"New repository secret"** dabao:
   - Name: `CHARTINK_EMAIL`
   - Secret: apna Chartink email/username
   - **"Add secret"**
4. Phir se **"New repository secret"**:
   - Name: `CHARTINK_PASSWORD`
   - Secret: apna Chartink password
   - **"Add secret"**

---

## STEP 4 — OneDrive connect karne ke liye rclone config banao

Yeh part apne laptop/PC pe **ek hi baar** karna hai (setup ke liye), uske
baad kabhi nahi.

1. rclone download karo: https://rclone.org/downloads/ (Windows 64-bit
   version le lo, zip extract karo).
2. Command Prompt kholo, jahan `rclone.exe` extract hui hai wahan `cd` karke
   jao, phir type karo:
   ```
   rclone config
   ```
3. Pooche gaye options mein:
   - `n` (New remote)
   - Naam do: `onedrive` (**yeh naam exact isi tarah rakhna**, workflow file
     mein bhi yehi naam use hua hai)
   - Storage type list mein se number dhoondo jahan likha ho
     **"Microsoft OneDrive"** — woh number type karo
   - `client_id` aur `client_secret` — dono **khaali chhod do** (bas Enter
     dabao)
   - Region: `1` (Global Microsoft Cloud) agar India mein ho toh yehi sahi
     hai
   - `Edit advanced config?` → `n`
   - `Use auto config?` → `y` (tumhare default browser mein Microsoft login
     page khulega)
4. Browser mein apne Microsoft/Outlook account se **login karo aur allow
   karo** (permission dena — yeh rclone ko sirf OneDrive access dega).
5. Login hone ke baad terminal mein wapas aa jao — yeh puchega konsa drive
   type hai:
   - `OneDrive Personal or Business` → apna type choose karo (zyadatar
     "OneDrive Personal")
6. Site ID confirm karne ko kahega → default (`Enter` dabao) chalega.
7. `y` — config save karne ke liye, phir `q` — quit karke config editor se
   bahar aao.

Ab ek file ban gayi hogi:
```
C:\Users\<tumhara-naam>\AppData\Roaming\rclone\rclone.conf
```
Isme `onedrive` naam ka remote save ho gaya hai.

---

## STEP 5 — rclone.conf ko GitHub Secret mein daalo

Yeh file GitHub ko deni hai (encrypted secret ke roop mein), taaki cloud
server pe rclone tumhare OneDrive se connect kar sake.

1. **Windows PowerShell** kholo (Start menu mein search karo "PowerShell").
2. Yeh command chalao — isse file base64 mein convert ho ke clipboard mein
   copy ho jayegi:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("$env:APPDATA\rclone\rclone.conf")) | Set-Clipboard
   ```
3. Ab wapas GitHub repo → **Settings** → **Secrets and variables** →
   **Actions** → **New repository secret**:
   - Name: `RCLONE_CONFIG_B64`
   - Secret: yahan paste kar do (Ctrl+V) — clipboard mein already copied hai
   - **"Add secret"**

---

## STEP 6 — Schedule time check karo

`daily-download.yml` file mein yeh line hai:
```yaml
- cron: "30 14 * * *"
```
Yeh matlab **roz 8:00 PM IST** (14:30 UTC). Agar time badalna ho:
- Cron hamesha **UTC** mein likha jata hai
- IST = UTC + 5:30, isliye jo bhi IST time chahiye, usmein se 5:30 ghante
  ghata do UTC nikalne ke liye
- Example: 9:00 PM IST chahiye → 15:30 UTC → `"30 15 * * *"`

Agar badalna hai, GitHub pe hi file kholo (repo mein `.github/workflows/daily-download.yml`
pe click karo), pencil ✏️ (edit) icon dabao, line badlo, **Commit changes**.

---

## STEP 7 — Test run karo (bina 8 PM ka wait kiye)

1. Repo ke top menu mein **"Actions"** tab pe jao.
2. Left side mein **"Daily Chartink & NSE Download"** workflow pe click karo.
3. Right side **"Run workflow"** button dabao → phir dropdown mein
   **"Run workflow"** (green button) confirm karo.
4. 10-30 second baad list mein naya run dikhega — usi pe click karke live
   progress dekh sakte ho (har step green tick ya laal cross dikhega).

---

## STEP 8 — Confirm karo file OneDrive mein pahunchi

1. Run **green tick** ke saath complete hone ke baad, apna OneDrive kholo
   (onedrive.com ya OneDrive app).
2. `ChartinkNSE-Daily` folder ke andar `<aaj ki date>` (jaise `2026-09-06`)
   naam ka folder milega.
3. Us folder ke andar teeno files honi chahiye:
   - `badsha long (2026-09-06).xlsx`
   - `badsha short (2026-09-06).xlsx`
   - `CM-UDiFF Bhavcopy (2026-09-06).csv`

Yeh dikh gaya matlab **poora pipeline kaam kar raha hai** — ab yeh roz
automatically apne aap hoga, chahe PC on ho ya off.

---

## Agar kuch fail ho

1. Actions tab → us failed run pe click karo → neeche **"Artifacts"** section
   mein `run-logs-<number>` milega, download karo.
2. Usme `chartink_nse.log` file kholo — exact error line dikhegi
   (jaise "invalid credentials" ya "captcha" ya "no new file appeared").
3. Agar `debug/` folder mein screenshot mile, use dekh ke bata dena — us
   hisaab se selector ya logic fix kar denge.

---

## Zaroori baatein

- `CHARTINK_PASSWORD` aur `RCLONE_CONFIG_B64` kabhi kisi ke saath share mat
  karna — yeh tumhare accounts ki full keys hain.
- Repo **Private** hi rakhna hamesha.
- NSE cloud server (GitHub) se access karne par bot-detection kabhi zyada
  strict ho sakta hai apne PC ke comparison mein — agar baar baar NSE step
  fail ho, screenshot bhejna, tab dekhte hain.
