Yes. The EBOOT evidence points to this:

The choices are not failing at the final glyph renderer. `0xc6f4`, `0xc998`, and `0xc5c8` are unchanged between JP and Spanish EBOOT. The thing that needs patching is the choice/menu text walker that feeds glyph IDs into those renderers.

The Spanish EBOOT already patches one text walker at `0x3d610`, especially around:

- VMA `0x3d6a8`, file `0x3d728`
- VMA `0x3d6b4`, file `0x3d734`
- VMA `0x3d6f0-0x3d700`, file `0x3d770-0x3d780`

That patch changes the original 16-bit walk into a byte-oriented Spanish-low walk: it stops using `lhu`, advances by `1` byte instead of `2`, and increases the max character count.

The negotiation choice/menu renderer appears to be a separate fixed-cell path around:

- VMA `0x35c10-0x365b8`
- file `0x35c90-0x36638`

That region was also modified in the Spanish EBOOT from many `lhu`/16-bit draws into `lbu` byte draws plus helper calls, but it still behaves like a fixed menu blitter. It is not the normal dialogue parser, so it does not properly consume full `spanish-low` entries with wrapper/control structure like `01 2c ... 01 2b` / `80 xx`.

So the patch needed is not “change the glyph routine.” It is:

1. Hook the negotiation choice text population/walk path before it reaches the fixed choice drawing loop.
2. Decode Spanish-low there exactly like dialogue text:
   - skip `01 2c`
   - skip/handle `01 2b`
   - interpret `80 xx` as control/terminator, not printable glyph bytes
   - emit the low-byte glyph IDs the menu blitter expects
3. Feed the cleaned glyph stream into the choice buffer used by the `0x35c10` draw loop.

The likely entry/state link is the call at `0x35c08` to `0x3d5b8`, where the selected negotiation text id is set as `choice_index + 45`. The actual patch target should be the code that fills the stack/menu buffer consumed immediately after that, not `0xc998` itself.

Bottom line: Spanish-low choice support needs a parser bridge for the negotiation menu path. The renderer can draw the bytes once they are normalized; it is currently being handed bytes/control metadata in a format that path does not understand.
