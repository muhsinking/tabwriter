# Tab Writer

A guitar tab editor that runs in the browser. You type a tab with the keyboard, play it back, and keep it as a plain text file in the usual ASCII tab format.

**Try it:** https://muhsinking.github.io/tabwriter/

## Features

- **Keyboard entry.** Arrow keys move between note positions and strings, and number keys enter frets. Marks are typed the way they are written: `5h7`, `7p5`, `/5`, `7b9`, `7~`. The editor keeps the spacing between notes even.
- **Chord charts.** Lyrics with chords above them, and a legend of chord shapes. Point at a chord to see its shape and hear it.
- **Sections.** A heading such as `[Chorus x2]` starts a section with its own Play button and repeat count.
- **Playback.** Each section plays at the tab's tempo, in one of nine guitar sounds. Hammer-ons, pull-offs, slides, bends, and vibrato are played too.
- **Auto-scroll.** The page scrolls at a speed you set while you play along.
- **Plain text files.** A tab's file holds its tuning, capo, tempo, and notes, so you can read or edit it anywhere. Copy, Download .txt, and Upload move tabs in and out.

## Use it in the browser

Open the [hosted page](https://muhsinking.github.io/tabwriter/). It comes with a few example songs.

Tabs you write there are kept in that browser only. Use **Download .txt** to save a copy and **Upload** to bring one back. Edits to the example songs are reset when the page reloads.

## Run it on your computer

With Python 3 installed, clone the repository and start the server. There is nothing else to install.

```bash
git clone https://github.com/muhsinking/tabwriter.git
cd tabwriter
python3 server.py
```

The app opens at `http://localhost:4173/`. On a Mac, you can double-click `Tab Writer.command` instead.

Each tab is a text file in the `tabs` folder, saved as you type. A deleted tab moves to `tabs/.trash`. The server listens on your computer only. At each start it pulls the latest changes from GitHub, which `--no-pull` skips.

## Write a tab

Click a tab line and type. Hover over any button or setting to see what it does.

| Key | What it does |
|---|---|
| `←` `→` | Go to the previous or next note position. |
| `↑` `↓` | Change string. |
| `0` to `9` | Enter a fret. |
| `\|` | Start a new measure. |
| `Shift` `Enter` | Add a line below. |
| `Ctrl` `Enter` | Play from the cursor, or stop. |
| `Ctrl` `/` | Show every key. |

On a Mac, use `⌘` in place of `Ctrl`.

## File format

Settings come first, then the sections. Chord names sit directly above a tab line.

```text
Tuning: E A D G B e
Capo: 2
Tempo: 120
Spacing: 1

[Intro x2]

  Em                  C
e|----------0--------|----------0--------|
B|--------0---0------|--------1---1------|
G|------0-------0----|------0-------0----|
D|----2-----------2--|----2-----------2--|
A|-------------------|--3----------------|
E|--0----------------|-------------------|
```

## Credits

The recorded guitar notes come from FluidR3 GM (CC BY 3.0) and FreePats (CC0). See [sounds/CREDITS.md](sounds/CREDITS.md).
