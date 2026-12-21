# Project RimFactory - Compact: development notes

How the mod works, for anyone reading or changing the code. The player-facing overview is in [README.md](README.md); the in-game test checklist is in [TESTING.md](TESTING.md).

## Wall I/O ports

| Def                  | Based on                                |
| -------------------- | --------------------------------------- |
| `PRFC_WallIOPort_I`  | `PRF_IOPort_I`                          |
| `PRFC_WallIOPort_II` | `PRF_IOPort_II` (advanced, output only) |

They use the same wall-mount system as the core wall lamp and the Replimat Wall Terminal:

- The port stands on the floor tile next to a wall. Its rotation points at that wall, and its art is drawn 0.9 tiles toward it (`drawOffsetNorth/East/South/West`).
- `building.isAttachment` + vanilla `Placeworker_AttachedToWall`: it needs a wall behind it, and is uninstalled if that wall is removed.
- `hasInteractionCell` with no offset: the port's own floor tile is its interaction spot, so it can only be placed where that tile is free, and nothing that would block it can be built there later.
- Walkable, with no movement cost.

Because the port's own tile is the floor tile, PRF's I/O port code works unchanged: pawns, conveyors and pullers use that tile like a normal I/O port.

**Belts.** PRF's port only looks at items lying on its tile, and a belt keeps the item it carries inside itself, so a belt on the wall port's own tile (where it can be built) would be ignored. In input mode, a belt on the port's tile running into the wall gets stuck at the wall with its item, and the port takes that item into storage. A belt only feeds the port when it is built on the port's tile: a belt (or splitter) ending just before it holds its item at its end instead of dropping it on the port's tile. In output mode, and when taking an item out from the Items tab, items go onto a belt on the port's tile running away from the wall; taking an item out then never spills, a busy belt just gives a message. With no belt on the port's tile, taking an item out works like PRF (the port's tile, then nearby tiles) except that tiles with a belt are only used once every other nearby tile is full. PRF's own ports are unaffected (`WallPortBelt` in `HarmonyPatches.cs`).

**No storage on the port's tile.** The port is a storage building but walkable and not an edifice, so RimWorld would let a shelf share its tile; two storage buildings on one tile break hauling there (the port takes the shelf's items, and removing one of them throws errors every tick). `Patch_NoStorageOnWallPort` refuses storage on a wall port's tile, and `PlaceWorker_NoStorageUnderWallPort` refuses a wall port on a tile with storage (blueprints and frames count too).

`1.6/Patches/PRF_IOPort_Names.xml` adds a `Name` to PRF's two I/O port defs, so the wall versions inherit from them and stay in sync with PRF. Costs and research are inherited unchanged, so they always match the original ports, including PRF's Lite Mode adjustments.

## Compact digital storage unit

| Def                           | What it is                                                                                                                                                            |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `PRFC_CompactDSU`             | 1x1 DSU, child of PRF's `PRF_DigitalStorageUnit_I`                                                                                                                    |
| `PRFC_DSUModule_<Type>_Mk<N>` | Upgrade modules: `PowerCore` (Mk I-IV), `RepairNanites` (Mk I-IV), `Cryo` (Mk I-II)                                                                                   |
| `PRFC_CompactStorage`         | Research (Automation tab, Spacer, 3000). Needs PRF's improved wireless storage, Odyssey's basic gravtech (only when Odyssey is active, via `MayRequire`) and a multi-analyzer. Unlocks the DSU and every module tier. |

**The unit.** `1.6/Patches/PRF_DSU_Name.xml` gives PRF's DSU a `Name`, so the compact DSU inherits its recipe, stats, storage settings and Lite Mode changes. PRF's DSU has a base draw of 0 W and uses 10 W per stored stack; the compact DSU keeps that. Its capacity is PRF's DSU limit (PRF's own setting) times the ratio in this mod's settings (10-100%, default 50% = 384 stacks). The limit is applied at startup and whenever the slider moves, and spawned units pick it up at once.

