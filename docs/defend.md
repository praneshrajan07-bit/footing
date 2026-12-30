# What to understand well enough to defend alone

If you can answer these without opening the code, you can hold a room of engineers, a contractor, or a lawyer.

**What does the whole thing hang on?**
One sum. Add up everything the line pays. Work out the least that anyone in that trade may be paid in that county for those hours: the lowest listed wage for the first 40, time and a half of it for the rest. If the first number is smaller, no other class in that trade and no benefit plan can make the line lawful. Only a different form could: an apprentice's title, another trade, another place. Everything else in the program exists to look for such a reason first.

**Why the lowest wage of the whole trade, and not the right one?**
Because the public record does not say which class a worker is in. Any higher wage would be a guess, and a guess with a firm's name on it is an accusation. The price is that most smaller shortfalls are missed, and we say so.

**Why is "overtime must be 1.5 times the rate" wrong?**
A contractor may pay benefits in cash inside the hourly rate. Benefits carry no premium. A laborer at $41.26 with $27.62 in cash benefits is paid $68.88, and lawful overtime is 1.5 × 41.26 + 27.62 = $89.51, not $103.32. The first rule most people write accuses over 90,000 lines that equal the law to the cent.

**How do you know that you read a 2,640-page PDF correctly?**
Four ways that do not depend on each other. Sworn payrolls match the wages it read to the cent about half the time; move every wage by 37 cents and the match falls to luck, under 2%. Three examiners read 76 wages by hand; the program's least wage was never higher. No entry is used against a firm unless another firm's payroll matches that very entry. And if several firms are low at the same rate, the program blames itself.

**What was your worst mistake?**
Believing the form about two things: where the job is, and that every contract is for construction. Mowing, cleaning and trash contracts fall under another wage law with lower wages. The largest finding of all was against a firm that had paid lawfully under it. The blind examiners missed it because I had handed them the same assumptions: a blind test only tests what it does not take for granted. A reviewer who was free to open the State's own project pages found it within the hour. Now that page is read first, and decides.

**And before that?**
The first version judged each rate by itself. The limit was set beforehand: if more than 1 in 20 of the lines it called short had a lawful reading, it failed. A blind examiner found 4 in 22. The rule was wrong, not the limit, so the rule changed.

**Then how sure are you now?**
See the last table in [proof.md](proof.md). A clean sample is never proof of zero, and the next wrong assumption is by nature one I have not thought of. That is why the page says "at least", shows the sum, and tells people to ask first.

**Could an AI not do this?**
An AI wrote this in a day from two public sources, so the code protects nothing. Another AI rebuilt the checking in 26 minutes, nearly as well ([proof.md](proof.md)). Two things cannot be rebuilt later: the State's record as it was on a day that has passed, because the State writes over it and keeps no history; and what each firm answered when its contractor asked. The program keeps both, and so far it holds one day and no answers.

**Does it catch cheats?**
No. A firm that cheats on purpose files the right number. It catches mistakes, wages that were not raised in July, and carelessness, before they become somebody else's debt.

**Why would a main contractor care about $216?**
That is the middle amount on a job with a short line, and not the reason. An underpayment brings an inquiry, 16% interest and a penalty of up to 25%, and in one case the State's hearing officer held three main contractors responsible for shortfalls of $66.68, $255.08, $533.91 and $1,108.29. One of the things New York may weigh is whether the contractor reviewed its subcontractors' payrolls ([12 NYCRR 221.1](https://www.law.cornell.edu/regulations/new-york/12-NYCRR-221.1)). In that case it gave no reduction for it, though the officer cut the penalty asked for from 25% to 5%. The printed page is a record of such a review, not a promise, and it also shows what the contractor knew. Whether this is enough to pay for is the question the interviews must answer.

**What would change your mind about the whole project?**
Four of five contractors who look at their own job, shrug, and do not look at a second one.

**Three technical points an engineer will ask about**
- *Privacy without a server:* answers sit in 256 files, chosen by a hash of the name, and what is typed is never sent. One file alone does not say which firm was looked up. Two files read one after the other often do, so the page says that, and the program can be run at home.
- *The seal:* each day's copy is a set of files with a SHA-256 of each, and a hash over all of them and the day before. Changing an old copy breaks every seal after it. It proves nothing to an outsider until a seal is published on the day it is made.
- *Speed:* 1.48 million lines are read and judged in under a minute with nothing but Python's standard library, because each place, trade and week is worked out once and then looked up.
