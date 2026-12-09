"""Tests for live sessions (live.py) and their HTTP routes. Stdlib only, no model needed."""

from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from jobs import JobStore, RenderError  # noqa: E402
from live import Busy, LiveService, SessionNotFound, TooManySessions  # noqa: E402
from runner import FakeRunner  # noqa: E402
import server  # noqa: E402

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 60
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 60


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class LiveServiceTests(unittest.TestCase):
    def service(self, render=None, **kw):
        prepared = []

        def prepare(garment, category, photo_type):
            prepared.append((garment, category, photo_type))
            return {"garment": garment}

        def default_render(p, person, steps, seed):
            return person + bytes([steps, seed]), {"render": 0.01}

        self.prepared = prepared
        return LiveService(prepare, render or default_render, **kw)

    def test_garment_prepared_once_then_frames_render(self):
        svc = self.service()
        s = svc.open(PNG, "tops", "flat-lay", steps=2, seed=7)
        self.assertEqual(len(self.prepared), 1)
        for _ in range(3):
            image, timings, seed = svc.frame(s.id, JPEG)
            self.assertEqual(image, JPEG + bytes([2, 7]))
            self.assertIn("render", timings)
            self.assertEqual(seed, 7)
        self.assertEqual(len(self.prepared), 1)  # not prepared again per frame
        self.assertEqual(svc.get(s.id).frames, 3)

    def test_one_frame_in_flight(self):
        gate = threading.Event()
        started = threading.Event()

        def slow(p, person, steps, seed):
            started.set()
            gate.wait(2)
            return person, {}

        svc = self.service(render=slow)
        s = svc.open(PNG, "tops", "auto", 1, 1)
        t = threading.Thread(target=svc.frame, args=(s.id, JPEG))
        t.start()
        started.wait(2)
        with self.assertRaises(Busy):
            svc.frame(s.id, JPEG)
        gate.set()
        t.join(2)
        self.assertEqual(svc.frame(s.id, JPEG)[0], JPEG)  # free again

    def test_render_errors_free_the_session(self):
        def broken(p, person, steps, seed):
            raise RenderError("image_invalid", "bad")

        svc = self.service(render=broken)
        s = svc.open(PNG, "tops", "auto", 1, 1)
        for _ in range(2):
            with self.assertRaises(RenderError):
                svc.frame(s.id, JPEG)
        self.assertFalse(svc.get(s.id).busy)

    def picking(self, seeds=(2, 42, 1)):
        picks = []

        def pick(p, person, steps, candidates):
            picks.append(tuple(candidates))
            return person + b"picked", {"render": 0.03, "pick": 0.01}, candidates[1]

        svc = self.service(pick=pick, seeds=seeds)
        return svc, picks

    def test_first_keyframe_picks_the_seed_then_keeps_it(self):
        svc, picks = self.picking()
        self.assertTrue(svc.picks_seeds)
        s = svc.open(PNG, "tops", "auto", 2)
        self.assertIsNone(s.seed)
        image, timings, seed = svc.frame(s.id, JPEG)
        self.assertEqual((image, seed, picks), (JPEG + b"picked", 42, [(2, 42, 1)]))
        self.assertIn("pick", timings)
        image, _, seed = svc.frame(s.id, JPEG)  # later keyframes: one render with the picked seed
        self.assertEqual((image, seed, len(picks)), (JPEG + bytes([2, 42]), 42, 1))

    def test_a_seed_from_the_client_is_kept(self):
        svc, picks = self.picking()
        s = svc.open(PNG, "tops", "auto", 2, seed=5)
        self.assertEqual(svc.frame(s.id, JPEG)[2], 5)
        self.assertEqual(picks, [])

    def test_no_picking_without_two_seeds(self):
        svc, picks = self.picking(seeds=(9,))
        self.assertFalse(svc.picks_seeds)
        s = svc.open(PNG, "tops", "auto", 2)
        self.assertEqual((s.seed, svc.frame(s.id, JPEG)[2], picks), (9, 9, []))
        plain = self.service()  # no picker, no seeds: the old default
        self.assertEqual(plain.open(PNG, "tops", "auto", 2).seed, 42)

    def test_a_failed_pick_leaves_the_seed_open(self):
        def broken(p, person, steps, candidates):
            raise RenderError("image_invalid", "bad")

        svc = self.service(pick=broken, seeds=(2, 42))
        s = svc.open(PNG, "tops", "auto", 2)
        with self.assertRaises(RenderError):
            svc.frame(s.id, JPEG)
        self.assertIsNone(svc.get(s.id).seed)  # the next keyframe picks again
        self.assertFalse(svc.get(s.id).busy)

    def test_expiry_close_and_limit(self):
        clock = Clock()
        svc = self.service(ttl_s=60, max_sessions=2, clock=clock)
        a = svc.open(PNG, "tops", "auto", 1, 1)
        b = svc.open(PNG, "tops", "auto", 1, 1)
        with self.assertRaises(TooManySessions):
            svc.open(PNG, "tops", "auto", 1, 1)
        self.assertTrue(svc.close(a.id))
        self.assertFalse(svc.close(a.id))
        with self.assertRaises(SessionNotFound):
            svc.frame(a.id, JPEG)
        clock.t += 30
        svc.frame(b.id, JPEG)  # keeps it alive
        clock.t += 45
        self.assertIsNotNone(svc.get(b.id))
        clock.t += 20
        self.assertIsNone(svc.get(b.id))
        self.assertEqual(svc.count(), 0)