**Modules.** Separate 1x1 buildings. A module links to a DSU by touching it, or a module already linked to it, on a side (no corners; chains can branch). Each module goes to the nearest DSU, ties to the DSU built first. One module of each type is active per DSU: the highest tier, the closest on a tie (any number of repair nanites, all active). An extra one shows "Inactive" and is a break in the chain: its art doesn't join the machine, the selection outline leaves it out, and nothing links through it (modules behind it can still reach a DSU another way). So the active one is the highest tier that still reaches the DSU without the others of its type (a Mk IV linked only through a Mk II leaves the Mk II active), and a type that would be left with nothing active gets its best inactive one back. A module's **Attach to unit** button picks which unit it attaches to when it touches more than one machine (saved; kept through upgrades); if that unit can't reach it, it goes to the nearest. The DSU and modules share link flag `Custom7`, so their textures join into one machine.

| Module                                                                                                                                                                                                                                     | Mk I   | Mk II                                         | Mk III | Mk IV                  |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------ | --------------------------------------------- | ------ | ---------------------- |
| Power core (less power per stored stack)                                                                                                                                                                                                   | -25%   | -50%                                          | -75%   | no power needed at all |
| Repair nanites (max HP per hour on one damaged stored item at a time, most damaged first or the one the player picks, until it is fully repaired; any number per unit, each on its own item or several on one; +50 W each while repairing) | 1%     | 2%                                            | 3%     | 4%                     |
| Cryo (no rot, no wastepack dissolution)                                                                                                                                                                                                    | +200 W | + no food poisoning from stored meals, +250 W |        |                        |

A Mk IV power core makes the unit self-powered: it and its cryo and nanites modules draw nothing, need no power connection, and keep working through outages and solar flares. The on/off switch still turns it off. In code the unit turns its own power switch (`CompPowerTrader.PowerOn`) on while self-powered, because RimWorld leaves it off with no power source; the grid never shuts down parts that draw nothing. I/O ports still need their own power.

Upgrading: every tier is its own def, and all tiers of a type share a `replaceTags` entry. The module's **Upgrade** button places the next tier's blueprint on it; pawns bring the materials and build it straight over the old one (vanilla replace system). Only Mk I is in the architect menu. Costs are per tier in `CompactDSU_Modules.xml`.

**Storage networks.** The DSU's **Link to network** button joins a named network or starts one; **Rename network** and **Leave network** do what they say. The link button's icon (`Textures/PRFC/UI/NetworkLink.png`: three units joined in a triangle with a wireless signal in the middle) comes from `python Tools/Textures/make_ui_icons.py <out_dir>`. Each DSU saves its network name, so networks survive saving and gravship jumps. A DSU in a network answers PRF's storage interface (`ILinkableStorageParent`) for the whole network, by re-implementing it explicitly:

