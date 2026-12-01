# Base game files

The build reads the original Japanese game from this directory. **Nothing here
is tracked by git**, and none of it is redistributable — supply your own legally
obtained copy.

## Required

| File | SHA-256 |
| --- | --- |
| `Shin Megami Tensei - Devil Summoner (Japan, Asia).iso` | `48e53b79dffc0ae4ed10a94328f6447278c1669d7acaa130f7b287fae86b6c9c` |
| `ULJM05053_EBOOT.BIN` | `740350f0dc9969662475633f6fceee148d98214256b762aaa7f8efd612f3ca60` |

`ULJM05053_EBOOT.BIN` is the decrypted executable from `PSP_GAME/SYSDIR/` on the
disc image. The build verifies both hashes before touching anything; a mismatch
is a hard error, not a warning.

## Optional — `reference/`

Executables from the Spanish fan translation, used only for reverse-engineering
comparison. The build never reads them.

- `EBOOT.BIN`, `EBOOT_ES_DECRYPTED.BIN`, `BOOT_ES_DECRYPTED.BIN`

## Using files kept elsewhere

Pass `--base-iso /path/to/image.iso` to the build instead of copying anything in.
