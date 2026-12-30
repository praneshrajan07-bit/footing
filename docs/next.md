# What comes next, in this order

**1. Copy the State's record every day, from today.** This is the only part that cannot be made up later. The State writes over its record once a day (on 29 December at 13:18 UTC) and keeps no history. Each missed day is gone. By hand it is `python -m footing fetch`, about 30 MB. To let Windows do it every evening, from the folder where the project is kept:

```powershell
Register-ScheduledTask -TaskName "Footing daily copy" -Trigger (New-ScheduledTaskTrigger -Daily -At 8pm) -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable) -Action (New-ScheduledTaskAction -Execute (Get-Command python).Source -Argument "-m footing fetch" -WorkingDirectory "$PWD")
```

After the second copy, `python -m footing memory` says what was added, edited and withdrawn. If a week of copies shows almost no edits, the memory is worth little, and that should be written into [marks.md](marks.md).

**2. Speak to five main contractors.** Who, what to ask and what the answers decide: [interviews.md](interviews.md). Nothing else here can raise the marks for the product, the startup or the impact.

**3. Pay for one hour with a New York wage lawyer, before anyone else sees a firm's name.** Ask three things: may a public page name firms beside these sums; does holding money back on such a finding fit the seven-day rule for paying subcontractors; and does a dated printout count as "reviewing certified payroll records" under 12 NYCRR 221.1.

**4. Only then decide where it lives.** The page is three files and a folder of answers. Any web host can carry it. Until step 3 is done, show it on your own screen, or with `?names=off`.

**5. If three contractors look up a second job without being asked,** ask $99 a month there and then. For scale: tools that help fill in certified payroll start at $39 a month for small crews and at $900 a month for large contractors ([list of 2026](https://www.guideflow.com/blog/prevailing-wage-software)).

**6. Then the public owners.** They must review the same payrolls, and the closest winner sold to them first. They can already paste their project numbers into *Check a list*.

**7. The field behind.** Washington State publishes [totals by project](https://data.wa.gov/d/ijvn-uemp) from its certified payrolls, not single lines. No other state was found that publishes lines. If New York stays alone, the next step is a contractor's own files, checked in the browser, where class and benefits are known and most of what is missed today would be seen. That needs the names of the classes read as reliably as the wages are now: in many tables of the PDF they stand one row out of step.

## Known gaps

- 62 entries of the schedule for welders have no wage of their own (they follow the trade they work in), and 2 for trenchless work could not be read. Lines that need them are not judged.
- For building laborers in New York City the lowest wage on file is $28.62. That is an apprentice's amount which the PDF's layout moved above the heading. The true one is $30.29 (page 1175). The mistake can only miss something, not accuse.
- The schedule is reissued every month with small corrections. Read each new edition with `python -m footing law schedule.pdf`, then run the tests and `prove`.
- New York City publishes its own projects separately. They are not read yet.
- There is no licence file. Until you choose one, nobody else may use the code.
- The name "Footing" was not checked against trademarks.
