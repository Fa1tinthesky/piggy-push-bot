# Piggy Push bot

**Tired of grinding in Widgetable for your favorite items? Here's the solution!**

This bot plays Widgetable's Piggy Push mini-game for you. It takes a screenshot, works out where every pig is and which
way it faces, then plans the whole level and taps the pigs in an order that frees them.

[![The bot starts, clears a level, and stops when volume down is pressed](demo.gif)](demo.mp4)

[Watch the video with sound](demo.mp4). The gameplay and the bot's output are from a real run. I added the pop-up
notifications, the volume button press and the sounds in editing, and hid the scores.

[<img src="demo-vision.gif" width="300" alt="Numbered boxes follow each pig as the bot clears a board of 33, and a counter drops to zero">](demo-vision.mp4)

This is what the bot sees. The boxes and the counter come from its own pig detection. I added them to a recording of a
real run, cut the pauses and sped it up 1.25×. The bot doesn't draw anything on your phone.

You can run it [from a computer with a cable](#option-1-with-a-cable-from-a-computer), or
[on the phone itself](#option-2-without-a-cable-on-the-phone) in Termux, with no cable.

## Before you start

Any Android phone held upright should work, because the bot measures the pigs to adapt to the screen. You don't need root.

I've only played full games on a Samsung Galaxy A35 (1080×2340, Android 16). On that phone, reading the board and tapping
also worked with the screen set to 720×1560 and 1080×1920. I only checked 1440p with enlarged screenshots, and I haven't
tried tablets or foldables.

You can't use the phone while the bot plays, since an extra tap can ruin its plan.

Widgetable may not allow bots, so you use this at your own risk.

## Privacy

The bot runs entirely on your own devices. It doesn't track you or ask for an account, and it has no networking code of
its own. All it runs is `adb`, Android's debugging tool.

Screenshots stay in memory, so they don't fill up your storage. If the bot gets stuck, it does save one picture,
`stopped.png`, next to the script, replacing the previous one. Check that picture before you share it.

Widgetable and its ads still use the internet as usual, and the setup steps download software.

`adb` gives full control of a phone. Only approve computers you own, only use wireless debugging on Wi-Fi you
trust, and turn debugging off when you aren't playing.

## Turn on developer options (both ways)

Names vary a little between phones. Czech Samsung names are in brackets.

1. Open **Settings → About phone → Software information**
   (*Nastavení → Informace o telefonu → Informace o softwaru*).
2. Tap **Build number** (*Číslo sestavení*) 7 times.
3. Go back to Settings and open **Developer options** (*Pro vývojáře*) at the bottom.
4. Turn on **USB debugging** (*Ladění USB*). If it is greyed out on a Samsung, first turn off
   **Security and privacy → Auto Blocker** (*Automatické blokování*).

## Option 1: with a cable, from a computer

1. Install `adb`:
   - Arch: `sudo pacman -S android-tools`
   - Debian/Ubuntu: `sudo apt install adb`
   - macOS: `brew install android-platform-tools`
   - Windows: get [Platform Tools](https://developer.android.com/tools/releases/platform-tools) and add the folder to `PATH`
2. Install [Python](https://www.python.org/downloads/) 3.11 or newer, then NumPy: `pip install numpy`.
   If you have [uv](https://docs.astral.sh/uv/), skip this step.
3. Download the bot:
   ```
   git clone https://github.com/Fa1tinthesky/piggy-push-bot
   cd piggy-push-bot
   ```
4. Plug in the phone, unlock it, and tap **Allow** when it asks about USB debugging.
5. Run `adb devices`. Your phone should be listed as `device`. If it says `unauthorized`, look for the prompt on the phone.
6. Start the bot with `./piggy.py` (uv) or `python piggy.py`.
7. Open Piggy Push on a level and leave the phone alone.

To stop, press **volume down** on the phone, or press Ctrl+C on the computer. If you leave the board, the bot
pauses, and it carries on when you open a level again.

The only computer I've run the bot from uses Linux. macOS and Windows should work, but I haven't tested them.

## Option 2: without a cable, on the phone

You need Android 11 or newer, Wi-Fi, and about 300 MB of free space.

### Set up once

1. Install **Termux** from [F-Droid](https://f-droid.org/packages/com.termux/) or its
   [GitHub releases](https://github.com/termux/termux-app/releases).
2. Open Termux and install what the bot needs:
   ```
   apt update && apt full-upgrade -y
   apt install -y --no-install-recommends python python-numpy android-tools curl
   ```
   If it asks about a configuration file, press Enter.
3. Download the bot:
   ```
   U=https://raw.githubusercontent.com/Fa1tinthesky/piggy-push-bot/main
   curl -fL $U/piggy.py -o ~/piggy.py
   curl -fL $U/termux-piggy.sh -o $PREFIX/bin/piggy
   chmod +x $PREFIX/bin/piggy
   ```
4. In **Developer options**, open **Wireless debugging** (*Bezdrátové ladění*), turn it on and allow your Wi-Fi network.
5. Pair Termux with the phone:
   1. Put Termux and Settings in **split screen**. The code stops working if you leave its window.
   2. Tap **Pair device with pairing code** (*Párovat zařízení pomocí párovacího kódu*).
   3. In Termux, run `adb pair 127.0.0.1:PORT` with the port from **that window**, then type the 6-digit code.
   4. Wait for `Successfully paired`.
6. Stop Android from closing Termux: **Settings → Apps → Termux → Battery → Unrestricted** (*Neomezeno*).

### Play

1. Turn on **Wireless debugging**.
2. In Termux, type `piggy`.
3. If it asks for a port, type the number after the colon under **IP address & Port** (*IP adresa a port*) on the
   main Wireless debugging screen. This is a different number from the pairing port, and it changes when you restart the phone or
   switch wireless debugging off and on.
4. When it says `Waiting for a Piggy Push board`, open a level and leave the phone alone.

To stop, press **volume down**, or press Ctrl+C in Termux. If you only leave the board, the bot pauses, and it carries on
when you open a level again. The game keeps your progress and offers to resume next time.

## What it does and doesn't do

- It waits until it sees pigs on a Piggy Push board, so you can use the rest of Widgetable while it's waiting.
- When it starts playing, the phone shows a notification and vibrates once. When it stops, it vibrates twice and the
  notification says why. The notification comes from Android's "Shell", and may only show as an icon in the status bar.
- After Game Over it pauses. Claim your coins and start a new game yourself, and it carries on.
- It should never tap ads, boosters or purchases. If an ad or another app opens, it pauses until the board is back.
- The game limits how many times you can claim coins ("Claims left"), so long runs are worth more than many short ones.

## Problems

| Problem | What to do |
|---|---|
| Volume down does nothing | Open another app to pause the bot, then press Ctrl+C in Termux or on the computer. Some phones may not let `adb` see the buttons. |
| `unauthorized` | Unlock the phone and tap **Allow** on the debugging prompt. |
| `failed to connect` | Wrong or old port. Use the one on the main Wireless debugging screen, not the pairing window. The port can also change when you plug in or unplug the cable. |
| "Pairing failed" (*Párování se nezdařilo*) | Keep the pairing window open while you type, and check that Wi-Fi is on. If Termux is already under **Paired devices**, you don't need to pair. |
| `more than one device` | Unplug other phones, or run `adb disconnect`. |
| It keeps waiting on a level | Hold the phone upright and turn off auto-rotate. If that doesn't help, it may not recognise the board on your phone. |
| It starts but never taps | It may not recognise the board on your phone. Open an issue with a screenshot, and hide anything private first. |
| `Stopped: ...` | If it mentions a screenshot, look at `stopped.png`. Then start the bot again. |

## Tests

```
uv run --with numpy --with opencv-python-headless python tests/test_piggy.py
```

## License

This is an unofficial fan project made for educational purposes. It isn't connected to Widgetable.

You may use, change and share it for noncommercial purposes, such as learning and personal use, under the
[PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use isn't allowed.
