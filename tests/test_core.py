"""
Automated test suite for AudioShare v1.0.0 (stdlib unittest).
"""
import asyncio
import ctypes
import json
import os
import socket
import struct
import sys
import tempfile
import unittest

import aiohttp
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import audio_capture as ac
import config as cfg_mod
import i18n
import network_utils
import qr_generator
import server as srv_mod
import version


class TestLocalization(unittest.TestCase):
    def test_all_six_languages_key_parity_and_non_empty(self):
        self.assertEqual(len(i18n.SUPPORTED_LANGUAGES), 6)
        en_top = set(i18n.TRANSLATIONS["en"].keys())
        en_web = set(i18n.TRANSLATIONS["en"]["web"].keys())

        for code, _name in i18n.SUPPORTED_LANGUAGES:
            self.assertIn(code, i18n.TRANSLATIONS)
            lang_dict = i18n.TRANSLATIONS[code]
            self.assertEqual(set(lang_dict.keys()), en_top, f"Top keys mismatch for {code}")
            self.assertEqual(set(lang_dict["web"].keys()), en_web, f"Web keys mismatch for {code}")

            for k, v in lang_dict.items():
                if k == "web":
                    continue
                self.assertIsInstance(v, str)
                self.assertTrue(len(v.strip()) > 0, f"Empty desktop key {code}.{k}")

            for wk, wv in lang_dict["web"].items():
                self.assertIsInstance(wv, str)
                self.assertTrue(len(wv.strip()) > 0, f"Empty web key {code}.web.{wk}")

    def test_tr_formatting_and_fallback(self):
        self.assertIn("8080", i18n.tr("en", "app_err_port_busy", port=8080))
        self.assertEqual(i18n.tr("xx_unknown", "app_btn_copy"), i18n.tr("en", "app_btn_copy"))
        self.assertEqual(i18n.tr("en", "non_existent_key"), "non_existent_key")


class TestAudioCodecAndWasapi(unittest.TestCase):
    def test_ulaw_lut_roundtrip_and_half_bandwidth(self):
        samples = np.array([-30000, -15000, -4000, -500, 0, 500, 4000, 15000, 30000], dtype=np.int16)
        encoded = ac.encode_ulaw(samples)
        self.assertEqual(len(encoded), len(samples))  # 1 byte per sample vs 2 bytes in PCM16
        decoded = ac.decode_ulaw(encoded)
        self.assertEqual(decoded.dtype, np.int16)
        self.assertEqual(decoded[4], 0)
        for orig, rec in zip(samples, decoded):
            if orig != 0:
                rel_err = abs(int(orig) - int(rec)) / abs(int(orig))
                self.assertLess(rel_err, 0.05)

    def test_wasapi_device_enumeration_repeated_memory_safe(self):
        devs = []
        for _ in range(20):
            devs = ac.get_audio_output_devices()
        self.assertIsInstance(devs, list)
        for d in devs:
            self.assertIn("id", d)
            self.assertIn("name", d)
            self.assertIn("is_default", d)

    def test_wasapi_capture_start_stop(self):
        cap = ac.AudioLoopbackCapture(audio_mode=ac.MODE_ULAW_STEREO)
        cap.start()
        cap.set_muted(True)
        cap.set_audio_mode(ac.MODE_PCM_MONO)
        cap.stop()
        self.assertFalse(cap.running)

    def test_waveformat_extensible_packing_and_float_detection(self):
        self.assertEqual(ctypes.sizeof(ac.WAVEFORMATEX), 18)
        self.assertEqual(ctypes.sizeof(ac.WAVEFORMATEXTENSIBLE), 40)
        self.assertEqual(ac.WAVEFORMATEXTENSIBLE.Samples.offset, 18)
        self.assertEqual(ac.WAVEFORMATEXTENSIBLE.dwChannelMask.offset, 20)
        self.assertEqual(ac.WAVEFORMATEXTENSIBLE.SubFormat.offset, 24)

        ext = ac.WAVEFORMATEXTENSIBLE()
        ext.Format.wFormatTag = ac.WAVE_FORMAT_EXTENSIBLE
        ext.Format.nChannels = 2
        ext.Format.nSamplesPerSec = 48000
        ext.Format.wBitsPerSample = 32
        ext.Format.nBlockAlign = 8
        ext.Format.cbSize = 22
        ext.SubFormat = ac.KSDATAFORMAT_SUBTYPE_IEEE_FLOAT

        fmt = ac._detect_mix_format(ctypes.pointer(ext.Format))
        self.assertTrue(fmt["is_float"])
        self.assertEqual(fmt["channels"], 2)
        self.assertEqual(fmt["bits_per_sample"], 32)

        t = np.linspace(0.0, 2.0 * np.pi, 128, endpoint=False, dtype=np.float32)
        sine = (0.25 * np.sin(t)).astype(np.float32)
        expected = np.column_stack((sine, -sine)).astype(np.float32)
        decoded = ac._raw_to_stereo_float32(expected.tobytes(), 128, fmt)
        self.assertTrue(np.allclose(decoded, expected, atol=1e-6))


class TestQrAndNetwork(unittest.TestCase):
    def test_qr_matrix_generation(self):
        qr = qr_generator.QrCode.encode_text("http://192.168.0.11:8080/?pin=1234", qr_generator.QrCode.Ecc.MEDIUM)
        self.assertGreaterEqual(qr.get_size(), 21)

    def test_network_interfaces_contains_localhost_fallback(self):
        ifaces = network_utils.get_network_interfaces()
        self.assertTrue(any(i.get("is_localhost") and i.get("ip") == "127.0.0.1" for i in ifaces))


