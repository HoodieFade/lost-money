# Lost Money

**1 in 7 people in the US has unclaimed money or property waiting.** Old deposits, last paychecks, insurance refunds, bank accounts you forgot. This repo turns Claude Opus 5.6 into the person who goes and finds yours.

Searching is free. Claiming is free. Nobody takes a cut.

## How to use it, step by step

You don't need to know how to code. You need to have lived or worked in the US at some point.

**1. Open Claude Code and pick Opus 5.6.** The easiest way is the Code tab in the Claude desktop app. You need a paid Claude plan. A regular chat in your browser can't run the search.

**2. Make an empty folder, open it in Claude Code and paste this:**

```
Get https://github.com/HoodieFade/lost-money onto my computer, open that folder and read CLAUDE.md.
Find the money that states and federal agencies are holding in my name.
Show me the plan first, ask me what you need in one message, and never submit a claim for me.
```

**3. Opus asks you a few questions. Answer in plain words, like this:**

```
My name is Jane Smith, before I got married it was Jane Jones.
I lived in California and New York.
Old addresses: 12 Oak St, Fresno 93701 and 40 Pine Ave, Albany 12203.
Look for my dad too, his name was Robert Jones, he lived in California.
```

Don't remember an address? The city is enough. Never give it your Social Security number. If an official page asks for it, you type it there yourself.

**4. Let it search.** It goes through California's list by itself. For other states it opens the official page, and if the page asks whether you're human, you click that and tell it to go on. If the check keeps coming back, open the link in your normal browser and paste what you see.

**5. Tell it which ones are yours.** It shows you the company, the amount and the old address on file. You say yes, no or not sure. Then it makes a page like this one, saved only on your computer:

![Example report with made-up names and amounts](assets/report.png)

*This is an example. The names and amounts are made up.*

**6. Get paid.** Click the claim link, fill in the state's form, add the papers from the list and send it yourself. The state checks it and pays you. Some states take less than a month, others take longer.

### No Claude?

Go to [missingmoney.com](https://www.missingmoney.com/), type your last name and your state, and look through the list. It's free, and most states are in it.

## What it does

| Step | Who does it |
| --- | --- |
| Searches California's public file, millions of records, right on your computer | Opus, by itself |
| Takes you to the official page of every state you lived in, all 50 and DC are on the list | Opus |
| Passes the "are you human" check | you |
| Opens 9 federal places no state list shows, like closed pensions, failed banks and back wages | both |
| Separates your money from other people with your name, using your old addresses | Opus |
| Lists the papers for each claim and builds one private report | Opus |
| Presses the last button | you |

## Try the California search yourself

You need Python 3.9 or newer. There is nothing to install.

```
python money.py ca --first Jane --last Smith --address "12 Oak St, Fresno 93701"
```

On a Mac or Linux, type `python3`.

| Option | What it does |
| --- | --- |
| `--also Jones` | also searches an older last name |
| `--address "..."` | an old address, so the real matches come first |
| `--min 500`, `100`, `10`, `0` | smallest amount in dollars. The default is 100 |
| `--json ca.json` | saves every match |
| `--file records.zip` | reads a file you downloaded from [the state's page](https://www.sco.ca.gov/upd_download_property_records.html) |

`--min 500` reads about 160 MB, the default about 600 MB, `--min 0` about 2.8 GB. It streams, so none of it is saved to your disk.

It knows that Bob is Robert, that O'Brien is also written OBRIEN and O BRIEN, and that Smithson is not Smith.

## Got a letter that says you're owed money?

```
python money.py check https://the-link-in-the-letter.com
```

It tells you whether the link is an official one. The state gives you the same money for free.

## Your data

- `money.py` never sends your name or address anywhere. It downloads the public file and searches it on your computer.
- Claude does see what you tell it, the same as anything else you type to it.
- Opus never needs your Social Security number. Some official pages do, even to search. The pension search wants the last 4 digits and the IRS refund check wants the whole number. You type it there yourself.

## What it can't do

- California is the only state it searches by itself. On the others you may have to pass a human check, and Opus does the rest.
- California refused the download when we tried from outside the US. If it refuses yours, use `--file`.
- A matching name is not proof. Claim only what is yours.

## Sources

The links come from [NAUPA](https://unclaimed.org/search/), the association of the state offices that hold this money, and [USA.gov](https://www.usa.gov/unclaimed-money). The 1 in 7 figure is [NAUPA's](https://unclaimed.org/what-is-unclaimed-property/). All of them are in [sources.json](sources.json), last checked on 22 December 2026. Some state sites don't open from outside the US, so if a link is dead for you, please open an issue.

Tests: `python -m unittest discover tests`

Built with Claude Opus 5.6. Other coding agents can start from [AGENTS.md](AGENTS.md).

MIT license. Not a government site, not made by Anthropic and not legal advice.

Made by [@HoodieFade_](https://x.com/HoodieFade_)
