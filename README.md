# mac-game-compat-lab

The goal is to be able to game on an Apple silicon MacBook, which mostly means playing Windows games on it. The plan is to put a setup together from the best parts of the projects that already do some of this: the Wine builds, the Direct3D translation layers, the Vulkan drivers for Metal, and the launchers built around them. Each is good at something different, and no single path in the tables below runs everything.

This repository is the first half of that plan. It finds out, with repeatable runs, which Windows graphics paths work on Apple silicon today, where each one breaks, and who owns the fix, so the choice of parts rests on results. The second half, starting a game for real on the path that tested best for it, is not in here yet.

On the test side the aim is engine coverage: if Unreal, Unity and the other big engines work through an open stack, most games do not need their own port.

## Approach

Nothing here is written from scratch. Wine and the Direct3D translation layers are decades of work, and the open pieces are further along than they look from outside. This repo pins those pieces, runs the same small set of titles through every path, and records what happens. Fixes are kept as patches against the project that owns the bug, to be sent upstream.

## Stack

Downloaded by `stack/fetch.sh` and checked against a sha256, except the two rows that say they are built here.

| Piece | Version | From |
|---|---|---|
| Wine, upstream | 11.21 devel, x86_64 under Rosetta 2 | Gcenx/macOS_Wine_builds |
| Wine, gaming build | Sikarugir 11.0 revision 1 | Sikarugir-App/Engines |
| KosmicKrisp (Vulkan on Metal 4) | 20261102, 20261128 with a shim, and its rebuild 20261128_1 | Sikarugir-App/mesa-kosmickrisp |
| MoltenVK | 1.4.0, bundled with the upstream Wine build | Gcenx/macOS_Wine_builds |
| DXVK (D3D8 to D3D11 on Vulkan) | 3.2 Sikarugir fork, and 3.2 upstream | Sikarugir-App/dxvk, doitsujin/dxvk |
| vkd3d-proton (D3D12 on Vulkan) | 3.1 | HansKristian-Work/vkd3d-proton |
| DXMT (D3D10 and D3D11 on Metal) | 0.80 | 3Shain/dxmt |
| d3dcompiler_47 | from the Windows SDK installer | Microsoft |
| Godot | 4.5-stable, Windows and macOS builds | godotengine/godot |
| MaPC engine 1.0.1 | Wine Staging 11.18, DXVK-macOS 1.10.3, MoltenVK 1.4.0 | abduzeedo/mapc-site, as listed in `mapc.games/engine-manifest.json` |
| MaPC engine 2.0.2 | Wine 11.0 built from CodeWeavers' CrossOver 26.3.0 source, DXMT 0.80 | same |
| `mapc`, MaPC's open launcher | commit dde8eaa | abduzeedo/mapc-engine, built here by `stack/fetch.sh` |
| KosmicKrisp, lab build | Mesa 674c54fd (2026-11-28) plus `stack/kosmickrisp/patches` | built here by `stack/kosmickrisp/build.sh` |

MaPC is a second open stack, put together by other people: a free Mac app that runs Windows games on the two engines above. Its engines and its launcher code are open source, the app around them is not. The lab uses the open parts only, as a baseline for what a user of such an app gets today.