class TestStreamingServer(unittest.TestCase):
    def test_http_pin_ws_ping_and_binary_frame(self):
        srv = srv_mod.AudioStreamServer(
            host="127.0.0.1",
            port=0,
            language="ja",
            pin_enabled=True,
            pin_code="4242",
            device_name="Test Speakers",
        )
        srv.start()
        try:
            # Verify synchronous port-busy OSError when binding same port
            busy_srv = srv_mod.AudioStreamServer(host="127.0.0.1", port=srv.port)
            with self.assertRaises(OSError):
                busy_srv.start()

            async def _run_client_checks():
                base = f"http://127.0.0.1:{srv.port}"
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{base}/") as r_html:
                        self.assertEqual(r_html.status, 200)
                        body = await r_html.text()
                        self.assertIn("AudioShare", body)

                    async with session.get(f"{base}/api/info") as r_info:
                        self.assertEqual(r_info.status, 200)
                        info = await r_info.json()
                        self.assertEqual(info["version"], version.__version__)
                        self.assertTrue(info["pinRequired"])
                        self.assertEqual(info["language"], "ja")
                        self.assertEqual(info["deviceName"], "Test Speakers")

                    async with session.get(f"{base}/api/i18n") as r_i18n:
                        self.assertEqual(r_i18n.status, 200)
                        data = await r_i18n.json()
                        self.assertEqual(set(data.keys()), {"en", "ru", "uk", "es", "ja", "zh"})

                    # Wrong PIN should close WS with code 4001
                    async with session.ws_connect(f"{base}/ws?pin=0000") as bad_ws:
                        msg = await bad_ws.receive()
                        self.assertIn(msg.type, (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED))
                        self.assertEqual(bad_ws.close_code, 4001)

                    # Correct PIN connects, receives meta, exchanges ping/pong, receives 12-byte header binary frame
                    async with session.ws_connect(f"{base}/ws?pin=4242") as ws:
                        meta = await ws.receive_json()
                        self.assertEqual(meta["type"], "meta")
                        self.assertEqual(meta["language"], "ja")

                        await ws.send_str(json.dumps({"type": "ping", "t": 123.5}))
                        pong = await asyncio.wait_for(ws.receive_json(), timeout=2.0)
                        self.assertEqual(pong["type"], "pong")
                        self.assertEqual(pong["t"], 123.5)

                        payload = b"\x01\x02\x03\x04\x05\x06\x07\x08"
                        srv.broadcast_audio(payload, sample_rate=48000, channels=2, codec_id=ac.CODEC_ULAW8)
                        pkt = None
                        for _ in range(3):
                            msg = await asyncio.wait_for(ws.receive(), timeout=2.0)
                            if msg.type == aiohttp.WSMsgType.TEXT:
                                updated_meta = json.loads(msg.data)
                                self.assertEqual(updated_meta["type"], "meta")
                                self.assertEqual(updated_meta["codec"], ac.CODEC_ULAW8)
                            elif msg.type == aiohttp.WSMsgType.BINARY:
                                pkt = msg.data
                                break
                        self.assertIsNotNone(pkt)
                        self.assertEqual(len(pkt), 12 + len(payload))
                        seq, sr, ch, codec, reserved = struct.unpack("<IIBBH", pkt[:12])
                        self.assertGreaterEqual(seq, 1)
                        self.assertEqual(sr, 48000)
                        self.assertEqual(ch, 2)
                        self.assertEqual(codec, ac.CODEC_ULAW8)
                        self.assertEqual(reserved, 0)
                        self.assertEqual(pkt[12:], payload)

            asyncio.run(_run_client_checks())
        finally:
            srv.stop()


class TestDesktopGuiOffscreen(unittest.TestCase):
    def test_gui_lifecycle_all_languages_and_config_persistence(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PyQt6.QtWidgets import QApplication
        import main as app_main

        qt_app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "config.json")
            win = app_main.AudioShareApp(config_path=cfg_path)

            # Pick an available port
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", 0))
            free_port = sock.getsockname()[1]
            sock.close()

            win.port_spin.setValue(free_port)
            win.pin_checkbox.setChecked(True)
            win.pin_edit.setText("9876")

            # Cycle all 5 languages
            for idx in range(win.lang_combo.count()):
                win.lang_combo.setCurrentIndex(idx)
                qt_app.processEvents()

            # Start stream, hot-switch mode, toggle mute, stop stream
            started = win.start_stream(show_dialogs=False)
            self.assertTrue(started)
            self.assertTrue(win.is_streaming)
            self.assertIn("?pin=9876", win.current_qr_url)

            ulaw_idx = win.mode_combo.findData(ac.MODE_ULAW_STEREO)
            win.mode_combo.setCurrentIndex(ulaw_idx)
            self.assertEqual(win.capture.audio_mode, ac.MODE_ULAW_STEREO)

            win.mute_btn.setChecked(True)
            self.assertTrue(win.is_muted)
            self.assertTrue(win.capture.muted)

            win.stop_stream()
            self.assertFalse(win.is_streaming)

            win._explicit_quit = True
            win.close()

            # Reload persisted config and confirm values survived
            reloaded = cfg_mod.AppConfig(path=cfg_path)
            self.assertEqual(reloaded.get("port"), free_port)
            self.assertTrue(reloaded.get("pin_enabled"))
            self.assertEqual(reloaded.get("pin_code"), "9876")
            self.assertEqual(reloaded.get("audio_mode"), ac.MODE_ULAW_STEREO)


if __name__ == "__main__":
    unittest.main()
