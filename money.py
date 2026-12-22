#!/usr/bin/env python3
"""lost-money: find money a US state is holding in your name.

Python 3.9+, standard library only. Nothing you type is sent anywhere.

  python money.py plan --states CA,NY            official pages to check, in order
  python money.py ca --last Smith --first Jane   search California's whole public file
  python money.py check https://example.com      is this link an official one?
  python money.py report findings.json           build a private report page
"""
import argparse
import csv
import html
import io
import json
import os
import re
import ssl
import struct
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
CA_BASE = "https://claimit.ca.gov/upd-property-records/"
CA_FILES = {
    "500": ("04_From_500_To_Beyond.zip", "$500 and up"),
    "100": ("03_From_100_To_Below_500.zip", "$100 to $499.99"),
    "10": ("02_From_10_To_Below_100.zip", "$10 to $99.99"),
    "0": ("01_From_0_To_Below_10.zip", "under $10"),
}
CHUNK = 1 << 20

NICKNAMES = [
    "ALEXANDER ALEX", "ANDREW ANDY DREW", "ANTHONY TONY", "BENJAMIN BEN",
    "CATHERINE KATHERINE KATHRYN KATE KATHY CATHY KATIE", "CHARLES CHUCK CHARLIE",
    "CHRISTOPHER CHRIS", "CHRISTINA CHRISTINE CHRIS TINA", "DANIEL DAN DANNY",
    "DAVID DAVE", "DEBORAH DEBRA DEB DEBBIE", "DONALD DON", "EDWARD ED EDDIE TED",
    "ELIZABETH LIZ BETH BETTY ELIZA", "FRANCISCO FRANK PACO", "GREGORY GREG",
    "JACOB JAKE", "JAMES JIM JIMMY", "JENNIFER JEN JENNY", "JESSICA JESS",
    "JOHN JACK JOHNNY", "JONATHAN JON", "JOSE PEPE", "JOSEPH JOE JOEY", "JOSHUA JOSH",
    "KENNETH KEN KENNY", "LAWRENCE LARRY", "MARGARET PEGGY MAGGIE MEG",
    "MATTHEW MATT", "MICHAEL MIKE MICK", "NICHOLAS NICK", "PATRICIA PAT PATTY TRISH",
    "PATRICK PAT", "REBECCA BECKY", "RICHARD RICK DICK RICH", "ROBERT BOB ROB BOBBY",
    "RONALD RON", "SAMUEL SAM", "SAMANTHA SAM", "STEPHEN STEVEN STEVE",
    "SUSAN SUE SUZANNE", "THEODORE TED THEO", "THOMAS TOM TOMMY", "TIMOTHY TIM",
    "VICTORIA VICKY VICKI", "WILLIAM BILL WILL BILLY LIAM",
]


class ToolError(Exception):
    """A problem the reader can act on, shown without a traceback."""


# ---------------------------------------------------------------- names

def norm(text):
    """'José O'Brien-Díaz' -> 'JOSE OBRIEN DIAZ'"""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).upper()
    text = re.sub(r"['\u2019`]", "", text)
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()


def first_forms(first):
    """Every spelling of a first name that counts as the same person."""
    forms = {first}
    for group in NICKNAMES:
        names = group.split()
        if first in names:
            forms.update(names)
    return forms


class Person:
    def __init__(self, first, lasts, addresses=()):
        self.first = norm(first)
        self.lasts = [n for n in dict.fromkeys(norm(x) for x in lasts) if n]
        if not self.first or not self.lasts:
            raise ToolError("Give both a first and a last name in Latin letters.")
        self.first_word = self.first.split()[0]
        self.forms = first_forms(self.first_word)
        self.addresses = [a for a in (parse_address(x) for x in addresses) if a]
        self.needles = [quick_filter(raw) for raw in lasts if norm(raw)]

    def match_name(self, owner):
        """None, 'initial' (J SMITH) or 'full' (JANE SMITH, or a nickname)."""
        words = norm(owner).split()
        best = None
        for last in self.lasts:
            rest = remove_phrase(words, last)
            if rest is None:
                continue
            if any(w in self.forms for w in rest):
                return "full"
            if self.first_word[0] in rest and not any(len(w) > 2 for w in rest):
                best = "initial"
        return best


