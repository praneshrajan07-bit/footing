# What was tried and dropped, and why

Kept so that nobody tries it a second time without a new reason.

## Other products, before this one

| Direction | What ended it |
|---|---|
| Limits and checks for AI agents that spend money | Several research groups published on it in 2026 and many funded startups sell it. Whatever we built, a rival with more people already had |
| Proof of a UK contractor's tax filings, from HMRC's signed receipts | The receipts did not turn out to be the proof they are described as, at least not in the test service. The details are kept outside this project |
| Checking the signatures on any emailed or PDF document | Bank statements, the kind most often forged, are rarely signed |
| Wage audits for employers in California | Several almost identical tools exist, one of them open |
| Pay audits in Australia | The regulator's site refuses automated reading, and a young company doing this sold for about A$11.4 million |
| Bank address formats, card fees, UK late payment, UK minimum wage | Either solved by large firms, or nobody pays for it |

Five other destinations were weighed inside the chosen field:

- **Narrower and deeper:** only the yearly change of wages on 1 July. Real (see below), but a feature.
- **A greater problem for the same people:** bonding and cash flow of small contractors. Needs their private books, so it cannot begin with public data.
- **The same power for other people:** a page for workers to check their own pay. Good, and nearly free to add once a lawyer has read it. It does not pay for itself.
- **A gift to everyone:** the wage schedule as clean open data. `law/ny-2026-07.json` already is that.
- **The odd one:** sell nothing, and publish a weekly list of what was corrected. It could be the best way to be found. It needs a second copy of the record first.

What any AI proposes here is a dashboard with a risk score for each contractor. A score cannot be checked or answered, so there is none.

## Inside the program

| Idea | What happened |
|---|---|
| Compare each rate with the first wage listed, and overtime with time and a half | It accuses 184,654 of 815,834 lines. 91,321 of those equal the law to the cent, mostly because benefits paid in cash carry no overtime premium |
| Judge each rate by itself | **Failed its own test.** A blind examiner found 4 of 22 "short" lines lawful as filed; the limit was 1 in 20. Now everything on the line is added up first |
| Believe the form about where a job is, and take every contract for construction | **The worst mistake of all.** A reviewer read the State's own project pages and found 174 of 900 "short" lines wrongly judged, the largest finding among them: a mowing contract, lawful under another wage law. Three blind examiners could not see it, because they had been handed the same two assumptions. Now nothing is said about a line until the State's page for its project has been read |
| Ignore a large weekly total when the line has few hours | An examiner thought it must cover other jobs. But the State tells filers to enter this project's pay only, so at its word such a form pays enough. It is a question again |
| Work out from other weeks whether "two weeks on one line" is possible | Two versions, both fragile: the same pay got opposite verdicts. More than 40 ordinary hours is now always a question |
| Keep only the latest answer from a firm | A second answer erased the first, with its proof. Now every answer stays |
| One card on the page for each line | The same worker's rate comes back every week. 17,721 lines were 5,320 questions |
| Name the amount missing "even for the newest apprentice" | With the total-pay rule only 5 lines had one, so it went |
| Learn last year's wages from old filings, to spot apprentices | It explained no more rates than chance did |
| Hold a line to the kind of work it names (building, or heavy and highway) | About 3,800 more questions. Many came from several firms filing the same rate, which points to this program's reading and not to them |
| Group projects by public agency | Filers type the agency's name freely: 6,466 spellings. A list of project numbers works instead |
| One small file for each firm and project | 18,000 files were slow to write, and a web host could see which firm was looked up. Now 512 files, each holding many firms |
