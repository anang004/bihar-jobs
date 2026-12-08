# Bihar Sarkari Naukri Tracker: Setup (bina coding ke)

1. github.com par free account banayein.
2. "New repository" -> naam `bihar-jobs` -> **Public** -> Create.
3. "uploading an existing file" par click karein aur is folder ki saari files/folders (`.github` folder samet) drag karke upload karein -> Commit.
   (Agar `.github` upload na ho: "Add file > Create new file" me naam `.github/workflows/update.yml` likhkar file ka text paste karein.)
4. Settings > Pages > Source: "Deploy from a branch" > Branch `main`, folder `/ (root)` > Save.
5. Settings > Actions > General > Workflow permissions > **Read and write permissions** > Save.
6. Actions tab > "Update jobs" > "Run workflow". 1-2 minute baad data aa jayega.
7. Dashboard: `https://AAPKA-USERNAME.github.io/bihar-jobs/`
   Uske baad ye har 3 ghante me khud update hota rahega.

## Kisi site ka link badalna/jodna
`sources.json` kholein (pencil icon) aur name + url ki line badal ya jod dein.

## Telegram alert (baad me)
Settings > Secrets and variables > Actions me `TELEGRAM_TOKEN` (BotFather se) aur `TELEGRAM_CHAT_ID` jodein. Bas, code pehle se taiyar hai.