PREFIXES = ("VANDER", "DELA", "DEL", "VAN", "VON", "MAC", "DE", "DI", "DU", "LA", "LE", "MC", "ST",
            "O", "D", "L")


def quick_filter(raw):
    """A cheap pattern that every spelling of this last name contains.

    O'BRIEN is stored as OBRIEN, O'BRIEN or O BRIEN, and MCDONALD as MC DONALD,
    so only the part they share is searched. match_name() decides afterwards.
    """
    plain = "".join(c for c in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(c)).upper()
    pieces = re.findall(r"[A-Z]+", plain)
    if not pieces:
        raise ToolError("Write the last name in Latin letters, the way it was on your papers.")
    part = max(pieces, key=len)
    if len(pieces) == 1:
        prefix = next((x for x in PREFIXES if part.startswith(x) and len(part) - len(x) >= 4), "")
        if prefix:
            part = part[len(prefix):]
        elif len(part) <= 4:
            # The letters come first, because re is far quicker with a plain start.
            word = part.encode()
            return re.compile(word + rb"(?![A-Z])(?<![A-Z]" + word + rb")")
    return re.compile(part.encode())


def remove_phrase(words, last):
    """Drop the last name from the words. None when it is not there."""
    want = last.split()
    joined = "".join(want)
    for size in range(1, len(want) + 3):
        for i in range(len(words) - size + 1):
            if "".join(words[i:i + size]) == joined:
                return words[:i] + words[i + size:]
    return None


def parse_address(text):
    """'12 Oak St, Fresno 93701' -> what we can compare."""
    text = (text or "").strip()
    if not text:
        return None
    zips = re.findall(r"\b(\d{5})(?:-\d{4})?\s*$", text)
    body = re.sub(r"\b\d{5}(?:-\d{4})?\s*$", "", text)
    parts = [norm(p) for p in body.split(",")]
    parts = [re.sub(r"\bCA(LIFORNIA)?$", "", p).strip() for p in parts]
    parts = [p for p in parts if p]
    street = next((p for p in parts if re.match(r"\d+ \S", p)), "")
    city = next((p for p in reversed(parts) if p != street), "")
    if not (street or city or zips):
        return None
    return {"street": street, "city": city, "zip": zips[0] if zips else ""}


def street_key(street):
    """House number and the first real word of the street name."""
    skip = {"N", "S", "E", "W", "NORTH", "SOUTH", "EAST", "WEST", "THE"}
    words = norm(street).split()
    if len(words) < 2 or not words[0].isdigit():
        return None
    name = next((w for w in words[1:] if w not in skip), words[1])
    return words[0], name


def match_address(person, row):
    """'street', 'place' or ''."""
    best = ""
    keys = {street_key(row[k]) for k in ("street1", "street2", "street3")} - {None}
    for a in person.addresses:
        same_place = bool((a["zip"] and a["zip"] == row["zip"][:5])
                          or (a["city"] and a["city"] == norm(row["city"])))
        key = street_key(a["street"])
        blank_place = not row["zip"] and not row["city"]
        if key and key in keys and (same_place or blank_place or not (a["zip"] or a["city"])):
            return "street"
        if same_place:
            best = "place"
    return best


# ---------------------------------------------------------------- streaming zip

class Reader:
    """Forward-only reader with push-back, so the archive never touches the disk."""

    def __init__(self, stream, on_bytes=None):
        self.stream, self.buf, self.on_bytes = stream, b"", on_bytes

    def chunk(self):
        if self.buf:
            out, self.buf = self.buf, b""
            return out
        out = self.stream.read(CHUNK)
        if out and self.on_bytes:
            self.on_bytes(len(out))
        return out

    def exact(self, n, allow_end=False):
        out = b""
        while len(out) < n:
            part = self.chunk()
            if not part:
                if allow_end and not out:
                    return b""
                raise ToolError("The download stopped halfway. Run the same command again.")
            out += part
        self.buf = out[n:] + self.buf
        return out[:n]