The closed reference stack (CrossOver with Apple's D3DMetal) is not in here yet.

## Titles

| Title | Engine | Why |
|---|---|---|
| `godot-smoke` | Godot 4.5 | One small scene that can start on Vulkan, D3D12, D3D11 (through ANGLE) or OpenGL, so it probes every path. Built in code, no assets. |
| `unreal-blocks` ue4 | Unreal 4.27.2 | AirSim 1.8.1 "Blocks", a free packaged development build. D3D11 and D3D12. |
| `unreal-blocks` ue5 | Unreal 5.8.2 | Cosys-AirSim 3.5.0 "Blocks", same idea on the current engine. D3D11 and D3D12. |
| `games` quake | KEX | Quake, the 2021 rerelease, from an Epic library. Has a D3D11 and a Vulkan renderer and can start inside a level. |
| `games` inside | Unity 5.6.6 | INSIDE, from an Epic library. D3D11. Needs key presses to get from the title screen into the game. |
| `games` mortalshell | Unreal 4.25 | Mortal Shell, from an Epic library. D3D11 and D3D12. A first start goes through five menu screens before the game, and it draws with tessellation. |
| `games` metro2033 | 4A Engine | Metro 2033 Redux, from an Epic library. Wants a sign-in with the store account, and a Direct3D 11 and a Direct3D 12 device at once. Does not get into its menu yet: no path here gives it both devices. |

## Run it

Needs an Apple silicon Mac on macOS 26 or newer, Rosetta 2, the Xcode command line tools (`clang`, and `swift` for MaPC's launcher), `zstd`, `python3`, and about 11 GB of disk.

```sh
sh stack/fetch.sh
sh titles/godot-smoke/run.sh list
sh titles/godot-smoke/run.sh sikarugir-angle-dxmt-mshlsl

sh titles/unreal-blocks/fetch.sh
sh titles/unreal-blocks/run.sh ue4-d3d11-dxmt

python3 tools/summary.py
```

Each run writes `results/<mac model>/<title>/<variant>.json`. Unreal runs also save one screenshot taken by the engine. Raw logs stay local (they are git-ignored because they carry user paths).

Knobs: `LIMIT` (seconds before a run is killed), `KK` (KosmicKrisp build: `20261102`, `20261128`, `20261128_1`, `lab`, or a name given to a build of your own, see below), `FRAMES` (Unreal capture length), `WINEDEBUG`, `TZ` (the time zone Wine sees, UTC unless set, see blocker 14). `LIMIT` and `FRAMES` have to be whole numbers. A run on a non-default KosmicKrisp build gets `+kk-<build>` added to its result name.

Wine prefixes live in `cache/prefixes`. The runner replaces Wine's links to the real Desktop, Documents and so on with empty folders, so test titles cannot write into the home folder. The game runner starts nothing in a prefix that still has such a link.

The scripts have tests that run without a Mac, for example on Linux: Wine, the games and the macOS tools are replaced with stand-ins. They need `bash`, `unzip`, `shasum` and Python 3, plus `git` and `zstd` for a few that are skipped otherwise. They cover the shell helpers, the runners, the watcher, the reports and the shape of the committed results. What a graphics path does, only a run on a Mac shows.

```sh
sh tests/run.sh
```

### The patched KosmicKrisp

```sh
brew install meson ninja llvm spirv-tools spirv-llvm-translator
sh stack/kosmickrisp/build.sh
KK=lab sh titles/unreal-blocks/run.sh ue5-d3d12-vkd3d
```

The script fetches Mesa at a pinned commit into `~/Library/Caches/mac-game-compat-lab`, applies the patches, and builds an x86_64 driver with a macOS 26.0 deployment target (about eight minutes).

To try a change against another Mesa version, give the script a checkout of your own. It builds that checkout as it is, into a driver with its own name:

```sh
KK_TREE=~/src/mesa KK_NAME=up sh stack/kosmickrisp/build.sh
KK=up sh titles/games/run.sh mortalshell-d3d11-dxvk
```

### Real games

`tools/epic.sh` wraps legendary, the open source Epic Games Store client. The login stays inside `cache/`. Games go to `~/Games/mac-game-compat-lab/epic`, outside the repo folder so editors do not index them (set `GAMES_DIR` to use another place):

```sh
sh tools/epic.sh login
sh tools/epic.sh list
sh tools/epic.sh get <app name>
sh titles/games/run.sh list
sh titles/games/run.sh quake-d3d11-dxmt
```

A game is a recipe in `titles/games/recipes`: the store's app name, the paths the game can use, the settings that put it in a 1280x720 window, and what it takes to get from the first screen into the game. That is either menu steps (a text to wait for on the game's screen and the key to press when it shows, or no key when the text only has to come and go, as on a loading screen) or key presses at fixed times. For each run, `titles/games/run.sh`:

1. makes APFS clones of the Wine prefix and of the game folder, so no settings or saves carry over and the install stays untouched,
2. starts the game with the arguments the Epic launcher would pass. That is an offline start, unless the recipe says the game needs a sign-in (`game_online`): the store client then asks Epic for a one-time code, as the launcher does, and the game is signed in with the account,
3. waits until frames arrive without a break, then works through the recipe's menu steps and sends its keys to the game's own process (the window does not have to be in front, and no other app sees them),
4. captures the game window, stops the game and writes the result.

Menu steps read the game window with Apple's Vision text recognition (`cache/tools/macwin text <picture>`), every two seconds while a menu is up and never during the measured time. Each result also lists the text found in its screenshot, so it says whether the run ended in the game, in a menu or at an error box, and quotes the box.

Links a title opens do not reach the Mac's browser. Wine hands every link a program asks Windows to open to `/usr/bin/open`, so the Mac's own browser comes up in the middle of a run. `lib/wine-env.sh` makes `tools/lab-open-link` the only browser and mail program a prefix knows. It opens nothing and writes the link down, and a game result lists where the game wanted to go under `links` (without the part after `?`, which can carry account ids). One exception can be asked for: `SIGNIN=1` lets Epic's page for confirming a sign-in (`https://www.epicgames.com/activate`) through to the browser, for a game that waits for that. This is not a sandbox: a Windows program under Wine still reaches the Mac's files and programs through the `Z:` drive.

A game that signs in keeps what it needs for its next start in the Windows credential store, and a run's prefix is a fresh copy. So after an online run the runner saves that store to `cache/signin/<game>.reg` (readable by its owner only, never committed), takes it out of the run's prefix, and puts it back before the next online run of the game, on any path. The file is as good as a login for that one game. Delete it to drop the sign-in. If the game asks for Epic's page again, run it once more with `SIGNIN=1`.

Two paths run a game on MaPC's stack instead of the lab's. `mapc-auto` is the engine and graphics layer MaPC picks for the game by itself, which for every game here is its first engine with DXVK-macOS on MoltenVK. `mapc-dxmt` is its second engine with DXMT, which a MaPC user can switch a game to. The game is started by MaPC's own launcher code (`mapc run`), so Wine gets the environment MaPC gives it. Clones, menu steps, capture and frame counts are the lab's, as on every other path.

Frame counts come from Apple's Metal performance HUD, which can log every presented frame of a process that draws through Metal. That covers every path here except OpenGL. The rate is frames over time. Checked on `unreal-blocks` against Unreal's own profiler: 229.0 against 230.1 frames per second. The number the HUD itself shows in a screenshot does not go above the display's refresh rate (120 here), so for a fast game it reads lower than the rate in the tables. Each result also records the state of the machine under `machine`: whether the lid was closed, the highest thermal pressure level macOS reported during the run (0 is none), and which app was in front during the measured time. The last one decides more than it should, see the caveats. Most results below are from before any of this was recorded.

The runner needs the Screen Recording and Accessibility permissions for the terminal it is started from (window capture, key presses). macOS asks again from time to time whether that app may keep capturing the screen: an alert that comes to the front in the middle of a run and stays until someone answers it. Game windows open on the desktop while it runs, and they have to be on the desktop that is showing: with another app in full screen a game gets no frames on screen and takes no keys. The runner ends such a run after ten seconds (state `hidden`).

Verdicts: `pass` (the window stayed up and frames kept coming), `fallback` (the game runs, but not on the renderer the path asked for), `blank` (frames arrive, the picture is one flat colour), `frozen` (frames stopped: the HUD logged none in the last five seconds or more), `fail` (no window, an error box or Wine's crash dialog, the game went away, its window was hidden, or it never got through its menus; the capture then shows what was on screen, and the result lists what the translation layers complained about and which text the run was waiting for). As with Unreal, a pass does not say the picture is right. Each result keeps a coarse brightness grid of its capture, and `tools/summary.py` compares it with the DXMT run of the same game, if that one passed. That number catches a missing level, not a missing character: look at the screenshots.

Knobs: `PLAY` (seconds to run once the game draws and its menus are done), `LIMIT` (seconds to wait for a window, and for each menu step), `KEYS` (replaces the recipe's key presses, for example `KEYS="14:enter 26:right:15000"`), `MENU` (replaces its menu steps), `TAG` (a word added to the result name, so a changed run does not replace the standard result), `DESKTOP=1` (keeps the game inside a 1280x720 Wine desktop window, so one that insists on full screen cannot take the display; for a first look at a game, not for measuring), `SIGNIN=1` (see above), and `KK` as above. `PLAY` and `LIMIT` have to be whole numbers. Each run leaves its clones in `~/Games/mac-game-compat-lab/run`, which can be deleted at any time.

Downloaded and without a recipe so far: Torchlight II (OGRE). Metro 2033 Redux has a recipe, but the game does not get into its menu yet, see the results.

## Results on Mac17,2 (M5, macOS 26.6.2), 2026-12-02

### godot-smoke

| Path | Upstream Wine 11.21 | Sikarugir Wine 11.0 |
|---|---|---|
| Vulkan on MoltenVK 1.4.0 | pass | not run |
| Vulkan on KosmicKrisp | pass | pass, also on the lab build and on 20261128_1 |
| D3D12, Wine's own vkd3d on KosmicKrisp | pass, feature level 11_0 | pass, feature level 11_0 |
| D3D12, vkd3d-proton 3.1 on KosmicKrisp | no device (blocker 1) | not run here, see Unreal |
| D3D11, wined3d | no device, expected on macOS | not run |
| D3D11, DXVK 3.2 Sikarugir fork on KosmicKrisp | pass | pass |
| D3D11, DXVK 3.2 upstream on KosmicKrisp | no adapter (blocker 9) | not run |
| D3D11, DXMT 0.80 | no Metal view (blocker 10) | pass with Microsoft's d3dcompiler_47, fails with Wine's (blocker 11) |
| OpenGL, Apple's GL 4.1 | pass | pass |

Native Metal passes as the control. A pass here means the renderer came up on the requested path and produced 360 frames. The probe does not capture an image, so it says nothing about whether the picture is right. The frame times in the json files are not performance numbers either: the scene is too light and some paths get capped by the display.

### unreal-blocks

1280x720 windowed, Sikarugir Wine. Frame times come from the engine's own CSV profiler, second half of 1200 frames. "pass" in a result file only means the engine rendered all of them. "partial" means it recorded fewer than it was asked for, because the time limit came first or the game went away without a fatal error in its log. Whether the picture is right is judged from the screenshot.

| Path | Unreal 4.27.2 | Unreal 5.8.2 |
|---|---|---|
| D3D11 on DXMT 0.80 | correct, frame p50 4.7 ms | assert at startup (blocker 5) |
| D3D11 on DXVK fork, KosmicKrisp 20261102 | correct, frame p50 17.4 ms (blocker 7) | assert at startup (blocker 5) |
| D3D11 on DXVK fork, KosmicKrisp lab | correct, 28.1 ms under load | assert at startup (blocker 5) |
| D3D12 on Wine's vkd3d, KosmicKrisp 20261102 | dies creating a query heap | dies creating a query heap |
| D3D12 on Wine's vkd3d, KosmicKrisp lab | runs, **image wrong** (blocker 2), 25.8 ms under load | runs, **image wrong** (blocker 2), SM5 renderer only (blocker 3), 78.8 ms under load |
| D3D12 on Wine's vkd3d, MoltenVK | starts, about 2 frames per second | dies creating a query heap |
| D3D12 on vkd3d-proton 3.1, KosmicKrisp | no adapter (blocker 1) | no adapter (blocker 1) |

The three D3D11 runs on Unreal 4 draw the same image (the screenshots differ by 0.2 of 255 on average). The lab build rows were measured while the machine was busy with other work, so their times cannot be compared with the rows above them.

### games, 2026-12-03

1280x720 windowed, Sikarugir Wine unless a row names one of MaPC's engines. Frames per second are presented frames over time in the second half of each run. The machine was in use during these runs (load average 5 to 7), so only large differences mean anything. Whether the picture is right is judged from the screenshots. A row that says "by number" had its capture compared with the DXMT one by a script and has not been looked at.

Quake starts in the first level and stands still. Vsync is off and the game's own limit is set to 1000 frames per second.

| Path | Quake | Frames per second |
|---|---|---|
| D3D11 on DXMT 0.80 | correct | 232 |
| D3D11 on DXVK fork, KosmicKrisp 20261102 | correct | 214 |
| D3D11 on DXVK fork, KosmicKrisp lab | correct | 214 |
| D3D11 on DXVK fork, MoltenVK 1.4.0 | no D3D11 device (blocker 13), the game falls back to its Vulkan renderer | |
| Vulkan on KosmicKrisp 20261102 | runs, **most of the level is not drawn** (blocker 12) | 267 |
| Vulkan on KosmicKrisp lab | same picture | 250 |
| Vulkan on MoltenVK 1.4.0 | same picture | 193 |
| D3D11 on MaPC engine 1.0.1 (DXVK-macOS 1.10.3 on MoltenVK 1.4.0), 2026-12-04 | correct | 228 |
| D3D11 on MaPC engine 2.0.2 (DXMT 0.80), 2026-12-04 | correct | 228 |
| D3D11 on DXVK fork, KosmicKrisp 20261128_1, 2026-12-05 | same picture as DXMT, by number | 238, with the game in front |

The three D3D11 screenshots differ by at most 0.5 of 255 on average, the three Vulkan screenshots by about 0.1. The two MaPC screenshots show the same view as the DXMT one (0.0 and 0.6 apart on the coarse grid). MaPC's old DXVK 1.10.3 does get a D3D11 device on MoltenVK 1.4.0, where the DXVK 3.2 fork gets none (blocker 13).

INSIDE goes from the title screen into the game, walks right for six seconds and stops. The game syncs to the display, 120 Hz here.

| Path | INSIDE | Frames per second |
|---|---|---|
| D3D11 on DXMT 0.80 | correct | 112 |
| D3D11 on DXVK fork, KosmicKrisp 20261102 | runs, **the boy is not drawn** (blocker 1) | 61 |
| D3D11 on DXVK fork, KosmicKrisp lab | same | 60 |
| D3D11 on DXVK fork, KosmicKrisp 20261102, with Unity's GPU skinning switched off in the game's settings | correct | 120 |
| D3D11 on DXVK fork, MoltenVK 1.4.0 | Unity's crash dialog at startup, no D3D11 device (blocker 13) | |
| D3D11 on MaPC engine 2.0.2 (DXMT 0.80), 2026-12-04 | the boy is drawn, same picture as DXMT | 114 |
| D3D11 on MaPC engine 1.0.1 (DXVK-macOS 1.10.3 on MoltenVK 1.4.0), 2026-12-04 | runs, **the boy is not drawn** (blocker 1) | 65, 59 and 113 in three runs |
| the same, with the Mac's own time zone instead of UTC | black picture (blocker 14) | |

INSIDE on DXVK is the first run here that looks healthy and leaves out the one thing that matters. Forest, fog and camera are there, and the camera follows the boy as he walks, but he is not drawn. Unity 5 skins characters on the GPU through Direct3D stream output when a project has GPU skinning on, and INSIDE has it on. DXVK implements stream output with Vulkan transform feedback. KosmicKrisp has none, and DXVK then fails `CreateGeometryShaderWithStreamOutput` first thing, without a log line (`src/d3d11/d3d11_device.cpp` in the fork). The game carries on without its skinned meshes and at half the frame rate. The call itself was not traced. The evidence is DXVK's source plus one test: `INSIDE_CPU_SKINNING=1` clears the GPU skinning flag in the player settings of the run's clone (one byte), and the same path then draws the boy and holds 120 (`inside-d3d11-dxvk+cpuskin`).

MaPC's first engine, the one it picks for this game, loses the boy the same way. Its DXVK 1.10.3 runs on MoltenVK, which has no transform feedback either, and says so in the log (`CreateGeometryShaderWithStreamOutput: Transform feedback not supported by device`). The two MaPC rows were judged by number first. The boy is where the DXMT capture and the DXVK capture differ, an area of 71 by 138 pixels in the 2560 wide capture. In that area the capture from MaPC's first engine is 1.1 of 255 away from the one without the boy and 10.0 from the one with him. On its second engine a figure of the same width and brightness stands there, about ten pixels further right. Looked at afterwards, side by side with the DXMT capture, the boy is there on the second engine and missing on the first. The frame rate on the first engine was 65, 59 and 113 in three runs in a row, and the run at 113 is the one whose capture was checked for the boy. So the half rate is not a fixed cost of the missing stream output, and the 61 and 60 on KosmicKrisp above were one run each.

Mortal Shell goes through its five first-start screens, starts a new game and stands in the first area. The run waits for the line of text the game shows before that area fades in, so every path is measured at the same moment. Vsync is off. A first start times the GPU and picks the quality from the score, and the score depends on the path (24 on vkd3d, 40 to 47 and 105 to 110 on DXVK with the two driver builds, 78 to 91 on DXMT), so runs ended up on different presets. The recipe replaces the thresholds: every path gets the High preset at 87 percent resolution scale, and each result lists the settings the game ended with.

| Path | Mortal Shell | Frames per second |
|---|---|---|
| D3D11 on DXMT 0.80 | correct | 73 |
| D3D11 on DXVK fork, KosmicKrisp 20261102 | **never gets past the loading screen before the main menu** (blocker 16) | |
| D3D11 on DXVK fork, KosmicKrisp lab | correct, same picture as DXMT | 47 |
| D3D12 on Wine's vkd3d, KosmicKrisp 20261102 | error box at startup: "Out of video memory trying to allocate a rendering resource" | |
| D3D12 on Wine's vkd3d, KosmicKrisp lab | correct, same picture as DXMT | 40 |
| D3D11 on DXVK fork, KosmicKrisp built from Mesa main `88cac0c` with patch 4, 2026-12-04 | correct, same picture as DXMT | 46 |
| D3D11 on DXVK fork, KosmicKrisp built from Mesa main `88cac0c` as it is, 2026-12-04 | **never gets past the loading screen before the main menu** (blocker 16) | |
| D3D11 on MaPC engine 2.0.2 (DXMT 0.80), 2026-12-04 | correct, same picture as DXMT | 71 |
| D3D11 on MaPC engine 1.0.1 (DXVK-macOS 1.10.3 on MoltenVK 1.4.0), 2026-12-04 | **loses its GPU device after the main menu**, then Unreal's crash reporter (blocker 18) | |

D3D12 ran twice with this recipe (38.8 and 39.5). Runs from before the recipe waited for that line of text gave 66 and 71 on DXMT, 46 on DXVK and 39 on D3D12. All of these ran with the lid closed, one after the other, and the system log shows macOS reporting thermal pressure (level 1 or 2, where 0 is none) during the measured part of each of the three runs in the table. A cool machine may be faster. The pictures were compared by number at full capture size and without the HUD corner: against the DXMT capture, 0.5 percent of the pixels differ by more than 16 of 255 on DXVK and 0.1 percent on D3D12, and the amount of edges is the same in all three. Looked at afterwards, at the size the screenshots are saved in (960 pixels wide), the three show the same view: fog, the arches, the character in the middle, and none of the dotted lines of blocker 2. The error box on the stock driver was not traced. Unreal 4.27 failed on that driver at a query heap of 65536 entries, which lab patch 3 fixes, and that is the likely cause here too.

The four rows of 2026-12-04 ran with the lid open and under thermal pressure 2, one after the other. The lab's DXMT path gave 74 in the same hour. Against that run's capture, at full size and without the HUD corner, 0.1 percent of the pixels differ by more than 16 of 255 on the Mesa main build with patch 4 and on MaPC's second engine. Looked at side by side afterwards, the three show the same view. On MaPC's first engine, the one it picks for this game, the menus run at 30 frames per second, the game's own GPU score is 31 where DXMT gets 80, and the main menu takes 36 seconds to come up (5 on DXMT). After NEW GAME, Metal stops taking the game's command buffers (`kIOGPUCommandBufferCallbackErrorSubmissionsIgnored`), MoltenVK reports the device lost, and Unreal ends with a fatal error in `D3D11Query.cpp`.

Metro 2033 Redux does not get into its menu. Of the two things in the way, the sign-in is solved and the other is not.

**The sign-in.** Started offline, with the arguments the Epic launcher would pass but without a sign-in code, the game shows no window. It asks the system to open `https://www.epicgames.com/activate`, Epic's page for confirming a sign-in with a code, and waits. On the first two tries, before links were kept inside Wine, that page came up in the Mac's browser. Started online, the way the launcher starts it, the game asks for the same page. Without an answer it gives up after about 605 seconds and goes on without a sign-in. With the code confirmed in a browser (`SIGNIN=1`, once), it opens its window 18 seconds after the start and stores the sign-in in the Windows credential store. With that store put back into a fresh prefix the game no longer asks, and its window is up after 5 to 9 seconds on all four paths tried, two different Wine builds among them. The runner does that by itself now.
**The devices.** Signed in or not, the game crashes within a second of opening its window. It creates a Direct3D 11 device and then a Direct3D 12 device, and uses each without checking that it got one. That is from Wine's own call trace on the first and third path of this table:

| Path | What the game gets | Where it stops |
|---|---|---|
| D3D11 on DXMT 0.80 | a Direct3D 11 device. `D3D12CreateDevice` then fails, because Wine's Direct3D 12 does not accept an adapter from DXMT's DXGI | reads through the Direct3D 12 device it does not have |
| D3D11 on DXVK fork, KosmicKrisp 20261102 | the same. DXVK's DXGI turns down the same two interface queries | the same place |
| D3D12 on Wine's vkd3d, KosmicKrisp lab | no Direct3D 11 device. Wine's own Direct3D 11 fails to create one, three times | reads through the Direct3D 11 device it does not have, before it has asked for Direct3D 12 |
| MaPC engine 1.0.1 (DXVK-macOS 1.10.3 under Wine's own DXGI, MoltenVK 1.4.0) | gets further. DXVK then says it cannot export a semaphore and cannot make a shared handle | a call through a null pointer |
The game's renderer setting changes nothing (`r_api` 0 and 1 in a `-cfg` file, and no file), and neither does hiding Wine's Direct3D 12 library from the game. The last row was not traced. A guess from DXVK's two lines: both devices are there, and the game then tries to share a fence between them.

So this build needs Direct3D 11 and Direct3D 12 side by side, and most likely objects shared between the two (blocker 17). The four `metro2033` results are these four rows. Nothing about the 4A Engine has been measured.

## What the lab patches fix

All four are in `stack/kosmickrisp/patches`, against Mesa main. None has been through the Vulkan conformance suite yet, and none has been sent to Mesa. Mesa takes a patch from the person who submits it, with the commit message in that person's own words, and wants a `Generated-by: LLM` or `Assisted-by: LLM` line when a language model wrote code (`docs/submittingpatches.rst`). The code and the commit messages of these four were written with an AI model. They are a starting point for a submission, not one.

1. **Timestamp query pools larger than 4096.** One Metal counter heap holds 4096 entries. Unreal 5 asks for 8192 with its first command list and treats the failure as fatal. The pool now spans several heaps.
2. **Depth format in a color slot.** vkd3d turns `DXGI_FORMAT_R32_FLOAT_X8X24_TYPELESS` into a depth format, and Unreal 5.8 creates pipeline states with it as a render target. Metal aborts the process while validating the descriptor. The slot is now left unused. The real fix belongs in vkd3d.
3. **Occlusion query pools tied to the visibility buffer.** Every query of every pool held one of the device's 32768 visibility slots for the life of the pool. Unreal 4 creates one heap of 65536, Unreal 5 keeps 8192 per command list. A command buffer now borrows a slot only while it counts a query and copies the count to the pool afterwards.
4. **Hull shaders that take 17 seconds to compile.** Mesa lowers a hull shader's inputs and outputs by calling small library functions, up to three per access, and the helper that inlines such a call renumbered every value of the shader after each one. A hull shader of Mortal Shell has 7,578 accesses and 78,766 values going in, so this one pass took 17 to 18 seconds, again for every pipeline that uses the shader. Unreal ends the game when its render thread has not answered for 120 seconds, and that happens while the main menu loads. The inlined values now get their numbers the way any new instruction does, and the pass takes 0.1 seconds. Unlike the other three this is in Mesa's common compiler code (`nir_inline_function_impl`, `nir_call_serialized`). The tessellation lowering that runs into it is shared by KosmicKrisp and the two Asahi drivers. Mesa main of 2026-12-04 (`88cac0c`) still has the same code in both files. Mortal Shell on DXVK ran on two drivers built from that commit. On the one built as it is, the game stops at the loading screen before its main menu and Unreal's watchdog ends it after 120 seconds. On the one with the patch, the main menu is up 13 seconds after the last settings screen and the game runs at 46 frames per second (`mortalshell-d3d11-dxvk+kk-main` and `+kk-up`). Main of 2026-12-05 (`4b535462`) still has the same code, and the change merges onto it without a conflict.

## Open blockers

Entries 1 to 11 came from the test titles and are in order of importance. Entries 12 to 18 came from the game runs and are not ranked yet.

1. **KosmicKrisp has no `VK_EXT_transform_feedback`.** vkd3d-proton refuses any device without it (`vkd3d_init_device_caps`). DXVK starts without it but then has no Direct3D stream output, which Unity 5 games with GPU skinning depend on: INSIDE loses its character (see the games results). MoltenVK has none either, so the same happens on MaPC's first engine. Owner: Mesa KosmicKrisp. Large.
2. **D3D12 through Wine's vkd3d on KosmicKrisp draws the scene wrong.** Both Unreal versions show dotted light blue lines along the edges of the blocks, and the Unreal 4 frame is blurred, where the D3D11 image of the same view is clean (compare `ue4-d3d12-vkd3d+kk-lab.jpg` with `ue4-d3d11-dxmt.jpg`). D3D11 through DXVK on the same driver build is correct, so the driver handles this scene. Whether vkd3d or a driver path only vkd3d uses is at fault is not known yet. Mortal Shell (Unreal 4.25) on the same path and driver matches its D3D11 capture, by number and to the eye, so it is not every Unreal 4 scene.
3. **Wine's vkd3d only offers feature level 11_0 and shader model 6.0 here.** Unreal 5 then drops to its SM5 renderer: no Nanite, no virtual shadow maps. Getting past it means vkd3d-proton (blocker 1) or finding what vkd3d is missing on this driver.
4. **vkd3d passes depth formats as color attachment formats** (lab patch 2 only hides it). Owner: vkd3d.
5. **Unreal 5.8 on D3D11 asserts in `FD3D11DynamicRHI::PollQueryResults`**: a `TOptional<FTimestampCalibration>` is never set. Same on DXMT and on DXVK with KosmicKrisp, so it is about how timestamp queries behave on this GPU. Owner: not known yet.
6. **Unreal 4 D3D12 on vkd3d and MoltenVK runs at about 2 frames per second.** Not looked into, MoltenVK is no longer the driver to target.
7. **DXVK on KosmicKrisp is 3.7 times slower than DXMT** in Unreal 4 (17.4 ms against 4.7 ms a frame, both on a quiet machine). In Quake, a much lighter scene, the two are within 10 percent. In Mortal Shell, at the same settings and view, DXVK on the lab build reaches 47 frames per second where DXMT reaches 73. Cause not known yet.
8. **The KosmicKrisp 20261128 build crashes on macOS 26.** It was built with a macOS 27 deployment target, so a `@available(macOS 27, *)` check around `-[MTLTextureViewDescriptor setMinLOD:]` is compiled out. `stack/shims/kk-minlod.c` works around it, the lab build does not have the problem. Owner: Sikarugir-App/mesa-kosmickrisp packaging. Reported on 2026-12-04: https://github.com/orgs/Sikarugir-App/discussions/315 (that repository has no issue tracker). Fixed about eight hours later in the rebuild `20261128_1` ("corrected deployment target to macOS 26.0"): both architectures have a 26.0 target again. Checked here on 2026-12-05 without the shim: Godot on Vulkan and Quake's D3D11 renderer through DXVK run on it, where the old build still crashes in the same Godot test.
9. **Upstream DXVK needs `fillModeNonSolid`**, which KosmicKrisp does not offer. Only the Sikarugir fork runs.
10. **Upstream Wine cannot host DXMT.** DXMT needs symbols from `winemac.drv` that only CrossOver-based builds such as Sikarugir's export.
11. **Wine 11.0's HLSL compiler cannot build ANGLE's shaders on DXMT** (vkd3d-shader error E5022 on resource arrays). Microsoft's compiler, which most games ship anyway, can.
12. **Quake's own Vulkan renderer leaves most of the level out, on both Vulkan drivers.** The status bar, the crosshair and a few floor polygons of other rooms are drawn. The walls and the weapon are not. It runs at 190 to 270 frames a second and no log has a complaint. The picture is the same on KosmicKrisp (both builds) and on MoltenVK, while the game's D3D11 renderer draws the same scene correctly through DXVK on the same KosmicKrisp. Two guesses did not change it: KosmicKrisp's option that forces invariant vertex positions (`vs_position_always_invariant=true` in the environment, not confirmed to have taken effect) and MoltenVK without Metal fast math (`MVK_CONFIG_FAST_MATH_ENABLED=0`). Cause not known yet. It matters because Vulkan-only games have no other path.
13. **The DXVK 3.2 fork finds no adapter on MoltenVK 1.4.0** (`Skipping: Device does not support required feature 'shaderCullDistance'`). D3D11 through DXVK 3 therefore needs KosmicKrisp, and with it macOS 26. Nothing to fix here: MoltenVK is deprecated, and DXMT covers D3D11 without Vulkan.
14. **Wine has no name for the host time zone in a year when the zone's rules change, and old Mono cannot take that.** macOS's zone data keeps America/Edmonton on UTC-6 from 2026-11-01 on. Wine (11.0 and 11.21) looks for a Windows zone with the host's offset and this year's two switch dates, finds none (`find_reg_tz_info Can't find matching timezone information`), and leaves the zone name empty. Unity 5.6's Mono then throws `NotSupportedException: Can't get timezone name` from `DateTime.Now`: INSIDE presented over 100 frames a second, all black, and logged exceptions in every one of them. The runners set `TZ=UTC` for the Wine process. MaPC's first engine (Wine Staging 11.18) gives the same black picture with the Mac's own zone (`inside-mapc-auto+hosttz`), and MaPC's launcher passes no time zone on, so that is what its users get. Owner: Wine.
15. **Long first starts.** The first INSIDE run on DXVK and KosmicKrisp showed its window after 3 seconds and then presented almost nothing for 39 seconds. Later runs are steady after 8 to 10 seconds, DXMT after 7. The two runs with a changed set of shaders (GPU skinning off) took 22 and 31 seconds. Metal's shader cache for the Wine process is the likely difference, but the runner cannot start a run with that cache empty yet, so this is an observation, not a measurement.
16. **The KosmicKrisp builds people download stall on large hull shaders.** Mortal Shell on DXVK does not get past its loading screen on the 20261102 build. A sample of the process shows the thread that creates pipelines inside the tessellation lowering the whole time, and after 120 seconds Unreal's own watchdog ends the game (`GameThread timed out waiting for RenderThread`). Timed on the lab build without patch 4: 17 to 18 seconds per pipeline, several pipelines in a row. Lab patch 4 removes that cost and the game runs, but the patch still has to get into Mesa and into those builds. Mesa main of 2026-12-04 stalls the same way without it. Even with it the main menu takes 13 to 30 seconds to load on DXVK, against 5 on DXMT.
17. **Metro 2033 Redux needs a Direct3D 11 and a Direct3D 12 device side by side, and no path here has both.** See the games results. DXMT and DXVK give it Direct3D 11, but Wine's Direct3D 12 only works with Wine's own DXGI, and Wine's own Direct3D 11 gets no device on a Mac. vkd3d-proton is the Direct3D 12 that pairs with DXVK, and it needs transform feedback (blocker 1). On MaPC's first engine, where both devices seem to come up, the game goes on to share objects between them, which nothing here supports. Owner: blocker 1 first, then shared resources in Wine. The sign-in half is solved in the runner. It comes from Epic's online services library, which has no launcher overlay under Wine to approve the game with, so other games that sign in the same way will want the same one confirmation in a browser.
18. **MaPC's own pick fails where its other engine works.** For every game here MaPC's launcher picks the first engine, DXVK-macOS 1.10.3 on MoltenVK. On it INSIDE has no boy and Mortal Shell loses its GPU device after the main menu. On the second engine, DXMT, both run and draw the same picture as the lab's DXMT path. Owner: MaPC's engine choice.

## Caveats

- The Sikarugir engine exits with status 1 and no message unless the environment variable `SikarugirAppWine11` is set. Its launcher sets it. `lib/wine-env.sh` sets it too so the engine can be measured, but that is not a setup the Sikarugir team supports. Ask them, or build Wine from source, before depending on it. MaPC's open engine repo (`abduzeedo/mapc-engine`) has a pinned script that builds Wine from CodeWeavers' CrossOver source, the same base. Not tried here.
- KosmicKrisp 20261102 is still the default, because the results were taken on it. 20261128_1 runs unmodified too.
- Godot is pinned to 4.5 to match an earlier benchmark, not because it is the newest.
- Both Unreal titles are simulator test levels. They are packaged like games but are much lighter than one.
- The lab patches change how occlusion queries work for every application. Only the titles above have been run on them.
- Patch 4 changes function inlining for every Mesa driver that calls precompiled library functions. It has only run in KosmicKrisp, with the titles above.
- The game runs cover the first minute of three games. Nothing here says a game can be played through.
- Game frame rates were taken once each, on a machine in use. A repeat can differ by 10 percent, and by far more when something else loads the machine.
- The app in front can hold a game window that is not in front to the display's 120 Hz. With Brave in front, Quake on DXMT with vsync off came out at 119.8 and 120.0 frames per second. With Finder in front, in between those two runs and after them, 230.6 and 233.5 (`quake-d3d11-dxmt+front_brave` and `+front_finder`, 2026-12-04). That fits the night before, when every run was held to 120 after a game's link had brought Brave to the front, and was back at 233 with a terminal in front. What it is about Brave is not known. One run has had the game itself in front, the way a player has it, and was not held: Quake on DXVK at 238 (`quake-d3d11-dxvk+kk-20261128_1`). No number in the tables is from a held run. Results record the app in front now (`machine.front_app`). Before comparing frame rates, run `quake-d3d11-dxmt`: about 230 means presents are not being held back.
- The runs of 2026-12-04 were taken on a machine short of memory: measured between two of them, 59 GB of swap were in use on this 24 GB Mac, with many other apps open.
- The MaPC rows use MaPC's engines and its open launcher code, not its app. Whatever the app does on top of those is not in them.

## Next

1. Transform feedback for KosmicKrisp (blocker 1). It now costs a real D3D11 game its character, not only vkd3d-proton its device. Coordinate with the people already working on the driver.
2. Find why D3D12 through vkd3d draws wrong (blocker 2).
3. Find what Quake's Vulkan renderer is missing (blocker 12), starting with the Vulkan validation layer.
4. A recipe for Torchlight II (OGRE, 32-bit). Metro 2033 Redux waits for a path with both Direct3D devices (blocker 17), there is nothing left to try in its recipe.
5. Run the Vulkan conformance tests for queries and tessellation on the lab build. Patches 1, 3 and 4 can then go to Mesa, sent by a person and in that person's words. Patch 4 is small, does not depend on the others, and has run on Mesa main with and without.
6. Find what the Unreal 5 timestamp calibration needs (blocker 5).
7. Add the closed reference stack (CrossOver, D3DMetal) as a baseline.
8. Tell MaPC what its two engines did here (blocker 18, and the time zone in blocker 14).
9. Find what it is about the app in front that holds a game to the display rate.
10. Run the game set on `20261128_1`, the newest build people can download.
11. Start the second half of the goal: a command that starts a game for real (its own prefix, saves kept, no time limit) on the path that tested best for it. Read the other projects that run games on these parts for what they have solved already (store clients, launch options, per-game fixes), and check each license before taking anything.

## License

MIT, see `LICENSE`. It covers the scripts, the patches and the text in this repository. The patches in `stack/kosmickrisp/patches` change Mesa files that are MIT licensed too. The screenshots under `results/` show games and test levels that belong to their owners and are not covered. Nothing the scripts download (Wine builds, drivers, games) is part of the repository.
