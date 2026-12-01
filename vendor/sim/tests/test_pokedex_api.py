"""Unit tests for the Pokedex and Moves API endpoints.

Covers:
- Sorting by national dex id (Gen 1 through Gen 4)
- Eligible Pokemon only (no legendaries, no mythicals, base forms only, supported moves >= 4)
- Pagination (no duplicates, no gaps across pages)
- Limit cap (capped at 100)
- Bad parameters validation returning 400
- Unknown Pokemon returning 404
- Move legality and every returned move passing is_move_supported
"""

import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from engine.data import is_move_supported, load_all
from ui.server import SimulatorRequestHandler


class TestPokedexApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all()
        # Spin up a live test server on ephemeral port
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), SimulatorRequestHandler)
        cls.port = cls.httpd.server_address[1]
        cls.server_thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.server_thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path: str):
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url)
        try:
            with urllib.request.urlopen(req) as resp:
                status = resp.status
                body = resp.read().decode("utf-8")
                return status, json.loads(body)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8")
            try:
                data = json.loads(body)
            except Exception:
                data = {"error": body}
            return e.code, data

    def test_sorted_by_dex(self):
        """API must return Pokemon sorted strictly by national dex id."""
        status, data = self._get("/api/pokedex?offset=0&limit=100")
        self.assertEqual(status, 200)
        items = data.get("pokemon") or data.get("results")
        self.assertGreater(len(items), 0)

        prev_id = -1
        for mon in items:
            cur_id = mon["id"]
            self.assertGreater(cur_id, prev_id, f"ID {cur_id} must be strictly greater than {prev_id}")
            prev_id = cur_id

        # Verify generation sequencing
        # First item should be Gen 1 (e.g. Bulbasaur #1)
        self.assertEqual(items[0]["id"], 1)
        self.assertEqual(items[0]["gen"], 1)

    def test_no_legendaries_or_alternate_forms(self):
        """Must exclude legendaries, mythicals, alternate forms, and Pokemon with < 4 moves."""
        # Fetch all eligible Pokemon across pagination
        all_pokemon = []
        offset = 0
        limit = 100
        while True:
            status, data = self._get(f"/api/pokedex?offset={offset}&limit={limit}")
            self.assertEqual(status, 200)
            items = data.get("pokemon") or data.get("results")
            all_pokemon.extend(items)
            next_offset = data.get("next_offset")
            if next_offset is None:
                break
            offset = next_offset

        self.assertGreater(len(all_pokemon), 400)

        # Check banned species are absent
        banned = {
            "mewtwo", "mew", "articuno", "zapdos", "moltres",
            "lugia", "ho-oh", "celebi", "raikou", "entei", "suicune",
            "kyogre", "groudon", "rayquaza", "jirachi", "deoxys",
            "dialga", "palkia", "giratina", "arceus", "darkrai", "shaymin",
            "rotom-wash", "rotom-fan", "rotom-frost", "rotom-heat", "rotom-mow",
            "deoxys-attack", "deoxys-defense", "deoxys-speed", "castform-sunny"
        }
        all_idents = {p["identifier"] for p in all_pokemon}
        for b in banned:
            self.assertNotIn(b, all_idents, f"Banned or alternate form {b} must not appear in pokedex")

        # Check every returned Pokemon satisfies legality criteria
        for p in all_pokemon:
            ident = p["identifier"]
            pkmn = self.data.pokemon.get(ident)
            self.assertIsNotNone(pkmn)
            self.assertTrue(pkmn.is_default_form, f"{ident} must be default form")
            self.assertFalse(pkmn.is_legendary, f"{ident} must not be legendary")
            self.assertFalse(pkmn.is_mythical, f"{ident} must not be mythical")
            self.assertGreaterEqual(p["supported_move_count"], 4)

    def test_pagination_no_duplicates_or_gaps(self):
        """Paging through the API produces no duplicate entries and no skipped entries."""
        page_size = 40
        offset = 0
        collected_ids = []
        total_reported = None

        while True:
            status, data = self._get(f"/api/pokedex?offset={offset}&limit={page_size}")
            self.assertEqual(status, 200)
            if total_reported is None:
                total_reported = data["total"]
            else:
                self.assertEqual(total_reported, data["total"])

            items = data.get("pokemon") or data.get("results")
            for item in items:
                collected_ids.append(item["id"])

            next_off = data.get("next_offset")
            if next_off is None:
                break
            self.assertEqual(next_off, offset + len(items))
            offset = next_off

        self.assertEqual(len(collected_ids), total_reported)
        self.assertEqual(len(set(collected_ids)), len(collected_ids), "No duplicate Pokemon IDs across pages")

    def test_limit_cap(self):
        """Limit parameter must be capped at 100."""
        status, data = self._get("/api/pokedex?limit=250")
        self.assertEqual(status, 200)
        items = data.get("pokemon") or data.get("results")
        self.assertLessEqual(len(items), 100)
        self.assertEqual(data.get("limit"), 100)

    def test_bad_params_return_400(self):
        """Invalid query parameters must return HTTP 400."""
        bad_urls = [
            "/api/pokedex?offset=-1",
            "/api/pokedex?offset=invalid",
            "/api/pokedex?limit=0",
            "/api/pokedex?limit=-10",
            "/api/pokedex?limit=bad",
            "/api/pokedex?q=" + ("x" * 31),
            "/api/pokedex?type=nuclear",
            "/api/pokedex?type=fake_type",
            "/api/pokedex?gen=5",
            "/api/pokedex?gen=-1",
            "/api/pokedex?gen=gen1",
        ]
        for url in bad_urls:
            status, data = self._get(url)
            self.assertEqual(status, 400, f"Expected 400 for {url}, got {status}: {data}")
            self.assertIn("error", data)

    def test_every_returned_move_passes_is_move_supported(self):
        """GET /api/pokedex/<identifier>/moves returns only supported moves for that Pokemon."""
        test_pokemon = ["garchomp", "lucario", "snorlax", "pikachu", "spiritomb", "milotic"]
        for sp in test_pokemon:
            status, moves = self._get(f"/api/pokedex/{sp}/moves")
            self.assertEqual(status, 200, f"Failed for {sp}: {moves}")
            if isinstance(moves, dict) and "moves" in moves:
                move_list = moves["moves"]
            else:
                move_list = moves

            self.assertGreaterEqual(len(move_list), 4, f"{sp} must have at least 4 supported moves")
            legal_learnset = self.data.learnsets.get(sp, set())

            # Check required fields and legality
            prev_power = 9999
            for m in move_list:
                m_ident = m["identifier"]
                self.assertIn("name", m)
                self.assertIn("type", m)
                self.assertIn("category", m)
                self.assertIn("power", m)
                self.assertIn("accuracy", m)
                self.assertIn("pp", m)
                self.assertIn("priority", m)

                # Check simulator support
                self.assertTrue(
                    is_move_supported(m_ident),
                    f"Move {m_ident} on {sp} must pass is_move_supported"
                )
                self.assertIn(m_ident, legal_learnset, f"Move {m_ident} must be in {sp}'s learnset")

    def test_unknown_pokemon_moves_returns_404(self):
        """Unknown Pokemon identifier must return 404 JSON with no trace or paths."""
        status, data = self._get("/api/pokedex/non_existent_mon_9999/moves")
        self.assertEqual(status, 404)
        self.assertIn("error", data)
        # Verify no stack trace or local directory leaks
        body_str = json.dumps(data)
        self.assertNotIn("Traceback", body_str)
        self.assertNotIn("c:\\", body_str.lower())
        self.assertNotIn("projects", body_str.lower())


if __name__ == "__main__":
    unittest.main()
