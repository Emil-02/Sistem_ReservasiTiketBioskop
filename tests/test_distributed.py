import unittest
from unittest.mock import patch

import app as aplikasi
from modules import jaringan


class DistributedModeTest(unittest.TestCase):
    def setUp(self):
        self.node_lama = jaringan.NODE_ID
        self.nodes_lama = jaringan.NODES
        self.secret_lama = jaringan.SECRET
        jaringan.NODE_ID = "jakarta"
        jaringan.NODES = {
            "jakarta": "http://127.0.0.1:5001",
            "makassar": "http://127.0.0.1:5002",
            "surabaya": "http://127.0.0.1:5003",
        }
        jaringan.SECRET = "test-secret"
        aplikasi.app.config["TESTING"] = True
        self.client = aplikasi.app.test_client()

    def tearDown(self):
        jaringan.NODE_ID = self.node_lama
        jaringan.NODES = self.nodes_lama
        jaringan.SECRET = self.secret_lama

    def test_endpoint_internal_ditolak_tanpa_secret(self):
        self.assertEqual(self.client.get("/api/internal/status").status_code, 403)

    def test_endpoint_internal_mengembalikan_node_lokal(self):
        response = self.client.get(
            "/api/internal/status", headers={"X-Cinema-Secret": "test-secret"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["kunci"], "jakarta")

    @patch("app.jaringan.panggil")
    def test_booking_cabang_diteruskan_ke_laptop_cabang(self, panggil):
        panggil.return_value = {"sukses": True, "tiket": "TIX-TEST"}
        response = self.client.post("/api/booking", json={
            "cabang": "makassar", "kursi": ["A1"], "nama": "Budi"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["sukses"])
        panggil.assert_called_once()
        self.assertEqual(panggil.call_args.args[:3],
                         ("makassar", "/api/internal/booking", "POST"))

    @patch("app.jaringan.panggil")
    def test_node_mati_tidak_membocorkan_detail_error(self, panggil):
        detail = "Node makassar tidak dapat dihubungi: <urlopen error [Errno 111] Connection refused>"
        panggil.side_effect = RuntimeError(detail)
        with self.assertLogs(aplikasi.app.logger, "WARNING") as log:
            booking = self.client.post("/api/booking", json={
                "cabang": "makassar", "kursi": ["A1"], "nama": "Budi"})
            denah = self.client.get("/api/denah/makassar")
            nodes = self.client.get("/api/nodes")

        self.assertEqual(booking.status_code, 503)
        self.assertEqual(denah.status_code, 503)
        cabang_mati = [n for n in nodes.get_json() if not n["online"]]
        self.assertEqual({n["kunci"] for n in cabang_mati}, {"makassar", "surabaya"})
        for pesan in [booking.get_json()["error"], denah.get_json()["error"],
                      *(n["error"] for n in cabang_mati)]:
            self.assertNotIn("Errno", pesan)
            self.assertIn("tidak dapat dihubungi", pesan)
        self.assertIn("Errno 111", log.output[0])


if __name__ == "__main__":
    unittest.main()