def zip_members(reader):
    """Yield (file name, iterator of raw bytes) for each file in the archive."""
    while True:
        sig = reader.exact(4, allow_end=True)
        if sig in (b"PK\x01\x02", b"PK\x05\x06", b"PK\x06\x06"):
            return
        if sig != b"PK\x03\x04":
            raise ToolError("This is not the zip file we expected. California may have "
                            "changed the download, please open an issue.")
        _, flags, method, _, _, _, csize, usize, nlen, xlen = struct.unpack(
            "<HHHHHIIIHH", reader.exact(26))
        name = reader.exact(nlen).decode("utf-8", "replace")
        extra = reader.exact(xlen) if xlen else b""
        if method != 8 or flags & 1:
            raise ToolError("The zip file uses a format this tool can't read.")
        zip64 = csize == 0xFFFFFFFF or usize == 0xFFFFFFFF or has_zip64(extra)
        done = [False]

        def data():
            inflate = zlib.decompressobj(-15)
            while not inflate.eof:
                raw = reader.chunk()
                if not raw:
                    raise ToolError("The download stopped halfway. Run the same command again.")
                out = inflate.decompress(raw)
                if inflate.eof:
                    reader.buf = inflate.unused_data + reader.buf
                if out:
                    yield out
            done[0] = True

        yield name, data()
        if not done[0]:
            raise ToolError("Internal error: a file in the archive was not read to the end.")
        if flags & 8:
            head = reader.exact(4)
            left = 20 if zip64 else 12
            if head != b"PK\x07\x08":
                left -= 4
            reader.exact(left)


def has_zip64(extra):
    while len(extra) >= 4:
        tag, size = struct.unpack("<HH", extra[:4])
        if tag == 1:
            return True
        extra = extra[4 + size:]
    return False


# ---------------------------------------------------------------- California

FIELDS = {
    "id": "PROPERTY_ID", "type": "PROPERTY_TYPE", "cash": "CURRENT_CASH_BALANCE",
    "shares": "SHARES_REPORTED", "security": "NAME_OF_SECURITIES_REPORTED",
    "owners": "NO_OF_OWNERS", "owner": "OWNER_NAME", "street1": "OWNER_STREET_1",
    "street2": "OWNER_STREET_2", "street3": "OWNER_STREET_3", "city": "OWNER_CITY",
    "state": "OWNER_STATE", "zip": "OWNER_ZIP", "pending": "NUMBER_OF_PENDING_CLAIMS",
    "paid": "NUMBER_OF_PAID_CLAIMS", "holder": "HOLDER_NAME",
}


def parse_line(raw):
    return next(csv.reader(io.StringIO(raw.decode("utf-8", "replace"), newline="")), [])


def number(text):
    try:
        return float((text or "0").replace(",", "").replace("$", ""))
    except ValueError:
        return 0.0


def search_lines(chunks, person, stats):
    """Search one CSV without parsing every row. Yields matching records.

    Every field is quoted, so a record ends at quote, newline, quote. A few
    records have a line break inside an address, and this keeps them whole.
    """
    tail, columns = b"", None
    for chunk in chunks:
        block = tail + chunk
        cut = last_break(block, len(block))
        if cut < 0:
            tail = block
            continue
        block, tail = block[:cut + 1], block[cut + 1:]
        if columns is None:
            head, block = split_header(block)
            columns = read_header(head)
        yield from search_block(block, columns, person, stats)
    if tail.strip():
        if columns is None:
            head, tail = split_header(tail.rstrip(b"\r\n") + b"\n")
            columns = read_header(head)
        yield from search_block(tail.rstrip(b"\r\n") + b"\n", columns, person, stats)


def split_header(block):
    head, _, rest = block.partition(b"\n")
    return head, rest


def is_break(block, i):
    """True when the newline at i sits between two quoted records."""
    before = block[i - 2:i - 1] if block[i - 1:i] == b"\r" else block[i - 1:i]
    return before == b'"' and block[i + 1:i + 2] == b'"'


def last_break(block, end):
    i = block.rfind(b'\n"', 0, end)
    while i >= 0 and not is_break(block, i):
        i = block.rfind(b'\n"', 0, i)
    return i


def next_break(block, start):
    i = block.find(b'\n"', start)
    while i >= 0 and not is_break(block, i):
        i = block.find(b'\n"', i + 1)
    return i


