# Screenshot follow-up: compendium header and Summon hint

The first screenshot's **Ba** is not truncated. Demon 106's source entry is
`バー`, raw `f6ad000000000000`, with project English name `Ba`.

Moved both Triangle animation phases and the Summon text left by 10 native
pixels. The frame remains at x=297..409; the icon starts at x=311, and the
rendered text ends at x=395, giving equal 14-pixel group margins.

The second screenshot revealed that prior geometry assertions checked the
outer panel rather than the LV boundary. Added a separate 90-pixel static
header-name budget, with final vertices required to end at x<=244 before LV.
The header renders demon 156 as `Nachtkobold`. Other long names have explicit
compact header forms in `translated/compendium_status_EN.json`; original full
names and the wider COMP/list variants are preserved. Header and list chains
reuse the existing name resolver and source-zero text allocations. The larger
shared-name trampoline occupies unused space in the displaced second skill
loop, with overlap, loaded-segment, relocation and source checks retained.

Both screenshot demons are included in full stats/skills page tests. Tests
compare native/patched button events allowing only the requested x change,
check group centering, and test every static header name against the LV edge.
All 19 compendium and COMP analysis tests pass against bytes extracted from
the finished ISO; see [test log](tools/compendium_centered_20260910/iso_tests.log).

Candidate: `/private/tmp/test_rr_compendium_centered_v2_20260910.iso`

SHA256: `b4530693477c28c11b4cba94710d10d67e2e701a22dfee55969209de9cb74a7f`

[Build report](tools/compendium_centered_20260910/verification.json).
The same 21 pixel exceptions and all user sprite input hashes are unchanged.
This update has CPU/geometry verification; ordinary-play visual confirmation
of these latest coordinates remains pending. No PPSSPP access or commit.
