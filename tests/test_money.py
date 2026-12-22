"""python -m unittest discover tests"""
import contextlib, csv, io, json, os, struct, sys, tempfile, unittest, zipfile
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import money

HEAD = ["PROPERTY_ID", "PROPERTY_TYPE", "CASH_REPORTED", "SHARES_REPORTED", "NAME_OF_SECURITIES_REPORTED",
        "NO_OF_OWNERS", "OWNER_NAME", "OWNER_STREET_1", "OWNER_STREET_2", "OWNER_STREET_3", "OWNER_CITY",
        "OWNER_STATE", "OWNER_ZIP", "OWNER_COUNTRY_CODE", "CURRENT_CASH_BALANCE", "NUMBER_OF_PENDING_CLAIMS",
        "NUMBER_OF_PAID_CLAIMS", "HOLDER_NAME", "HOLDER_STREET_1", "HOLDER_STREET_2", "HOLDER_STREET_3",
        "HOLDER_CITY", "HOLDER_STATE", "HOLDER_ZIP", "CUSIP"]


def row(owner, cash="500.00", street="", city="", zip_="", holder="TEST BANK", pid="1", shares="0"):
    r = dict.fromkeys(HEAD, "")
    r.update(PROPERTY_ID=pid, PROPERTY_TYPE="1: Checking account", SHARES_REPORTED=shares, NO_OF_OWNERS="1",
             OWNER_NAME=owner, OWNER_STREET_1=street, OWNER_CITY=city, OWNER_STATE="CA", OWNER_ZIP=zip_,
             CURRENT_CASH_BALANCE=cash, NUMBER_OF_PENDING_CLAIMS="0", NUMBER_OF_PAID_CLAIMS="0", HOLDER_NAME=holder)
    return [r[h] for h in HEAD]


def make_csv(rows, end="\r\n", last_newline=True):
    f = io.StringIO()
    w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator=end)
    w.writerow(HEAD)
    w.writerows(rows)
    text = f.getvalue()
    return (text if last_newline else text.rstrip("\r\n")).encode()


class OneWay(io.RawIOBase):
    """Forces zipfile to write data descriptors, like a server that streams."""
    def __init__(self): self.b = bytearray()
    def writable(self): return True
    def write(self, d): self.b += d; return len(d)


def make_zip(parts, streamed=False):
    raw = OneWay() if streamed else io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
        for i, p in enumerate(parts):
            z.writestr("part%d.csv" % i, p)
    return bytes(raw.b) if streamed else raw.getvalue()


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = money.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Names(unittest.TestCase):
    def level(self, owner, first="Jane", *lasts):
        return money.Person(first, lasts or ["Smith"]).match_name(owner)

    def test_order_and_middle(self):
        for owner in ("SMITH JANE", "JANE SMITH", "SMITH JANE A", "Smith, Jane", "SMITH JANE & BOB"):
            self.assertEqual(self.level(owner), "full", owner)

    def test_not_other_people(self):
        for owner in ("SMITHSON JANE", "SMITH JANET", "SMITH ROBERT", "JANE DOE", "GOLDSMITH JANE", "SMITH JOHN"):
            self.assertIsNone(self.level(owner), owner)

    def test_initial(self):
        self.assertEqual(self.level("SMITH J"), "initial")
        self.assertEqual(self.level("J A SMITH"), "initial")
        self.assertIsNone(self.level("SMITH J ROBERT"))

    def test_nicknames(self):
        self.assertEqual(self.level("SMITH BOB", "Robert"), "full")
        self.assertEqual(self.level("SMITH ROBERT", "Bob"), "full")

    def test_apostrophes_accents_hyphens(self):
        for owner in ("O'BRIEN JANE", "OBRIEN JANE", "O BRIEN JANE"):
            self.assertEqual(self.level(owner, "Jane", "O'Brien"), "full", owner)
        self.assertEqual(self.level("DIAZ JOSE", "José", "Díaz"), "full")
        for owner in ("GARCIA-LOPEZ ANA", "GARCIA LOPEZ ANA", "GARCIALOPEZ ANA"):
            self.assertEqual(self.level(owner, "Ana", "Garcia-Lopez"), "full", owner)
        self.assertEqual(self.level("DE LA CRUZ ANA", "Ana", "de la Cruz"), "full")

    def test_same_first_and_last(self):
        self.assertIsNone(self.level("JAMES ROBERT", "James", "James"))
        self.assertEqual(self.level("JAMES JAMES", "James", "James"), "full")

    def test_bad_names(self):
        with self.assertRaises(money.ToolError):
            money.Person("", ["Smith"])


