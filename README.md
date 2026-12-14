# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

[![make.fun](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rinoo9/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rank.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)
[![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/rinoo9/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/reward.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

An entry for the make.fun bounty "Loaf Achieved: A Flour-Dusted Robot's
First Sourdough".

`main.py` is pure Python standard library. A small scanline rasterizer
draws a tiny kitchen robot — apron and face dusted white, one glowing eye
squinting with pride — hoisting a hilariously lopsided sourdough loaf on a
tilted wooden board, in a warm kitchen with a tipped flour sack, a mixing
bowl and flour still hanging in the air. The scene is drawn at twice the
final size and box-downsampled for smooth edges, then a hand-rolled PNG
encoder (zlib + CRC) writes one 1024x1024 image to
`$MAKEFUN_OUTPUT_DIR/entry.png` (default `/output/entry.png`), mode 0644.
The output is deterministic: same bytes on every run.

Run it with:

```sh
python3 main.py
```
