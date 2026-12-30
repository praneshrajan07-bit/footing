# Every trial, and what it showed

All on the State's real record of 29 December 2026: 1,477,498 paid lines, of which 861,356 lie in weeks that the present edition of the law covers. Trials 1 to 4 can be repeated with `python -m footing prove`.

## 1. Was the law read correctly?

| Check | Result |
|---|---|
| Real lines that equal a wage the program read, to the cent (sample of 60,000) | 53.5% |
| The same, when every wage is moved by 37 cents | 1.8%, which is what luck gives |
| Wages read by hand by three examiners who had not seen the program | 76. The program's least wage was never above theirs. It had the very same wage on file in 73; the other three are explained (two add-ons, one residential page) |
| Wages printed on the page the program names | 19,016 of 19,031. The other 15 carry three decimals |

## 2. Does it see underpayment?

Lines that equal the law were cut by a known part and judged again, 3,000 at a time.

| Paid too little by | Called short | Asked about | Missed |
|---|---|---|---|
| 6% | 5.5% | 9.7% | 84.3% |
| 12% | 6.9% | 20.0% | 71.9% |
| 22% | 10.0% | 31.2% | 56.1% |
| 33% | 13.4% | 39.2% | 44.6% |
| 43% | 19.4% | 43.0% | 34.6% |

This is its weakest side. It follows from the choice to miss rather than accuse, and from a public record that hides the worker's class and how benefits are paid.

## 3. Does it accuse the innocent?

**Honest mistakes, planted.** 3,000 lawful lines of each kind were filed again with a mistake that real filers make: an apprentice filed as a journeyworker, the address in the wrong county, benefits left out of the overtime rate, two weeks on one line, ordinary hours in the overtime box. None of the 15,000 was called short.

**Blind examiners.** They got real lines, the State's pages, and no word about this program or its answers. The limit was set beforehand: at most 1 in 20 of the lines called short may be lawful as filed.

| Round | Lines called short | Lawful as filed | Result |
|---|---|---|---|
| First version, one examiner | 22 | 4 | **Failed.** Each rate was judged alone. Now everything the line pays is added up first |
| Second version, two new examiners | 30 | 0, and 1 "cannot tell" | Passed |
| Third version, two more, fresh lines | 32 | 0 | Passed. But they would ask first on 23 and withhold on 9, so the page now says "ask before you pay" |

After each round the innocent readings the examiners had found were added. The present version calls 42 of all 144 blind lines short: 41 unlawful, 1 "cannot tell", none lawful. It lets 8 lines pass that an examiner calls unlawful, all by small amounts or by a stricter reading of the trade.

**What the blind examiners could not see.** They were handed the county and the law along with each line, so they could not doubt either. A reviewer who was free to open the State's own project pages found **174 of the 900 lines then called short (19%) wrongly judged**: 117 were contracts for services, which fall under another wage law, and 57 were in another county than the form said. The largest finding of all was against a firm that had paid lawfully. Since then nothing is said about a line until the State's page for its project has been read. This is the most useful lesson here: a blind test only tests what it does not take for granted.

## 4. Would a simple rule do?

| Rule | Accuses | Of these |
|---|---|---|
| The one most people write first: below the first wage listed, or overtime below time and a half of the rate | 184,900 lines | 91,455 equal the law to the cent |
| The best simple rule: the line pays less than the lowest wage listed for the trade there | 13,494 lines | 12,363 show an innocent reason in their own numbers, or cannot be confirmed |
| This program | 1,131 lines | |

## 5. Could somebody rebuild it?

A strong AI got the same two public sources, the same customer, and no word about this program. It took 26 minutes and about 400,000 tokens. Both were then laid side by side on the same 100,108 real lines from 390 firms.

| | This program | The rebuilt one |
|---|---|---|
| Would act on | 327 lines, $30,717 | 1,576 lines, $155,256 |
| Blind lines it acts on that an examiner calls lawful | 0 | 0 |
| Of the lines this program calls short | 327 | acts on 230, asks about 94, silent on 3 |
| Money on contracts under another wage law | $0 | $26,906 |
| Money on lines where the form's own weekly total is enough | $0 | $71,297 |

**So the checking can be rebuilt in half an hour, and protects nothing.** The rebuilt one missed almost nothing that this one finds, and read one wage better (New York City's laborers, see the gaps in [next.md](next.md)).

**Where it went too far.** A third blind examiner looked at 24 lines that only the rebuilt one would withhold money on. They called 2 of them lawful, and advised withholding on 9 and asking first on 15. The service contracts are not held against it: this program made the same mistake until the reviewer found it.

**What cannot be rebuilt:** the State's record as it was on a day that has passed, and what a firm answered when its contractor asked. The program keeps both. So far it holds one day and no answers.

## 6. Does the memory work?

Four changes were planted in a copy of the real record, two edited rates and two withdrawn lines. The comparison found those four among 1,477,498 lines, and nothing else, in 28 seconds. **Not shown:** how often the State's record really changes. Only one day has been copied.

## 7. Can a stranger use it?

Two reviewers who had not seen it were given a clean copy and the README. The first had checked one line at both sources in under five minutes. What they found, and the marks they gave, is in [marks.md](marks.md).
