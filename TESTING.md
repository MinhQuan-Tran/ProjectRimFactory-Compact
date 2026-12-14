# Project RimFactory - Compact: in-game test checklist

Run through this in game before each release (on RimWorld 1.6 and 1.7 if you can), and keep the log free of this mod's errors. How each feature works is in [DEVELOPMENT.md](DEVELOPMENT.md).

- [x] Attach to unit: a module between two machines lists both (hovering one highlights it); picking one moves it there (art, outline, inspect), "Nearest unit" puts it back, the choice survives save/load and upgrades, and a chosen unit that can no longer reach it falls back to the nearest with a note in the inspect text.
- [x] The architect menu has one button per module type (power core, repair nanites, cryo): a plain Mk I button (no dropdown arrow) normally, a dropdown of every tier in god mode. A selected compact DSU shows the same buttons, each only once researched.
- [x] Selecting a compact DSU or any module linked to it outlines the whole machine (unit and every linked module, one light blue outline); an unlinked module shows none. The unit's inspect panel no longer lists modules or every stored item.

Wall I/O ports:

- [x] Placement: the port needs a wall behind it and a free tile in front; the interaction spot shows while placing.
- [x] Belt input: in input mode, a belt on the port's tile running into the wall hands its items to the port, which stores them (storage full or not allowed: the item stays on the belt).
- [x] Belt output (port's tile): in output mode, items go onto a belt on the port's tile running away from the wall.
- [x] Items tab with a belt: taking an item out puts it on that belt; if the belt is busy, a message shows and nothing spills onto nearby tiles.
- [x] No belt on the port's tile: taking an item out puts it on the port's tile or nearby tiles, never on a belt.
- [x] Belt ending before the port: a belt that stops one tile short of the port's tile holds its item at its end; the port doesn't get it (pawns hauling to the port's tile still work).
- [x] A gravship hull wall counts as a wall for `Placeworker_AttachedToWall`.
- [x] The art sits on the wall in all four directions.
- [x] Input: pawns haul to the port's tile and the items go into the DSU.
- [x] Output: items appear on the port's tile, and min/max settings are respected.
- [x] Advanced: a pawn eating or crafting from the DSU gets the item on the port's tile.
- [x] Storage on the port's tile: a stockpile can't be painted there (RimWorld blocks it), a shelf or other storage can't be placed there ("Can't build storage on a wall I/O port's tile."), and a wall port can't be placed on a tile with storage or its blueprint ("Can't place a wall I/O port on a tile that already has storage.").
- [x] Removing the wall uninstalls the port.
- [x] Gravship jump: the link survives, and the port faces the right wall after landing with rotation.
- [x] Lite Mode on/off: both ports are still buildable, and their costs match PRF's normal and advanced I/O ports.

Compact DSU:

- [x] Build (both versions): `dotnet build Source/ProjectRimFactoryCompact.sln -c Release` gives `Bin/1.6` and `Bin/1.7` DLLs, and the game loads the right one with no errors.
- [x] The research sits after improved wireless storage in the Automation tab without overlapping another project.
- [x] The compact DSU costs the same as PRF's DSU, with Lite Mode on and off.
- [x] Capacity shows 384 by default, follows the slider, and follows PRF's own DSU limit setting.
- [x] Items hauled straight onto the unit by a pawn are counted (stack count, power, ports).
- [x] Join strips: the DSU and modules merge into one machine in every shape, and a lone piece shows none. If strips appear on the wrong sides, the atlas row order needs flipping (`make_compact.py`).
- [x] Modules link through chains and the inspect text shows the owner. With two modules of a type the highest tier is active (the closer one on a tie); the other shows "Inactive", looks separate (no join to its neighbours, left out of the outline) and links nothing behind it; removing the active one makes it active and joined.
- [x] Upgrade: the button places the next tier's blueprint, pawns build it over the old module without deconstructing it first, and the chain stays linked. Note what happens to the old tier's materials (refund or not) and adjust costs if needed.
- [x] Power core arrows spin while linked to a powered DSU, stop when unlinked or unpowered (always spin at Mk IV), freeze when paused, and line up with the module on 1.6 and 1.7.
- [x] Cryo fan blades spin centred in the housing, under the grille.
- [x] Nanites screen: shows the item being repaired (right colours, not stretched), the scan line and heads sit at its health and climb as it repairs, and the wash stays inside the screen; idle shows the wrench with the heads parked; unpowered or unlinked the screen is dark; picking a repair shows the new item at once.
- [x] Pawns haul items straight into a compact DSU (no I/O port) and take them out; PRF's pawn access switch on the unit turns that off.
- [x] A module beside a unit it isn't linked to shows a closed edge on that side; two units side by side don't join; the art updates when a module changes unit.
- [x] Where four linked tiles meet there is no gap, and the corner fill comes and goes as tiles are built and removed.
- [x] Turning off "Animate compact DSU modules" in the mod settings stops them, with every part at rest and still visible.
- [x] Power core: power per stack drops by the tier's share. Mk IV: the unit (with cryo and nanites) works with no power connection and during a solar flare, and still turns off with its switch.
- [x] Several nanites modules on one unit: each repairs a different item; with one damaged item they all work on it; picking the same item for several selected modules stacks them; power is +50 W per module repairing.
- [x] Nanites "Choose repair" button: lists damaged items (most damaged first, the current one marked); picking one switches the repair to it until it is full, then back to automatic.
- [x] Nanites: one damaged stored item gains HP each hour (the most damaged, kept until full, then the next), the module's inspect line names it, and the 50 W shows only while repairing.
- [x] Cryo: stored food doesn't rot and wastepacks don't dissolve while powered. Mk II: a meal cooked with a food poisoning chance loses it once stored.
- [x] A port's bound-storage button lists each network once ("Name (storage network, N units)") and units outside networks by name; picking a network binds every selected port to it, and the button then shows the network's name.
- [x] Networks: join/new/rename/leave work with several units selected. A port bound to any member outputs items from every member and accepts items any member allows. The port's Items tab lists the whole network.
- [x] Advanced port: with the DSUs walled off, a pawn still gets items from any member through the port.
- [x] Orbital trader: bought goods appear inside a compact DSU (split into stacks); with no room they come by drop pod; pawns bought still arrive normally.
- [x] Gravship jump: units, modules and networks come back linked after landing.