def read_header(raw):
    raw = raw.lstrip(b"\xef\xbb\xbf").strip()
    if not raw.startswith(b'"'):
        raise ToolError("California changed the format of its file. Please open an issue.")
    names = [n.strip().upper() for n in parse_line(raw)]
    missing = [v for v in FIELDS.values() if v not in names]
    if missing:
        raise ToolError("California changed the columns in its file (missing: "
                        + ", ".join(missing) + "). Please open an issue.")
    return {k: names.index(v) for k, v in FIELDS.items()}


def search_block(block, columns, person, stats):
    if not block.strip():
        return
    stats["rows"] += 1 + block.count(b'"\n"') + block.count(b'"\r\n"')
    upper = block.upper()
    seen = set()
    for needle in person.needles:
        hit = needle.search(upper)
        while hit:
            start = last_break(block, hit.start()) + 1
            end = next_break(block, hit.end())
            end = len(block) if end < 0 else end
            if start not in seen:
                seen.add(start)
                record = check_row(block[start:end].strip(b"\r\n"), columns, person)
                if record:
                    yield record
            hit = needle.search(upper, end)


def check_row(raw, columns, person):
    values = parse_line(raw)
    if len(values) <= max(columns.values()):
        return None
    row = {k: " ".join(values[i].split()) for k, i in columns.items()}
    name = person.match_name(row["owner"])
    if not name:
        return None
    address = match_address(person, row)
    if name == "initial" and not address:
        return None
    row["cash"], row["shares"] = number(row["cash"]), number(row["shares"])
    row["level"] = ("strong" if address == "street"
                    else "likely" if address == "place" and name == "full"
                    else "name only")
    row["type"] = re.sub(r"^\s*\w+:\s*(Non Standard NAUPA Code for -\s*)?", "", row["type"])
    return row


def open_stream(source):
    if os.path.isfile(source):
        return open(source, "rb"), os.path.getsize(source)
    request = urllib.request.Request(source, headers={"User-Agent": "Mozilla/5.0 (lost-money)"})
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise ToolError(
                "California's site refused the download (403). It did the same to us from "
                "outside the US, and it can refuse a VPN too. In your browser, download the file in your browser "
                "from https://www.sco.ca.gov/upd_download_property_records.html and add "
                "--file PATH_TO_THE_ZIP. You can also search by hand at https://claimit.ca.gov")
        raise ToolError("The download failed with code %s." % e.code)
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise ToolError("Python can't check the site's certificate. On a Mac, run "
                            "'Install Certificates.command' in your Python folder, then try again.")
        raise ToolError("Can't reach the site: %s" % e.reason)
    return response, int(response.headers.get("Content-Length") or 0)


def scan(source, person, label, quiet=False):
    stats = {"rows": 0, "bytes": 0, "shown": 0.0}
    stream, total = open_stream(source)
    started = time.time()

    def progress(n):
        stats["bytes"] += n
        if quiet or time.time() - stats["shown"] < 1:
            return
        stats["shown"] = time.time()
        part = " %3d%%" % (100 * stats["bytes"] / total) if total else ""
        print("  %s%s  %d MB, %s records read" % (
            label, part, stats["bytes"] >> 20, format(stats["rows"], ",")),
            file=sys.stderr, flush=True)

    found = []
    try:
        with stream:
            for name, chunks in zip_members(Reader(stream, progress)):
                if name.lower().endswith(".csv"):
                    found.extend(search_lines(chunks, person, stats))
                else:
                    for _ in chunks:
                        pass
    except (OSError, zlib.error) as e:
        raise ToolError("The download broke off (%s). Run the same command again." % e)
    if not stats["rows"]:
        raise ToolError("The file had no records in it. Run the same command again later.")
    stats["seconds"] = time.time() - started
    return found, stats


def money(row):
    if row["cash"]:
        return "$" + format(row["cash"], ",.2f")
    if row["shares"]:
        return "%g shares" % row["shares"]
    return "amount not listed"


