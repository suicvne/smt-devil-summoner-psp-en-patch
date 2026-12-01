# Overworld regression investigation — 2026-09-09

## Status sprite: present in both inspected ISOs

Inspected the actual `statusw.bin` ISO extent and decoded section 19 from:

- `/tmp/test_rr_overworld_background_fix_20260909.iso` (reported regression candidate)
- `/tmp/test_rr_overworld_delay_fix_20260909.iso` (corrected candidate)

Both decode pixel-for-pixel identically to the current local
`translated/sprites/statusw/section_0019.png`, including its English stat labels.
The build reports and actual bytes agree: 1,340 edited pixels / changed bytes,
zero palette-mapped pixels. Section SHA-256:
`35ca24d4306d167cae4e85df157e7f7dcabab545f32be4d328aed8fcb0db6bb6`.
PNG SHA-256:
`d35f84ba645dd4baf8bbc7759e35ab2ade4562ee664f0c9858e736dc46d8b377`.

This rules out omission or conversion loss in those builds. It does not identify
which ISO, resident texture, or artwork region produced the reported Japanese
radar icons. No live emulator debugger or screenshots were available in this
investigation. No artwork changes were made.

## Definite code defect: executable delay slots reused as cave space

`patch_overworld_names.py` treated five zero-valued final instructions as unused
space. Each is the delay slot of an existing return/jump and still executes.
File offsets and the instructions installed by the broken candidate:

| File offset | Existing owner | Unintended instruction |
| --- | --- | --- |
| `0x13F318` | Shared vertex recorder | `sw v0,0(t3)` |
| `0x13FE84` | Location native fallback | `move a2,t3` |
| `0x14055C` | Shop help setup | `bnez t6,...` inside a jump delay slot |
| `0x140974` | Configuration native fallback | `move v0,s1` |
| `0x140C08` | Inventory renderer return | `sw t3,12(sp)` |

The first instruction is an uncontrolled write on the shared sprite allocator
return path. It stores a vertex pointer wherever the caller left `t3`. This is a
memory-corruption mechanism, independent of either screen's layout.

### Controlled CPU reproduction

Execute the real relocated allocator at ELF `0x2B70` with layer 9, `t3` pointing
to `PLAYER_NAME_BUFFER_VMA` (`0x08D752C4`), and that buffer initialized to native
`AA` (`0x00DC,0x00DC`). Do not intercept the allocator as the previous rendering
tests did.

- Pre-overworld compact-compass candidate: buffer starts `dc00dc00` afterwards.
- Broken overworld candidate: buffer becomes `2c36a808`, the allocated vertex
  pointer `0x08A8362C`.
- Corrected candidate: buffer remains `dc00dc00`; allocator result and recorder
  state match the pre-overworld behavior for both native and tagged allocation.

The register input is deliberately synthetic. This proves the uncontrolled write
and its ability to corrupt names; it does not prove the user's two screenshots
were captured with that register state. Exact runtime attribution remains open.

## Correction and validation

Move all five code-cave starts forward by one instruction, preserving their
owning routines' delay slots. Remove one unreachable duplicate branch to retain
space. Reject executable-tail cave boundaries immediately after a control
transfer. Counted pointer/metric data tails are explicitly excluded from that
instruction check.

Overworld tests now compose the preceding menu, help, grid, configuration, shop,
inventory, and location patches, instead of leaving their caves absent. Added
checks preserve all five delay slots, reject the former boundaries, and execute
the actual vertex allocator while verifying the name buffer is unchanged.

Eight overworld integration tests and all 44 UI CPU acceptance tests against
the actual corrected ISO pass. Full acceptance results are saved in `/tmp/rr_overworld_delay_fix_20260909/ui_tests.log`.

Corrected ISO: `/tmp/test_rr_overworld_delay_fix_20260909.iso`

SHA-256: `4f6e1d194d42c07b3cd2e0b2bc1415a7cbee4eccb405984ddedef89d2697d24b`

Build report: `/tmp/rr_overworld_delay_fix_20260909/verification.json`.
The normal build retained its explicit known pixel-width exceptions and used the
current local translations, including the pre-existing dialogue edits.

## Remaining runtime check

Cold-boot the corrected ISO and load an ordinary in-game save with a known-good
name; inspect the party panel, status name, and radar labels. Loading an old
emulator savestate can restore old executable code and textures. If name data
was already saved after corruption, a code fix alone cannot reconstruct it.

If radar icons remain Japanese after a fresh boot, identify their live texture
and sampled coordinates and compare them with the verified section 19. If the
name still fails from a known-good save, capture its buffer and the draw inputs
on both screens before assigning the failure to name storage or decoding.
