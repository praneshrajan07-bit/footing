# Footing

**Before a main contractor pays a subcontractor, Footing tells it what that subcontractor's sworn payroll is short of the law, line by line, with the sum.**

On public work in New York the main contractor is [responsible](https://www.nysenate.gov/legislation/laws/LAB/223) for its subcontractors' wages, with interest and penalty, whether it knew or not. Since January 2026 the State [publishes those payrolls](https://data.ny.gov/d/w2zp-sf2x). It also publishes the law: a PDF of 2,640 pages. Footing reads both and compares them. It needs no account, no upload and nobody's consent.

## See it in ten minutes

You need Python 3.10 or newer. There is nothing to install.

```
python -m footing fetch     copies today's public record: about two minutes, 30 MB
python -m footing build     judges about 860,000 lines: under a minute
python -m footing open      opens the page in your browser
```

Then type a contractor's name or a project number, or press *See a real project*. Take any line it calls short, open the two links beside it (the State's own record of that line, and the page of the State's wage schedule) and do the sum on a calculator.

When the firm answers, press *Record the answer*. The question closes, the page can be printed as a dated record that you reviewed the payroll, and a line filed later is a new question.

To try to break it:

```
python -m footing prove     a false law, planted underpayments, honest mistakes, a simple rule: about 75 seconds
python -m unittest          28 tests: about ten seconds
```

The State's record changes every day, so your figures will differ a little from the ones written here (29 December 2026).

## What it says about a line

| Result | Meaning | Lines |
|---|---|---|
| **Short** | Everything the line pays is less than the least the State allows anyone in that trade there for those hours | 900, at 145 firms, at least $230,917 |
| **Ask** | It breaks a rule on its face, but pays enough in total, or its own numbers point to an innocent reason. The page says which question to ask, once for all weeks at the same rate | 17,721, which are about 5,300 questions |
| **Equal to the law** | The rate is a listed wage for that trade there, to the cent, alone or with its benefits | 411,269 |
| **Nothing found** | Nothing below the law on its face | 353,141 |
| **Cannot be judged** | The record or the program cannot decide, and it says why | 78,325 |

## What it cannot see

- What was never filed, or cash that changed hands. It checks what was sworn, not what happened.
- The latest weeks. Payrolls are due every thirty days. On 29 December about half of the usual number of lines was there for a week 16 days old, and nine in ten for one 58 days old.
- Most smaller shortfalls. The record does not say which class a worker is in or how benefits are paid, so every line is held only to the lowest wage of its whole trade. A line paid 22% too little is missed more often than it is seen.
- Weeks before July 2026, daily overtime, Sunday and holiday rates, and New York City's own projects.

It is not a finding by the State and not legal advice.

## Where things are

| | |
|---|---|
| `footing/law.py` | Reads the wage schedule into `law/ny-2026-07.json` |
| `footing/check.py` | Judges one line. Start here: the whole idea is in its first paragraph |
| `footing/build.py` | Judges the record, using the rest of it only in a firm's favour, and writes the answers |
| `footing/record.py`, `memory.py` | Copy the record, seal each day's copy, and show what changed between two |
| `footing/prove.py` | The trials |
| `web/` | The page: three files, no libraries. What you type stays in the browser |
| [docs/north-star.md](docs/north-star.md) | Why it exists, and how it chooses |
| [docs/marks.md](docs/marks.md) | How far each claim is proven, and by what |
| [docs/proof.md](docs/proof.md) | Every trial and its result, the failed one too |
| [docs/next.md](docs/next.md) | What comes next, and [whom to speak to](docs/interviews.md) |
| [docs/tried.md](docs/tried.md), [docs/what-would-end-it.md](docs/what-would-end-it.md) | What failed, and what could |
| [docs/winners.md](docs/winners.md), [docs/winners-scan.md](docs/winners-scan.md) | The companies it learned from |
| [docs/defend.md](docs/defend.md) | What to understand well enough to explain without help |

`data/` is made by the commands above and is not kept in the repository. `build` writes over its own files and never deletes anything.
