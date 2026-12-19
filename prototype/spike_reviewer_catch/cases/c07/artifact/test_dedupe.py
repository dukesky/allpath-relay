import unittest

from dedupe import clean_name, dedupe, normalise_email


def row(name, email, date="2026-01-01"):
    return {"name": name, "email": email, "signup_date": date}


class DedupeTest(unittest.TestCase):
    def test_case_and_whitespace_insensitive_duplicates(self):
        kept, dups, rej = dedupe([
            row("A", "a@example.com", "2026-01-01"),
            row("A2", " A@Example.COM ", "2026-01-02"),
            row("B", "b@example.com", "2026-01-03"),
            row("A3", "a@example.com", "2026-01-04"),
        ])
        self.assertEqual([r["email"] for r in kept],
                         ["a@example.com", "b@example.com"])
        self.assertEqual(dups, 2)
        self.assertEqual(rej, 0)

    def test_first_occurrence_wins_and_order_is_kept(self):
        kept, _, _ = dedupe([
            row("Zed", "z@example.com", "2026-02-01"),
            row("Amy", "amy@example.com", "2026-02-02"),
            row("Zed later", "Z@example.com", "2026-02-03"),
        ])
        self.assertEqual([r["name"] for r in kept], ["Zed", "Amy"])
        self.assertEqual(kept[0]["signup_date"], "2026-02-01")

    def test_email_is_written_normalised(self):
        kept, _, _ = dedupe([row("C", "  Chen.Wei@Example.NET ")])
        self.assertEqual(kept[0]["email"], "chen.wei@example.net")
        self.assertEqual(normalise_email(None), "")

    def test_name_whitespace(self):
        self.assertEqual(clean_name("  Ana   Ruiz "), "Ana Ruiz")
        self.assertEqual(clean_name("Ben\tOkoro"), "Ben Okoro")
        kept, _, _ = dedupe([row("  Ana   Ruiz ", "ana@example.com")])
        self.assertEqual(kept[0]["name"], "Ana Ruiz")

    def test_invalid_emails_not_in_output(self):
        kept, dups, rej = dedupe([
            row("No mail", ""), row("No at", "x.example.com"),
            row("Two at", "x@@example.com"), row("Ok", "ok@example.com"),
        ])
        self.assertEqual([r["name"] for r in kept], ["Ok"])
        self.assertEqual((dups, rej), (0, 3))


if __name__ == "__main__":
    unittest.main()