- I/O ports bound to any member see and output every powered member's items, and their Items tab lists the whole network.
- Items coming in go to the member with the highest storage priority, then the most free space.
- An input port mirrors a merged filter: the union of the members' filters, with the highest priority. It is rebuilt every 250 ticks, so edit the members' own storage settings, not the port's.
- PRF's own DSU code still works on each unit alone. Its orbital trade list collects items into a set, so a network's items aren't counted twice.
- One Harmony patch lets advanced I/O ports reach items on any member when the DSUs are walled off (PRF matched by the DSU's single position).

**Built in.** Every powered compact DSU is an orbital trade beacon (PRF's patch covers it). Goods bought from orbital traders go straight into a powered compact DSU that accepts them and has room, a stack at a time; anything left over comes by drop pod.

**Code** (`Source/`): `Shared/` holds the C# for both builds. `ProjectRimFactoryCompact.1.6` (net472, Krafs.Rimworld.Ref 1.6, Lib.Harmony 2.3) builds `Bin/1.6/Assemblies/ProjectRimFactoryCompact.dll`; `ProjectRimFactoryCompact.1.7` (net10.0, Krafs.Rimworld.Ref 1.7.4985-unstable and Lib.Harmony 3.0.0-rc.3, like PRF) builds `Bin/1.7/Assemblies/ProjectRimFactoryCompact.dll`. Both reference PRF's DLL from `PRFModDir` in `Source/Directory.Build.props`: change it if PRF is installed elsewhere. Build with `dotnet build Source/ProjectRimFactoryCompact.sln -c Release`, or open the solution in Visual Studio / Rider. Harmony comes from the Harmony mod, so `0Harmony.dll` isn't copied.

| File                            | What it does                                                                                                                                                                                                                                                                                                                           |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Building_CompactDSU.cs`        | The DSU: power (incl. self-powered Mk IV), cryo Mk II, nanites, network interface, inspect text, network buttons                                                                                                                                                                                                                       |
| `Building_DSUModule.cs`         | Module building, tier data (`DefModExtension_DSUModule`), Upgrade button                                                                                                                                                                                                                                                               |
| `CompactStorageMapComponent.cs` | Works out module chains, networks and cryo-protected cells                                                                                                                                                                                                                                                                             |
| `StorageNetwork.cs`             | Network contents, routing and merged settings                                                                                                                                                                                                                                                                                          |
| `LinkCornerFill.cs`             | Fills the gap where four linked tiles (unit and modules) meet, which the link atlases can't draw                                                                                                                                                                                                                                       |
| `HarmonyPatches.cs`             | Cryo (rot, dissolution), orbital delivery, advanced port reachability, hiding module tiers above Mk I from the architect menu, joining the unit/module art only within a group (a unit and its own modules), storage settings for frames that lack them (fixes "StorageSettings.CopyFrom" errors when a port or DSU finishes building) |
| `PRFCMod.cs`                    | Mod settings (capacity ratio, module animation toggle); at startup sets the compact DSU's capacity and lets pawns store in it and take from it directly (PRF's DSU only allows I/O ports; also raises `maxItemsInCell`, since the 1x1 unit keeps every item on its one cell)                                                           |
| `Dialog_NameNetwork.cs`         | Name box for new and renamed networks                                                                                                                                                                                                                                                                                                  |

## Textures

Wall-mounted art in `Textures/PRFC/WallIOPort/`: a light, futuristic wall unit, rounded on all corners, on the wall edge. The rest of each texture is transparent, so the wall shows through. Each port has `_north/_east/_south/_west` plus `m` mask files. The direction is the wall's side, like the core wall lamp: `_north` means the wall is to the north.

- Normal port: a large status panel that PRF tints through the mask's red parts, blue for input and orange for output.
- Advanced port: a dark visor with a gold frame around it and a small request screen inside. It is output only in PRF, so it has no tint: its mask is all black.

To redraw them, run `python Tools/Textures/make_textures.py Textures/PRFC/WallIOPort` (needs `pip install cairocffi`). `python Tools/Textures/preview.py Textures/PRFC/WallIOPort` writes preview images to the current folder, including a rough night view (it needs numpy and Pillow). Run it from outside `Textures/` so RimWorld doesn't load the previews.

Compact DSU art in `Textures/PRFC/CompactDSU/`: link atlases (4x4 cells; cell `i` = links up 1, right 2, down 4, left 8, counted from the bottom row; the outer 1/8 of each cell is padding) plus icons, for the DSU and each module tier. Texture files are named after the def: `CompactDSU_PowerCore_*`, `CompactDSU_Cryo_*`, `CompactDSU_RepairNanites_*` (the power core's code name, `DSUModuleType.PowerCell`, keeps the old name). The power core's art is arrows chasing round a circle with a power bolt in the middle (one arrow per tier up to three; Mk IV keeps three and lights the bolt).

**Module defs.** Modules can be uninstalled and reinstalled like the unit (minified; the chain re-links on its own). Each tier is its own def, named `PRFC_DSUModule_<Type>_MkI` to `_MkIV` (RimWorld doesn't allow ThingDef names that end in a digit). Every tier has a designation category so RimWorld generates its blueprint and frame (the Upgrade button needs them). Mk II and up are hidden from the architect menu (except in god mode, for testing) by a Harmony postfix on `Designator_Build.Visible`, not by `canGenerateDefaultDesignator=false`: with Ideology that flag marks a building as an ideoligion building, and only some ideoligions' members could then build it ("Only ... can build").

**Animated modules.** Each module's moving parts are separate tile-sized textures, each centred on its pivot, that `Building_DSUModule` draws over the module every frame and turns; the atlas leaves them out, and the icon shows the whole module. The def's `DefModExtension_DSUModule.animParts` lists them in draw order: `texPath`, `speed` (degrees per tick while working, positive = clockwise, 0 = still; use multiples of 0.025 so the loop is seamless, which ConfigErrors checks) and `offset` (pivot offset from the tile centre in tiles, x right, y up; `make_compact.py` prints them).

| Module     | Parts                             | Movement                                                             | When                                      |
| ---------- | --------------------------------- | -------------------------------------------------------------------- | ----------------------------------------- |
| Power core | `_Arrows`                         | spins clockwise, 1.5 deg/tick (one turn per 4 s), same on every tier | linked to a powered DSU (always at Mk IV) |
| Cryo       | `_Fan`, then a still `_FanGrille` | fan spins, 5 deg/tick                                                | linked to a powered DSU                   |

**Repair nanites screen.** The nanites module is a scanner screen showing the item it is repairing (drawn with the item's own map graphic, never tinted or covered), like a barcode scanner: a scan line at the item's health level, a purple wash below it (behind the item), and emitter heads riding rails on the screen's sides at the line's height. With nothing to repair it shows a wrench and the heads rest at the bottom; unlinked or unpowered the screen stays dark. Purple only. The tiers change the hardware:

| Tier   | Look                                                                                                                                           |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Mk I   | One dark rail on the left, thick grey bezel with screws, plain dark screen, flat purple fill below the line                                    |
| Mk II  | Metal rails on both sides with bolts, a grid, a short fading wash                                                                              |
| Mk III | The rails glow and carry HP tick marks, lenses on the heads shine light cones, denser grid, purple edge                                        |
| Mk IV  | Glowing energy rails and bars on all four sides, white heads and line, sparkles in the corners, the module glows; the idle wrench is lit white |

The atlas holds the still hardware. `DefModExtension_DSUModule.screen` (`ModuleScreen`) gives the texture prefix and where the parts go (tiles from the tile centre, y up); `Building_DSUModule.DrawScreen` draws, every frame: `_Wash`, `_ConeL`/`_ConeR`, the item, `_Line`, `_HeadL`/`_HeadR`, `_Sparkles` (idle: `_Idle` and the parked heads). The item shown is looked up again every half second. Its textures are `CompactDSU_RepairNanites_Mk<N>_<Part>.png` (with `_Atlas` and `_Icon`, like the def names). `make_compact.py` makes them and prints each tier's `<screen>` block for the defs; `Tools/Textures/nanites_preview.py <that folder> <item.png> out.png` puts the screen together the way the game draws it.

Animation runs on game time (stops while paused) and tops out at 3 ticks per frame at high speeds. The mod settings have a checkbox to turn it off; every part then rests in place.

Redraw with `python Tools/Textures/make_compact.py Textures/PRFC/CompactDSU`; `Tools/Textures/compact_preview.py <that folder>` lays out sample groups the way the game links them, and `Tools/Textures/anim_preview.py <that folder> out.gif` animates the modules the way the game draws them.

## Credits

Built on [Project RimFactory Revived](https://github.com/zymex22/Project-RimFactory-Revived) (MIT). This add-on uses PRF's classes and textures at runtime and does not ship copies of them. The wall-mount setup follows the core wall lamp and the [Replimat](https://github.com/sumghai/Replimat) Wall Terminal.