def cmd_ca(args):
    person = Person(args.first, [args.last] + args.also, args.address)
    if args.file:
        jobs = [(args.file, os.path.basename(args.file))]
    else:
        limit = {"500": 1, "100": 2, "10": 3, "0": 4}[args.min]
        jobs = [(CA_BASE + f, label) for f, label in list(CA_FILES.values())[:limit]]
    found, rows = [], 0
    for source, label in jobs:
        if not args.quiet:
            print("Reading California's public file, %s" % label, file=sys.stderr)
        hits, stats = scan(source, person, label, args.quiet)
        found += hits
        rows += stats["rows"]
    order = {"strong": 0, "likely": 1, "name only": 2}
    found.sort(key=lambda r: (order[r["level"]], -r["cash"]))
    # One property can be listed several times. It is the same money, so keep the best match.
    best = {}
    for r in found:
        best.setdefault(r["id"] or id(r), r)
    found = list(best.values())
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(found, f, indent=2, ensure_ascii=False)
    counts = {k: sum(r["level"] == k for r in found) for k in order}
    print("\nSearched %s records on this computer." % format(rows, ","))
    print("%d with your street address, %d in your city or ZIP, %d with the name only.\n" % (
        counts["strong"], counts["likely"], counts["name only"]))
    for r in found[:args.show]:
        place = " ".join(x for x in (r["street1"], r["street2"], r["city"], r["state"], r["zip"]) if x)
        print("[%s] %s  %s" % (r["level"].upper(), money(r), r["owner"]))
        print("    from %s, %s" % (r["holder"] or "an unnamed company", r["type"] or "type not listed"))
        print("    old address on file: %s" % (place or "none"))
        note = []
        if r["owners"].isdigit() and int(r["owners"]) > 1:
            note.append("%s owners share it" % r["owners"])
        if number(r["pending"]):
            note.append("someone already has a claim open")
        if number(r["paid"]):
            note.append("part of it was already paid out")
        print("    property ID %s%s\n" % (r["id"], ", " + ", ".join(note) if note else ""))
    if len(found) > args.show:
        print("%d more not shown. Add an old address with --address to sort them, or --show %d.\n"
              % (len(found) - args.show, len(found)))
    if found:
        print("Same name does not mean same person. Claim only what is yours, "
              "free, at https://claimit.ca.gov")
    else:
        print("Nothing under this name. Try a maiden name with --also, or a lower --min.")


# ---------------------------------------------------------------- official links

def load_sources():
    with open(os.path.join(HERE, "sources.json"), encoding="utf-8") as f:
        return json.load(f)


def cmd_plan(args):
    data = load_sources()
    wanted = [s for s in re.split(r"[,\s]+", args.states.upper()) if s]
    unknown = [s for s in wanted if s not in data["states"]]
    if unknown:
        raise ToolError("Unknown state: %s. Use two letters, like CA or NY." % ", ".join(unknown))
    print("1. Every state at once\n   %s\n   %s\n" % (data["all_states"]["url"], data["all_states"]["note"]))
    n = 2
    for code in dict.fromkeys(wanted):
        s = data["states"][code]
        print("%d. %s\n   %s" % (n, s["name"], s["url"]))
        if code == "CA":
            print("   This one can be searched for you: python money.py ca --first F --last L")
        print()
        n += 1
    print("Federal money that no state list shows")
    for s in data["federal"]:
        print("   %s\n      %s" % (s["what"], s["url"]))


def host_of(url):
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urllib.parse.urlsplit(url)
        return (parts.hostname or "").rstrip(".").lower(), parts.username is not None
    except ValueError:
        return "", False


def is_official(url, data):
    host, disguised = host_of(url)
    if not host or disguised:
        return False
    known = {host_of(s["url"])[0] for s in list(data["states"].values()) + data["federal"]}
    known.add(host_of(data["all_states"]["url"])[0])
    bare = host[4:] if host.startswith("www.") else host
    return bare in {k[4:] if k.startswith("www.") else k for k in known} \
        or host.endswith(".gov")


def cmd_check(args):
    if is_official(args.url, load_sources()):
        print("OFFICIAL. %s is a government site or the states' own shared search." % host_of(args.url)[0])
        return 0
    print("NOT ON THE OFFICIAL LIST. Don't type your Social Security number or pay a fee there.\n"
          "Searching and claiming are free on the state's own site. Find yours with: "
          "python money.py plan --states XX")
    return 1


