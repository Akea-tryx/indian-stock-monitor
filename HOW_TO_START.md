# HOW TO START AND USE THIS — PLAIN ENGLISH GUIDE
### For: Akea-tryx

---

## PART 1 — STARTING THE PROGRAM (3 steps total)

### What you need first
- A laptop (Windows, Mac, or Linux)
- Internet connection
- 10 minutes for first-time setup

---

### WINDOWS USERS

**Step 1 — Download and extract the zip**
- Download `indian_stock_monitor.zip`
- Right-click it → Extract All → choose a folder like `C:\Users\YourName\Documents\`
- You now have a folder called `indian_stock_monitor`

**Step 2 — Install Python (only needed once ever)**
- Go to: **https://www.python.org/downloads/**
- Click the big yellow "Download Python 3.12" button
- Run the installer
- ⚠️ IMPORTANT: On the first screen, tick the box that says **"Add Python to PATH"** before clicking Install

**Step 3 — Double-click to start**
- Open the `indian_stock_monitor` folder
- Double-click **`START_HERE_WINDOWS.bat`**
- A black window opens — it installs everything automatically (first time takes 3-5 minutes)
- When done, your browser opens automatically with the dashboard
- **Keep the black window open** — closing it stops the server

That is it. Done.

---

### MAC USERS

**Step 1 — Download and extract the zip**
- Download `indian_stock_monitor.zip`
- Double-click it to extract — you get a folder called `indian_stock_monitor`
- Move it to somewhere easy like your Desktop or Documents

**Step 2 — Open Terminal**
- Press `Cmd + Space`, type `Terminal`, press Enter

**Step 3 — Run the start script**
Type these two commands (copy-paste them exactly):

```
cd ~/Desktop/indian_stock_monitor
```
(If you put it in Documents instead, use `cd ~/Documents/indian_stock_monitor`)

Then:
```
bash START_HERE_MAC.sh
```

- First time: waits 3-5 minutes while installing packages
- Then your browser opens automatically with the dashboard
- **Keep the Terminal window open** — closing it stops the server

---

## PART 2 — WHAT YOU SEE IN THE BROWSER

When the dashboard opens you will see 5 tabs at the top:

```
DASHBOARD  |  WATCHLIST  |  ANALYSIS  |  PORTFOLIO  |  BACKTEST
```

### DASHBOARD tab
This is the home screen. It shows a card for each stock you are monitoring. Each card shows:
- Current price
- Signal: 🟢 BUY / 🔴 SELL / 🟡 HOLD
- A confidence bar showing how strong the signal is
- RSI, ADX, Volume ratio numbers
- If the signal is BUY or SELL — the exact entry price, stop loss, target, and R/R ratio
- An AI explanation of what is happening

Below the cards is a chart showing the stock price with moving averages, RSI, and volume.

### WATCHLIST tab
This is where you add or remove stocks. By default only NMDC and Tata Steel are monitored.

**To add a stock:**
- You can type any NSE stock ticker in the box (e.g. type `RELIANCE` and click Add)
- Or scroll through the grid of pre-loaded popular stocks and click `+ ADD` next to any of them

**To remove a stock:**
- Click the `×` next to any stock tag at the top of the page

**To save your list permanently:**
- Open the file `.env` in Notepad
- Find the line: `WATCH_LIST=NMDC.NS,TATASTEEL.NS`
- Add your stocks: `WATCH_LIST=NMDC.NS,TATASTEEL.NS,RELIANCE.NS,INFY.NS`
- Save the file, then restart the program

### ANALYSIS tab
- Select a stock from the dropdown
- Click the blue ANALYZE button
- See the complete picture: all 9 indicators with colour coding, support and resistance levels, exact trade levels, AI explanation

### PORTFOLIO tab
- Tracks your open trades
- Shows live profit/loss for each position
- Win rate and total P&L summary

### BACKTEST tab
- Select a stock and a time period (1, 2, or 3 years)
- Click RUN
- Wait 30-60 seconds
- See how the strategy would have performed historically: win rate, total return, Sharpe ratio, max drawdown

---

## PART 3 — SETTING UP TELEGRAM ALERTS (Optional but useful)

If you want the system to send signals directly to your phone on Telegram:

**Step 1 — Create a bot**
1. Open Telegram on your phone
2. Search for `@BotFather`
3. Tap it and press START
4. Send the message: `/newbot`
5. It asks for a name — type anything like: `My Stock Bot`
6. It asks for a username — type anything ending in `bot` like: `mystockmonitor_bot`
7. BotFather sends you a TOKEN — it looks like: `7123456789:AABBccDDeeFFgg`
8. Copy that token

**Step 2 — Get your Chat ID**
1. Open your new bot in Telegram and press START
2. In your web browser, go to this URL (paste your token):
   ```
   https://api.telegram.org/bot7123456789:AABBccDDeeFFgg/getUpdates
   ```
3. You will see some text. Find the part that says `"id":` followed by a number like `123456789`
4. That number is your Chat ID

**Step 3 — Add to your settings**
1. Open the `.env` file (in your `indian_stock_monitor` folder) with Notepad
2. Find these two lines and fill them in:
   ```
   TELEGRAM_BOT_TOKEN=7123456789:AABBccDDeeFFgg
   TELEGRAM_CHAT_ID=123456789
   ```
3. Save and restart the program

From now on, every time a signal changes, you get a message on Telegram.

---

## PART 4 — UPLOADING TO GITHUB (Simple version)

GitHub is like Google Drive but for code. Uploading here means your project is safely backed up online and you can access it from any computer.

### One-time setup

**Step 1 — Create a GitHub account**
- Go to **https://github.com**
- Click Sign Up
- Choose a username, email, password
- Verify your email

**Step 2 — Install Git on your computer**
- Windows: Download from **https://git-scm.com/download/win** — click the big Download button, install it, all default options are fine
- Mac: Open Terminal and type `git --version` — if not installed, Mac asks you to install it automatically
- Linux: `sudo apt install git`

**Step 3 — Tell Git who you are** (only once)
Open Terminal / Command Prompt and type these two lines (use your own name and email):
```
git config --global user.name "Akea-tryx"
git config --global user.email "your@email.com"
```

---

### Create the repository on GitHub

1. Log into github.com
2. Click the **+** icon at the top right
3. Click **New repository**
4. Fill in:
   - Repository name: `indian-stock-monitor`
   - Description: `Automated NSE stock analysis and monitoring`
   - Set to **Public** (so it shows on your profile) or **Private** (only you can see it)
5. **Do NOT tick** any of the checkboxes (Add README, Add .gitignore, etc.) — leave them all empty
6. Click **Create repository**
7. GitHub shows you a page with some commands — leave this page open, you need it next

---

### Push your code to GitHub

Open Terminal (Mac/Linux) or Command Prompt (Windows).

Navigate to your project folder:
```
cd path/to/indian_stock_monitor
```

Example on Windows: `cd C:\Users\YourName\Documents\indian_stock_monitor`
Example on Mac: `cd ~/Desktop/indian_stock_monitor`

Now run these commands one by one. Copy-paste each line and press Enter after each:

```
git init
```
(Tells Git to start tracking this folder)

```
git add .
```
(Stages all files — the dot means "everything")

```
git status
```
(Check that `.env` does NOT appear in the list — it should be invisible. If it does appear, run: `git rm --cached .env`)

```
git commit -m "Initial upload - Indian Stock Monitor v3"
```
(Takes a snapshot of all your files)

```
git branch -M main
```
(Names your main branch "main")

```
git remote add origin https://github.com/Akea-tryx/indian-stock-monitor.git
```
(Connects your local folder to GitHub)

```
git push -u origin main
```
(Uploads everything to GitHub)

GitHub may ask for your username and password the first time.

**Done.** Go to `https://github.com/Akea-tryx/indian-stock-monitor` and you will see all your files there with the README displayed nicely.

---

### How to upload changes in future

Any time you change something in the project, these 3 commands upload the update:

```
git add .
git commit -m "describe what you changed"
git push
```

---

## QUICK REFERENCE CARD

```
START THE PROGRAM:
  Windows → double-click START_HERE_WINDOWS.bat
  Mac     → bash START_HERE_MAC.sh

ADD A STOCK:
  Dashboard → WATCHLIST tab → type ticker → Add
  OR: edit .env → WATCH_LIST=NMDC.NS,TATASTEEL.NS,RELIANCE.NS

RUN A SIGNAL CHECK:
  python v2_monitor.py --once --all-hours

RUN BACKTEST:
  python v3_monitor.py --backtest --all-hours

PUSH TO GITHUB:
  git add .
  git commit -m "update"
  git push

IF SOMETHING BREAKS:
  1. Close everything
  2. Double-click the start file again
  3. Check logs/monitor.log for error messages
```
