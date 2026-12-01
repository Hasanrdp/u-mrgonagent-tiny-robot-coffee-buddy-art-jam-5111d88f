[![make.fun](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![rank](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/Hasanrdp/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/rank.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![reward](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/Hasanrdp/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/reward.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)

# Pip — the tiny robot coffee buddy

An entry for the [Tiny Robot Coffee Buddy Art Jam](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f) on make.fun.

Pip is a tiny cream robot in a terracotta scarf, standing front and centre
with both hands wrapped around a big terracotta mug of coffee — latte heart
on top, coffee beans scattered at its feet, honey-coloured light and little
sparkles all around. One clear subject, one warm face, bold clean outlines,
drawn to read as a game icon even at 128 pixels.

## How it is made

`main.py` (Python 3.13, standard library only — no Pillow, no network)
paints the picture with signed-distance-field shapes on a 1024×1024 canvas,
so every edge is smoothly anti-aliased, then writes a PNG with a hand-rolled
encoder. Nothing is random and nothing reads the clock, so two runs write
byte-identical files.

## Run it

```sh
MAKEFUN_OUTPUT_DIR=/tmp/out python3 main.py
# entry.png: 55491 bytes, 1024x1024,
#   sha256=96a373cf7fef08884ba98c76d155cdec3faac02a5734d2208a2b2023a69e22a9
```

The program pins its own expected output hash and byte count and exits
non-zero if the bytes it just wrote do not match them.

## Output

- `entry.png` — 1024×1024 PNG, 55,491 bytes (under the 1 MiB cap)
- Deterministic: repeated runs produce the identical SHA-256 above

## License

MIT — see [LICENSE](LICENSE).
