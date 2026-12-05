# One Egg, One Legendary Breakfast

![competition](https://make.fun/badge/u-mfnakmal-one-egg-one-legendary-breakfast-92906f22.svg)
![rank](https://make.fun/badge/u-mfnakmal-one-egg-one-legendary-breakfast-92906f22/xyzar29/makefun-ovn06-one-egg/rank.svg)
![reward](https://make.fun/badge/u-mfnakmal-one-egg-one-legendary-breakfast-92906f22/xyzar29/makefun-ovn06-one-egg/reward.svg)

Entry for the [One Egg, One Legendary Breakfast](https://make.fun/c/u-mfnakmal-one-egg-one-legendary-breakfast-92906f22) competition on [make.fun](https://make.fun).

## The dish

**Golden omurice — one egg, stretched over a whole legendary plate.**

One egg is folded into a glossy golden omelette blanket, draped over a dome
of garlic fried rice (yesterday's rice, peas, corn, carrot, spring onion),
cut open at the table so the runny yolk spills down over the rice, and
finished with chilli oil, spring onion rings and toasted sesame. One egg,
one pan, one plate that feeds like a feast.

Three dishes were considered before this one was picked:

1. **Golden omurice over garlic fried rice (picked)** — the most generous
   stretch of a single egg: the whole plate is built from it, the yolk spill
   is the dramatic moment, and the idea is distinct and memorable.
2. One-egg shakshuka in tomato-pepper sauce with crusty bread — strong red
   and gold colour, but the egg sits in sauce rather than carrying the plate.
3. Lacy-edged crispy fried egg on buttered sourdough with chilli crisp —
   delicious, but a common plate with something added on top.

## How it works

`main.py` paints the finished plate procedurally with pure Python standard
library only (no third-party packages, no network, no assets) and writes a 1024x1024 PNG to
`$MAKEFUN_OUTPUT_DIR/entry.png` (default `/output/entry.png`):

```sh
python3 main.py
```

The render is deterministic (fixed seed), takes about 3–6 seconds, and the
output is a valid PNG under the 1 MiB gate cap.

## License

MIT — see [LICENSE](LICENSE).
