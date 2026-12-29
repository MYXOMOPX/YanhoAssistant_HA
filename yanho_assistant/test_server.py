import unittest
from server import render, link, settings

DEFAULTS = dict(wakeword="Луна", ai_profile="Demo", sound="Classic")


class Profiles(unittest.TestCase):
    def test_profiles(self):
        html = render([dict(name="<A>", wakeword="Луна", bridge="http://a.local/"),
                       dict(name="B", wakeword="Борис", trainer="http://b.local:8780")], DEFAULTS)
        a, b = html.split("<section>")[1:]
        self.assertIn("&lt;A&gt;", a)
        self.assertIn("a.local/#account", a)
        self.assertIn("a.local/#routing", a)
        self.assertNotIn("b.local", a)
        self.assertIn("b.local:8780", b)
        self.assertNotIn("#account", b)

    def test_inheritance(self):
        station = dict(sound="   ", wakeword="Луна")
        changed = dict(DEFAULTS, ai_profile="Новый", wakeword="Другое")
        self.assertIn("Demo", settings(DEFAULTS, station))
        result = settings(changed, station)
        self.assertIn("Новый", result)
        self.assertIn("Луна", result)
        self.assertNotIn("Другое", result)
        self.assertIn("Classic", result)
        self.assertEqual(result.count("общее"), 2)
        self.assertEqual(settings(changed, {}).count("общее"), 3)

    def test_native_and_mixed_profiles(self):
        defaults = dict(DEFAULTS, wakeword="Алиса")
        stations = [dict(name="A", trainer="http://a.local/", bridge="http://b.local/")]
        html = render(stations, defaults)
        self.assertNotIn("a.local", html)
        self.assertNotIn("Classic", html)
        self.assertIn("#account", html)
        stations.append(dict(name="B", wakeword="Луна", trainer="http://c.local/"))
        html = render(stations, defaults)
        self.assertNotIn("a.local", html)
        self.assertIn("c.local", html)
        self.assertIn("Classic", html)

    def test_invalid_links(self):
        for url in (None, "javascript:alert(1)", "http://user:pass@example.org",
                    "https://example.org/?secret=x", "http://host:99999"):
            self.assertEqual(link(url, "test"), "")