# ---------------------------------------------------------------- report

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Your lost money</title>
<style>body{font:17px/1.5 system-ui,sans-serif;background:#faf9f5;color:#111;margin:0}
main{max-width:860px;margin:auto;padding:48px 20px}h1{font-size:64px;line-height:1;margin:0 0 8px}
h2{margin:44px 0 12px}article{border:2px solid #111;border-radius:14px;padding:18px 20px;margin:12px 0;background:#fff}
b.sum{font-size:26px;display:block}a{color:#0b5d3b}li{margin:4px 0}</style>
<main><h1>%(total)s</h1><p>%(lead)s</p>%(items)s<h2>Checked</h2><ul>%(checked)s</ul>
<p>Private file, saved only on this computer. It has your old addresses in it, so don't share it.</p></main></html>"""


def cmd_report(args):
    try:
        with open(args.findings, encoding="utf-8-sig") as f:
            data = json.load(f)
        findings, checked = data["findings"], data.get("checked", [])
        for f in findings:
            f["amount"] = float(f.get("amount") or 0)
            f["source"], f["from"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ToolError("Can't read %s (%r). See 'findings.json' in SKILL.md for the format." % (args.findings, e))
    esc = lambda x: html.escape(str(x))
    mine = [f for f in findings if f.get("yours") is True]
    unsure = [f for f in findings if f.get("yours") is None]
    parts = []
    for title, group in (("Yours", mine), ("Check these", unsure)):
        if group:
            parts.append("<h2>%s</h2>" % title)
        for f in sorted(group, key=lambda f: -f["amount"]):
            link = f.get("claim_url", "")
            safe = is_official(link, load_sources()) and link.lower().startswith("https://")
            parts.append("<article><b class=sum>%s</b>%s, held by %s%s%s</article>" % (
                "$" + format(f["amount"], ",.2f") if f["amount"] else "Amount not listed",
                esc(f["from"]), esc(f["source"]),
                "<br>Bring " + ", ".join(esc(d) for d in f["documents"]) if f.get("documents") else "",
                '<br><a href="%s">%s</a>' % (esc(link), "Claim it here, free" if f.get("yours")
                                             else "Look it up on the official page") if safe else ""))
    page = PAGE % {
        "total": "$" + format(sum(f["amount"] for f in mine), ",.2f"),
        "lead": "%d yours, %d to check. The total counts only what you confirmed is yours." % (len(mine), len(unsure)),
        "items": "".join(parts), "checked": "".join("<li>%s</li>" % esc(c) for c in checked) or "<li>Nothing yet</li>"}
    out = os.path.abspath(args.out)
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print("Saved %s" % out)
    if args.open:
        webbrowser.open("file:///" + urllib.parse.quote(out.replace("\\", "/").lstrip("/"), safe="/:"))


# ---------------------------------------------------------------- command line

def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="money.py", description="Find money a US state is holding in your name.")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("plan", help="official pages to check for the states you lived in")
    c.add_argument("--states", required=True, help="two-letter codes, like CA,NY,TX")
    c.set_defaults(run=cmd_plan)
    c = sub.add_parser("ca", help="search California's full public file on this computer")
    c.add_argument("--first", required=True)
    c.add_argument("--last", required=True)
    c.add_argument("--also", action="append", default=[], help="maiden or other last name, repeatable")
    c.add_argument("--address", action="append", default=[],
                   help="old address like '12 Oak St, Fresno 93701', repeatable")
    c.add_argument("--min", choices=["500", "100", "10", "0"], default="100",
                   help="smallest amount in dollars (default 100)")
    c.add_argument("--file", help="a zip you downloaded yourself")
    c.add_argument("--json", help="save every match to this file")
    c.add_argument("--show", type=int, default=20)
    c.add_argument("--quiet", action="store_true")
    c.set_defaults(run=cmd_ca)
    c = sub.add_parser("check", help="is this link an official one?")
    c.add_argument("url")
    c.set_defaults(run=cmd_check)
    c = sub.add_parser("report", help="build a private report page from findings.json")
    c.add_argument("findings")
    c.add_argument("--out", default="my-money.html")
    c.add_argument("--open", action="store_true")
    c.set_defaults(run=cmd_report)
    args = p.parse_args(argv)
    try:
        return args.run(args) or 0
    except ToolError as e:
        print("\n%s" % e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
