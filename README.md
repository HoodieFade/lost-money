# Lost Money

**1 in 7 people in the US has unclaimed money or property waiting.** Old deposits, last paychecks, insurance refunds, bank accounts you forgot. This repo turns your AI agent into the person who goes and finds yours.

Searching is free. Claiming is free. Nobody takes a cut.

## Start

Paste this into Codex, Claude Code or any agent that can run commands:

```
Get https://github.com/HoodieFade/lost-money onto my computer, open that folder and read AGENTS.md.
Find the money that states and federal agencies are holding in my name.
Show me the plan first, ask me what you need in one message, and never submit a claim for me.
```

It asks for your name, the states you lived in and your old addresses. Then it goes looking.

## What it does

| Step | Who does it |
| --- | --- |
| Searches California's public file, millions of records, right on your computer | the agent, by itself |
| Takes you to the official page of every state you lived in, all 50 and DC are on the list | the agent |
| Passes the "are you human" check | you |
| Checks 9 federal places no state list shows, like closed pensions, failed banks and back wages | both |
| Separates your money from other people with your name, using your old addresses | the agent |
| Lists the papers for each claim and builds one private report | the agent |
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
- Your agent does see what you tell it, the same as anything else you type to it.
- It never needs your Social Security number. If a state's claim form asks for it, you type it there yourself.

## What it can't do

- California is the only state it searches by itself. On the others you may have to pass a human check, and the agent does the rest.
- California refused the download when we tried from outside the US. If it refuses yours, use `--file`.
- A matching name is not proof. Claim only what is yours.

## Sources

The links come from [NAUPA](https://unclaimed.org/search/), the association of the state offices that hold this money, and [USA.gov](https://www.usa.gov/unclaimed-money). The 1 in 7 figure is [NAUPA's](https://unclaimed.org/what-is-unclaimed-property/). All of them are in [sources.json](sources.json), last checked on 22 December 2026. Some state sites don't open from outside the US, so if a link is dead for you, please open an issue.

Tests: `python -m unittest discover tests`

MIT license. Not a government site and not legal advice.

Made by [@HoodieFade_](https://x.com/HoodieFade_)