def data_url(mime, raw):
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


class LiveHttpTests(unittest.TestCase):
    token = None

    def setUp(self):
        runner = FakeRunner(seconds=0.05)
        self.live = LiveService(runner.prepare_live, runner.render_live)
        self.httpd = server.serve("127.0.0.1", 0, JobStore(), runner.run, runner.info, self.token, 30, self.live, 2)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def request(self, method, path, data=None, headers=None):
        h = dict(headers or {})
        if self.token:
            h.setdefault("Authorization", f"Bearer {self.token}")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status, dict(res.headers), res.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def open_session(self, **kw):
        body = {"garment_image": data_url("image/png", PNG), "category": "tops"}
        body.update(kw)
        status, _, raw = self.request("POST", "/v1/live", json.dumps(body).encode(), {"Content-Type": "application/json"})
        return status, json.loads(raw)

    def test_session_frames_and_close(self):
        status, s = self.open_session()
        self.assertEqual(status, 201)
        self.assertEqual(s["steps"], 2)  # the server's live default
        status, headers, image = self.request("POST", f"/v1/live/{s['id']}/frame", JPEG, {"Content-Type": "image/jpeg"})
        self.assertEqual(status, 200)
        self.assertEqual(image, JPEG)
        self.assertEqual(headers["Content-Type"], "image/jpeg")
        self.assertIn("render=", headers["X-Timings"])
        self.assertEqual(headers["X-Seed"], "42")
        status, _, raw = self.request("DELETE", f"/v1/live/{s['id']}")
        self.assertEqual((status, json.loads(raw)), (200, {"closed": True}))
        status, _, raw = self.request("POST", f"/v1/live/{s['id']}/frame", JPEG, {"Content-Type": "image/jpeg"})
        self.assertEqual((status, json.loads(raw)["error"]["code"]), (404, "not_found"))

    def test_seed_auto_when_the_server_picks(self):
        runner = FakeRunner(seconds=0.05)
        self.live._pick, self.live._seeds = runner.render_live_pick, (2, 42, 1)  # as main() sets it up
        status, s = self.open_session()
        self.assertEqual((status, s["seed"]), (201, "auto"))
        _, headers, _ = self.request("POST", f"/v1/live/{s['id']}/frame", JPEG, {"Content-Type": "image/jpeg"})
        self.assertEqual(headers["X-Seed"], "2")  # the fake picks the first seed
        self.assertIn("pick=", headers["X-Timings"])
        self.assertEqual(self.open_session(seed=7)[1]["seed"], 7)

    def test_steps_from_the_client_are_clamped(self):
        self.assertEqual(self.open_session(num_timesteps=99)[1]["steps"], 50)
        self.assertEqual(self.open_session(num_timesteps=0)[1]["steps"], 1)

    def test_bad_input(self):
        status, body = self.open_session(category="shoes")
        self.assertEqual((status, body["error"]["code"]), (400, "bad_request"))
        _, s = self.open_session()
        status, _, raw = self.request("POST", f"/v1/live/{s['id']}/frame", b"not an image", {"Content-Type": "image/jpeg"})
        self.assertEqual((status, json.loads(raw)["error"]["code"]), (400, "image_invalid"))

    def test_cors_for_the_extension_only(self):
        ok = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        status, headers, _ = self.request("OPTIONS", "/v1/live", headers={"Origin": ok, "Access-Control-Request-Method": "POST"})
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], ok)
        self.assertIn("Authorization", headers["Access-Control-Allow-Headers"])
        status, _, _ = self.request("OPTIONS", "/v1/live", headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        _, s = self.open_session()
        _, headers, _ = self.request("POST", f"/v1/live/{s['id']}/frame", JPEG, {"Content-Type": "image/jpeg", "Origin": ok})
        self.assertEqual(headers["Access-Control-Allow-Origin"], ok)
        self.assertEqual(headers["Access-Control-Expose-Headers"], "X-Timings, X-Seed")


class LiveHttpTokenTests(LiveHttpTests):
    token = "s3cret-token"

    def test_wrong_token(self):
        status, _, _ = self.request("POST", "/v1/live", b"{}", {"Authorization": "Bearer nope", "Content-Type": "application/json"})
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