class Addresses(unittest.TestCase):
    def check(self, mine, street="", city="", zip_=""):
        p = money.Person("Jane", ["Smith"], [mine])
        return money.match_address(p, dict(street1=street, street2="", street3="", city=city, zip=zip_))

    def test_levels(self):
        mine = "12 Oak St, Fresno, CA 93701"
        self.assertEqual(self.check(mine, "12 OAK STREET", "FRESNO", "93701"), "street")
        self.assertEqual(self.check(mine, "12 N OAK ST APT 4", "FRESNO", "93701-1234"), "street")
        self.assertEqual(self.check(mine, "99 ELM ST", "FRESNO", "93650"), "place")
        self.assertEqual(self.check(mine, "12 OAK ST", "SAN DIEGO", "92101"), "")
        self.assertEqual(self.check(mine), "")
        self.assertEqual(self.check("Fresno", "", "FRESNO"), "place")
        self.assertEqual(self.check("12 Oak St", "12 OAK ST", "FRESNO", "93701"), "street")


class Search(unittest.TestCase):
    ROWS = [row("SMITH JANE", "900.10", "12 OAK ST", "FRESNO", "93701", pid="A"),
            row("SMITH JANE", "7000.00", "1 ELM ST", "OAKLAND", "94601", pid="B"),
            row("DOE JOHN", holder="SMITH JANE LLC", pid="C"),
            row("SMITH J", street="12 OAK ST", city="FRESNO", zip_="93701", pid="D"),
            row("SMITH J", pid="E"), row('SMITH JANE "JJ"', "1.00", "A, B", pid="F")]

    def ids(self, blob, chunk):
        with mock.patch.object(money, "CHUNK", chunk), tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.zip")
            with open(path, "wb") as f:
                f.write(blob)
            p = money.Person("Jane", ["Smith"], ["12 Oak St, Fresno 93701"])
            found, stats = money.scan(path, p, "t", True)
        return {r["id"]: r["level"] for r in found}, stats["rows"]

    def test_every_chunk_size_and_zip_kind(self):
        want = {"A": "strong", "B": "name only", "D": "strong", "F": "name only"}
        for streamed in (False, True):
            for last in (False, True):
                blob = make_zip([make_csv(self.ROWS[:3], last_newline=last), make_csv(self.ROWS[3:], "\n", last)], streamed)
                for chunk in (1, 7, 64, 1 << 20):
                    got, rows = self.ids(blob, chunk)
                    self.assertEqual(got, want, (streamed, last, chunk))
                    self.assertEqual(rows, 6, (streamed, last, chunk))

    def test_line_break_inside_an_address(self):
        rows = [row("SMITH JANE", street="12 OAK ST\n", city="FRESNO", zip_="93701", pid="1"),
                row("DOE JOHN", street="9 ELM\r\nAPT 2", pid="2"),
                row("SMITH JANE", street="9 ELM\r\nAPT 2", pid="3"), row("SMITH JANE", pid="4")]
        for chunk in (1, 7, 1 << 20):
            got, count = self.ids(make_zip([make_csv(rows)]), chunk)
            self.assertEqual(got, {"1": "strong", "3": "name only", "4": "name only"})
            self.assertEqual(count, 4)

    def test_other_spellings_reach_the_name_check(self):
        for typed, stored in (("Obrien", "O'BRIEN"), ("O'Brien", "OBRIEN"), ("McDonald", "MC DONALD"),
                              ("Delacruz", "DE LA CRUZ"), ("De La Cruz", "DELACRUZ"), ("Li", "LI"),
                              ("Garcia-Lopez", "GARCIALOPEZ"), ("Dangelo", "D'ANGELO"), ("St. John", "STJOHN"),
                              ("Lee", "LEE"), ("Van Dyke", "VANDYKE"), ("Vandyke", "VAN DYKE")):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "x.zip")
                with open(path, "wb") as f:
                    f.write(make_zip([make_csv([row(stored + " JANE"), row("LIEBERMAN JANE")])]))
                found, _ = money.scan(path, money.Person("Jane", [typed]), "t", True)
                self.assertEqual([r["owner"] for r in found], [stored + " JANE"], typed)

    def test_same_property_counts_once(self):
        with tempfile.TemporaryDirectory() as d:
            z = os.path.join(d, "x.zip")
            with open(z, "wb") as f:
                f.write(make_zip([make_csv([row("SMITH JANE", pid="7"), row("SMITH JANE", pid="7", street="1 A ST")])]))
            self.assertIn("1 with the name only", run("ca", "--first", "Jane", "--last", "Smith", "--file", z)[1])

    def test_cut_download(self):
        blob = make_zip([make_csv(self.ROWS * 200)])
        with self.assertRaises(money.ToolError):
            self.ids(blob[:len(blob) // 2], 64)

    def test_not_a_zip(self):
        with self.assertRaises(money.ToolError):
            self.ids(b"<html>blocked</html>", 64)

    def test_changed_columns(self):
        with self.assertRaises(money.ToolError):
            self.ids(make_zip([b"A,B\r\n1,2\r\n"]), 64)

    def test_command_prints_and_saves(self):
        with tempfile.TemporaryDirectory() as d:
            z, j = os.path.join(d, "x.zip"), os.path.join(d, "o.json")
            with open(z, "wb") as f:
                f.write(make_zip([make_csv(self.ROWS)]))
            code, out, _ = run("ca", "--first", "jane", "--last", "smith", "--file", z,
                               "--address", "12 Oak St, Fresno 93701", "--json", j)
            self.assertEqual(code, 0)
            self.assertIn("2 with your street address", out)
            self.assertIn("$900.10", out)
            self.assertLess(out.index("$900.10"), out.index("$7,000.00"))
            with open(j, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 4)
            code, out, _ = run("ca", "--first", "Zoe", "--last", "Nobody", "--file", z)
            self.assertEqual(code, 0)
            self.assertIn("Nothing under this name", out)

    def test_blocked_download_is_explained(self):
        e = money.urllib.error.HTTPError("u", 403, "no", {}, io.BytesIO())
        with mock.patch.object(money.urllib.request, "urlopen", side_effect=e):
            code, _, err = run("ca", "--first", "Jane", "--last", "Smith")
        self.assertEqual(code, 2)
        self.assertIn("--file", err)


class Links(unittest.TestCase):
    def test_all_states(self):
        s = money.load_sources()
        self.assertEqual(len(s["states"]), 51)
        for x in list(s["states"].values()) + s["federal"] + [s["all_states"]]:
            self.assertTrue(x["url"].startswith("https://"), x)
            self.assertTrue(money.is_official(x["url"], s), x)

    def test_fakes(self):
        s = money.load_sources()
        for u in ("https://claimit-ca.gov.com", "https://missingmoney.com.claims.io", "https://missing-money.com",
                  "https://claimit.ca.gov@evil.com/", "https://evil.com/claimit.ca.gov", "claimitcagov.com", "",
                  "https://evilmissingmoney.com", "https://www.findyourunclaimedproperty.com.co"):
            self.assertFalse(money.is_official(u, s), u)
        for u in ("claimit.ca.gov", "MissingMoney.com/en", "http://www.nccash.gov/x", "https://claimit.ca.gov./"):
            self.assertTrue(money.is_official(u, s), u)

    def test_plan(self):
        code, out, _ = run("plan", "--states", "ny, ca")
        self.assertEqual(code, 0)
        self.assertIn("claimit.ca.gov", out)
        self.assertEqual(run("plan", "--states", "ZZ")[0], 2)
        self.assertEqual(run("check", "https://evil.com")[0], 1)


class Report(unittest.TestCase):
    def make(self, data):
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, "f.json"), os.path.join(d, "o.html")
            with open(src, "w", encoding="utf-8") as f:
                f.write(data if isinstance(data, str) else json.dumps(data))
            code = run("report", src, "--out", out)[0]
            if code:
                return code, ""
            with open(out, encoding="utf-8") as f:
                return code, f.read()

    def test_total_counts_only_yours(self):
        code, page = self.make({"checked": ["California"], "findings": [
            {"amount": 100.5, "from": "BANK <b>", "source": "California", "yours": True, "claim_url": "https://claimit.ca.gov/x"},
            {"amount": 900, "from": "X", "source": "Texas", "yours": None, "claim_url": "javascript:alert(1)"},
            {"amount": 5000, "from": "Other Jane", "source": "Ohio", "yours": False}]})
        self.assertEqual(code, 0)
        self.assertIn("<h1>$100.50</h1>", page)
        self.assertIn("BANK &lt;b&gt;", page)
        self.assertNotIn("javascript:", page)
        self.assertNotIn("Other Jane", page)

    def test_bad_input(self):
        for bad in ("{", "[]", '{"findings":[{"amount":"x"}]}', '{"findings":[{}]}', '{"findings":[1]}'):
            self.assertEqual(self.make(bad)[0], 2, bad)


if __name__ == "__main__":
    unittest.main()
