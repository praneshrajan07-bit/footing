# Footing

**Before a main contractor pays a subcontractor, Footing tells it where that subcontractor's sworn payroll falls short of the law, line by line, with the sum.**

On public work in New York the main contractor is [responsible](https://www.nysenate.gov/legislation/laws/LAB/223) for its subcontractors' wages, with interest and penalty, whether it knew or not. Since January 2026 the State [publishes those payrolls](https://data.ny.gov/d/w2zp-sf2x), without workers' names. It also publishes the law, as a PDF of 2,640 pages, and a page for every project. Footing reads all three and compares them. It needs no account, no upload and nobody's consent.

![A real project of 26 firms, names hidden: at least $167.89 is missing, as filed. Ask before you pay.](docs/page.jpg)

## See it in ten minutes

You need Python 3.10 or newer. There is nothing to install.

```
python -m footing fetch     copies today's public record: about two minutes, 30 MB
python -m footing build     judges about 860,000 lines: about a minute
python -m footing open      opens the page in your browser
```

Then type `2025013367`, or a contractor's name. Take any line it calls short and open the two links beside it: that line on the State's own site, and the page of the State's wage schedule where the wage is printed. Do the sum on a calculator.

When the firm answers, press *Record the answer*. The question closes, every answer stays in the history, and a line filed later is a new question.

To try to break it:

```
python -m footing prove     a false law, planted underpayments, honest mistakes, simple rules: about two minutes
python -m unittest          31 tests: about ten seconds
```

The State's record changes every day, so your figures will differ a little from the ones written here (29 December 2026). If `build` says that some projects have not been read at the State yet, run `python -m footing jobs` and build again. Reading a new edition of the wage schedule needs the free program `pdftotext`; nothing else does.

## What it says about a line

| Result | Meaning | Lines |
|---|---|---|
| **Short** | Everything the line pays is less than the least the State allows anyone in that trade there for those hours | 296, at 61 firms, at least $45,527 |
| **Ask** | It breaks a rule on its face, but pays enough in total, or its own numbers point to an innocent reason. The page says which question to ask, once for all weeks at the same rate | 16,879, which are about 5,300 questions |
| **A listed wage** | The rate is a wage the State lists for that trade there, to the cent, alone or with its benefits | 434,659 |
| **Nothing found** | Nothing below the law on its face | 364,000 |
| **Not judged** | The record or the program cannot decide, and it says why | 45,522 |

The sums are small. Half of the short lines are under $120, and 97 of 14,274 jobs have any. What a contractor buys here is not the money found but not being surprised.

## What it cannot see

- What was never filed, or cash that changed hands. It checks what was sworn, not what happened.
- Who hired whom. Many public jobs have [separate main contractors](https://www.nysenate.gov/legislation/laws/GMU/101) for plumbing, heating and electrical work, and each answers only for the firms it hired. A job's total covers them all.
- Whether benefits were paid, unless they are part of the hourly rate.
- Most smaller shortfalls. The record does not say which class a worker is in, so every line is held only to the lowest wage of its whole trade. A line paid 22% too little is missed more often than it is seen.
- Overtime that was not paid, when more than 40 hours are filed at the ordinary rate. The form cannot say whether it was two weeks, a holiday or unpaid overtime, so it is always a question.
- The latest weeks. Payrolls are due every thirty days. On 29 December about half of the usual number of lines was there for a week 16 days old, and nine in ten for one 58 days old.
- Weeks before July 2026 (the State serves only the present edition of the law), contracts for services, daily overtime, Sunday and holiday rates, and New York City's own projects.

It is not a finding by the State and not legal advice. Ask first: a sworn form can be wrong where the pay was right.

## Where things are

| | |
|---|---|
| `footing/check.py` | Judges one line. Start here: the whole idea is in its first paragraphs |
| `footing/law.py` | Reads the wage schedule into `law/ny-2026-07.json` |
| `footing/jobs.py` | Reads the State's page for each project: which law, which counties |
| `footing/build.py` | Judges the record, using the rest of it only in a firm's favour, and writes the answers |
| `footing/record.py`, `memory.py` | Copy the record, seal each day's copy, and show what changed between two |
| `footing/prove.py` | The trials |
| `web/` | The page: three files, no libraries |
| [docs/north-star.md](docs/north-star.md) | Why it exists, and how it chooses |
| [docs/marks.md](docs/marks.md) | How far each claim is proven, and by what |
| [docs/proof.md](docs/proof.md) | Every trial and its result, the failed ones too |
| [docs/next.md](docs/next.md) | What comes next, and [whom to speak to](docs/interviews.md) |
| [docs/tried.md](docs/tried.md), [docs/what-would-end-it.md](docs/what-would-end-it.md) | What failed, and what could |
| [docs/winners.md](docs/winners.md), [docs/winners-scan.md](docs/winners-scan.md) | The companies it learned from |
| [docs/defend.md](docs/defend.md), [docs/opening-page.md](docs/opening-page.md) | What to understand well enough to explain without help, and the plan it began with |

`data/` is made by the commands above and is not kept in the repository. `build` writes over its own files and never deletes anything.
