# Side checks, 2026-10-31: optimal claim breadth and fee prices

Core software sample (class AND text rule, filed 2001–2014, expedited applications
excluded), rebuilt from scratch on 2026-10-31. Both rules were written into `README.md`
and pushed before any data was built. Intervals are 95%, clustered by holder.

## Is there an optimal claim breadth?

**Verdict: BROADER IS BETTER**, at every fee stage and in every spec. The project lead asked whether
renewal peaks short of the broadest claims, as value ≈ P(valid) × scope suggests. Within
the range of claims the USPTO actually issued, it does not.

`src/optimum.py`, `output/core/optimum_*.csv`, `optimum.png`. Fee decisions with all four
Phase 3 indicators: 436,841 decisions on 192,798 patents. Breadth = words in the first
independent claim at grant, in deciles over patents (medians 88, 118, 140, 160, 181, 203,
229, 261, 307, 409 words). Holder × grant year, CPC subclass × grant year and entity
effects.

12th-year fee, spec B (governs; base 65% paid), pp paid relative to the longest decile:

| Decile | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Median words | 88 | 118 | 140 | 160 | 181 | 203 | 229 | 261 | 307 | 409 |
| pp vs decile 10 | **+12.5** (5.5, 19.6) | +9.8 | +7.8 | +6.2 | +6.5 | +5.2 | +4.0 | +3.3 | +2.0 | 0 |

- The shortest decile pays most at every stage (4th +11.2, 8th +10.6, 12th +12.5 pp) and no
  decile beats it. Spearman ρ between decile and coefficient is −0.99 to −1.00.
- The quadratic finds no interior peak. At the 4th-year fee b₂ = −0.39 (−0.86, 0.09) with
  its vertex at about 25 words, far below the shortest claims issued. At the 8th and 12th
  the curvature is slightly convex and not distinguishable from zero.
- Holding the examiner fixed (spec C) barely changes the profile (12th-year decile 1: +10.7).
  Breadth helps even among claims the same examiner allowed.
- Words × leniency on the 12th-year fee: −0.01 (−0.32, 0.30). Breadth helps as much when a
  lenient examiner allowed it as when a strict one did.

Reading. The turnover the model predicts would sit among claims too broad to survive
examination, and examination removes them before they reach the sample. The H2 result
(lenient examiners' marginal grants renew less) still holds, but it does not run through
breadth: within the issued range, a shorter claim is worth more to its owner whoever allowed
it. Renewal measures private value, and broad claims that are less likely valid may still be
worth paying for, which fits the earlier crowded-art conjecture.

What would overturn it: a measure of breadth that counts limitations rather than words
(word count rewards drafting style), or an outcome that prices validity directly, such as
PTAB or court invalidity, showing the broadest decile failing more often than its renewal
advantage implies.

## Does renewal respond to fee prices, and whose?

**Verdict: INCONCLUSIVE.** The test cannot detect any price response to compare holders
against.

`src/fees.py`, `output/core/fees.csv`, `fees_counts.csv`. Fee history (large entity, from
USPTO sources listed in the README): 980/2,480/4,110 → 1,130/2,850/4,730 on 2011-09-26 →
1,600/3,600/7,400 on 2013-03-19 → 2,000/3,760/7,700 on 2020-10-02 → 2,150/4,040/8,280 on
2025-01-19. Decisions due within 24 months of each change, minus the 6 months either side
when an owner could choose the price: 201,137 with a holder history and the Q index.

| Low-Q decisions (governs), pp paid per log point of fee | Estimate |
|---|---|
| β, other holders | −33.8 (−112.9, 45.4) |
| β, high-renewal holders (top tercile) | −50.1 (−116.8, 16.7) |
| difference | −16.3 (−50.4, 17.7) |

With event × post effects absorbed, the price effect rests on stages whose fees rose by
different amounts at the same change, mainly 2013 (+35, +23, +45 log points) and 2020 (+22,
+4, +4). Those contrasts are too few and too noisy. Without event × post effects the
response is −3.4 pp per log point (−16.7, 9.8): a 35% fee rise would lower payment by about
1 pp, with an interval that allows up to about 6. In 2020 the 4th-year fee rose 22 log points
and its payment rate rose 4 points, about as much as at the 8th and 12th-year stages, whose
fees barely moved.

Reading. Renewal barely responds to the fee, at least at the price changes the USPTO has
made. Fees are small next to what most software patents are worth to their holders, so
almost no patent sits at the margin a price change moves. That rules out using fee changes
to separate holder policy from holder sorting. The question stays open; a design with more
power would need patents near the margin, such as small entities that lost or gained
discounts, or late-life fees on patents whose holders already let siblings lapse.
