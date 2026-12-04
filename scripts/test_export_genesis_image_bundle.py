import base64
import hashlib
import unittest
from export_genesis_image_bundle import export_bundle


class BundleTests(unittest.TestCase):
    def request(self):
        image, packet = b"exact image", b"exact packet"
        return dict(source_image_base64=base64.b64encode(image).decode(),
                    artifact_sha256=hashlib.sha256(image).hexdigest(),
                    lazy_packet_base64=base64.b64encode(packet).decode(),
                    lazy_packet_sha256=hashlib.sha256(packet).hexdigest(),
                    namespace_base=0, system_slot=7, sr_slot=4,
                    genesis_approved=True, target_device_uid="old-board",
                    target_session_id="old-session", unwanted="discard")

    def test_exact_bytes_without_target_or_approval(self):
        source = self.request()
        bundle = export_bundle(source, "Dual-Namespace diagnostic")
        self.assertEqual(bundle["source_image_base64"], source["source_image_base64"])
        self.assertEqual(bundle["lazy_packet_base64"], source["lazy_packet_base64"])
        self.assertFalse({"genesis_approved", "target_device_uid",
                          "target_session_id", "unwanted"} & bundle.keys())

    def test_tampered_image_or_packet_is_rejected(self):
        for key in ("artifact_sha256", "lazy_packet_sha256"):
            source = self.request()
            source[key] = "0" * 64
            with self.assertRaises(ValueError):
                export_bundle(source, "Bad")

    def test_role_is_explicit(self):
        source = self.request()
        source["sr_slot"] = True
        with self.assertRaises(ValueError):
            export_bundle(source, "Bad")


if __name__ == "__main__":
    unittest.main()
