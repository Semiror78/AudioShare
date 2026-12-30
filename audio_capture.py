"""
Windows WASAPI Loopback Audio Capture Engine.
Captures digital audio directly from any Windows output endpoint with low latency,
correct COM memory cleanup, multichannel downmix, and zero-latency codec modes.
"""
import ctypes
from ctypes import (
    POINTER,
    Structure,
    byref,
    c_int,
    c_int32,
    c_longlong,
    c_uint32,
    c_uint64,
    c_void_p,
)
from ctypes.wintypes import BYTE, DWORD, LPWSTR, WORD
import threading
import time
from typing import Callable, Dict, List, Optional

import comtypes
import comtypes.client
from comtypes import COMMETHOD, COMError, GUID, HRESULT, IUnknown
import numpy as np

# Disable comtypes disk codegen cache (critical when running inside frozen PyInstaller .exe)
comtypes.client.gen_dir = None

# Core Audio COM GUIDs
CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_IAudioClient = GUID("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")

KSDATAFORMAT_SUBTYPE_PCM = GUID("{00000001-0000-0010-8000-00AA00389B71}")
KSDATAFORMAT_SUBTYPE_IEEE_FLOAT = GUID("{00000003-0000-0010-8000-00AA00389B71}")

WAVE_FORMAT_PCM = 0x0001
WAVE_FORMAT_IEEE_FLOAT = 0x0003
WAVE_FORMAT_EXTENSIBLE = 0xFFFE

AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_BUFFERFLAGS_SILENT = 0x00000002
AUDCLNT_E_DEVICE_INVALIDATED = 0x88890004
CLSCTX_ALL = 23
VT_LPWSTR = 31

# Audio streaming modes & codec IDs
MODE_PCM_STEREO = "pcm_stereo"
MODE_ULAW_STEREO = "ulaw_stereo"
MODE_PCM_MONO = "pcm_mono"

CODEC_PCM16 = 0
CODEC_ULAW8 = 1

MODE_PARAMS = {
    MODE_PCM_STEREO: (CODEC_PCM16, 2),
    MODE_ULAW_STEREO: (CODEC_ULAW8, 2),
    MODE_PCM_MONO: (CODEC_PCM16, 1),
}

_ole32 = ctypes.windll.ole32
_kernel32 = ctypes.windll.kernel32
_winmm = ctypes.windll.winmm


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", DWORD)]


PKEY_Device_FriendlyName = PROPERTYKEY(GUID("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)


class PROPVARIANT(Structure):
    # Ensure 24-byte layout on 64-bit Windows (8-byte header + 16-byte union)
    _fields_ = [
        ("vt", WORD),
        ("wReserved1", WORD),
        ("wReserved2", WORD),
        ("wReserved3", WORD),
        ("pwszVal", LPWSTR),
        ("padding", c_uint64),
    ]


class IPropertyStore(IUnknown):
    _iid_ = GUID("{886d8eeb-8cf2-4446-8d02-cdba1dbdcf99}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(DWORD), "cProps")),
        COMMETHOD([], HRESULT, "GetAt", (["in"], DWORD, "iProp"), (["out"], POINTER(PROPERTYKEY), "pkey")),
        COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY), "key"), (["out"], POINTER(PROPVARIANT), "pv")),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "Activate",
            (["in"], POINTER(GUID), "iid"),
            (["in"], DWORD, "dwClsCtx"),
            (["in"], c_void_p, "pActivationParams"),
            (["out"], POINTER(POINTER(IUnknown)), "ppInterface"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "OpenPropertyStore",
            (["in"], DWORD, "stgmAccess"),
            (["out"], POINTER(POINTER(IPropertyStore)), "ppProperties"),
        ),
        COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR), "ppstrId")),
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD), "pdwState")),
    ]


class IMMDeviceCollection(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint32), "pcDevices")),
        COMMETHOD([], HRESULT, "Item", (["in"], c_uint32, "nDevice"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
    ]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = IID_IMMDeviceEnumerator
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "EnumAudioEndpoints",
            (["in"], c_int, "dataFlow"),
            (["in"], DWORD, "dwStateMask"),
            (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetDefaultAudioEndpoint",
            (["in"], c_int, "dataFlow"),
            (["in"], c_int, "role"),
            (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetDevice",
            (["in"], LPWSTR, "pwstrId"),
            (["out"], POINTER(POINTER(IMMDevice)), "ppDevice"),
        ),
    ]


class WAVEFORMATEX(Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", WORD),
        ("nChannels", WORD),
        ("nSamplesPerSec", DWORD),
        ("nAvgBytesPerSec", DWORD),
        ("nBlockAlign", WORD),
        ("wBitsPerSample", WORD),
        ("cbSize", WORD),
    ]


class WAVEFORMATEXTENSIBLE(Structure):
    _pack_ = 1
    _fields_ = [
        ("Format", WAVEFORMATEX),
        ("Samples", WORD),
        ("dwChannelMask", DWORD),
        ("SubFormat", GUID),
    ]


class IAudioCaptureClient(IUnknown):
    _iid_ = IID_IAudioCaptureClient
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "GetBuffer",
            (["out"], POINTER(POINTER(BYTE)), "ppData"),
            (["out"], POINTER(c_uint32), "pNumFramesToRead"),
            (["out"], POINTER(DWORD), "pdwFlags"),
            (["out"], POINTER(c_uint64), "pu64DevicePosition"),
            (["out"], POINTER(c_uint64), "pu64QPCPosition"),
        ),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "NumFramesRead")),
        COMMETHOD([], HRESULT, "GetNextPacketSize", (["out"], POINTER(c_uint32), "pNumFramesInNextPacket")),
    ]


class IAudioClient(IUnknown):
    _iid_ = IID_IAudioClient
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "Initialize",
            (["in"], c_int, "ShareMode"),
            (["in"], DWORD, "StreamFlags"),
            (["in"], c_longlong, "hnsBufferDuration"),
            (["in"], c_longlong, "hnsPeriodicity"),
            (["in"], POINTER(WAVEFORMATEX), "pFormat"),
            (["in"], POINTER(GUID), "AudioSessionGuid"),
        ),
        COMMETHOD([], HRESULT, "GetBufferSize", (["out"], POINTER(c_uint32), "pNumBufferFrames")),
        COMMETHOD([], HRESULT, "GetStreamLatency", (["out"], POINTER(c_longlong), "phnsLatency")),
        COMMETHOD([], HRESULT, "GetCurrentPadding", (["out"], POINTER(c_uint32), "pNumPaddingFrames")),
        COMMETHOD(
            [],
            HRESULT,
            "IsFormatSupported",
            (["in"], c_int, "ShareMode"),
            (["in"], POINTER(WAVEFORMATEX), "pFormat"),
            (["out"], POINTER(POINTER(WAVEFORMATEX)), "ppClosestMatch"),
        ),
        COMMETHOD([], HRESULT, "GetMixFormat", (["out"], POINTER(POINTER(WAVEFORMATEX)), "ppDeviceFormat")),
        COMMETHOD(
            [],
            HRESULT,
            "GetDevicePeriod",
            (["out"], POINTER(c_longlong), "phnsDefaultDevicePeriod"),
            (["out"], POINTER(c_longlong), "phnsMinimumDevicePeriod"),
        ),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        COMMETHOD([], HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], c_void_p, "eventHandle")),
        COMMETHOD([], HRESULT, "GetService", (["in"], POINTER(GUID), "riid"), (["out"], POINTER(POINTER(IUnknown)), "ppv")),
    ]


# ---- Precomputed ITU-T G.711 µ-law LUTs (zero algorithmic latency) ----

def _build_ulaw_luts():
    # Encode LUT: 65536 uint8 values indexed by int16.view(np.uint16)
    u16 = np.arange(65536, dtype=np.uint16)
    s16 = u16.view(np.int16).astype(np.int32)
    sign = np.where(s16 < 0, 0x80, 0)
    mag = np.abs(s16)
    mag = np.minimum(mag, 32635) + 0x84

    # Find highest bit position -> exponent in [0..7]
    exp = np.zeros(65536, dtype=np.int32)
    for bit_exp in range(7, 0, -1):
        threshold = 1 << (bit_exp + 7)
        exp = np.where((exp == 0) & (mag >= threshold), bit_exp, exp)

    mant = (mag >> (exp + 3)) & 0x0F
    encode_lut = (~(sign | (exp << 4) | mant) & 0xFF).astype(np.uint8)

    # Decode LUT: 256 int16 values
    u8 = np.arange(256, dtype=np.int32)
    inv = (~u8) & 0xFF
    dec_sign = inv & 0x80
    dec_exp = (inv >> 4) & 0x07
    dec_mant = inv & 0x0F
    dec_mag = (((dec_mant << 3) + 0x84) << dec_exp) - 0x84
    decode_lut = np.where(dec_sign != 0, -dec_mag, dec_mag).astype(np.int16)
    return encode_lut, decode_lut


_ULAW_ENCODE_LUT, _ULAW_DECODE_LUT = _build_ulaw_luts()


def encode_ulaw(int16_array: np.ndarray) -> bytes:
    """Encode an int16 NumPy array into 8-bit ITU-T G.711 µ-law bytes."""
    arr = np.asarray(int16_array, dtype=np.int16)
    return _ULAW_ENCODE_LUT[arr.view(np.uint16)].tobytes()


def decode_ulaw(ulaw_bytes: bytes) -> np.ndarray:
    """Decode 8-bit µ-law bytes back into an int16 NumPy array."""
    if not ulaw_bytes:
        return np.zeros(0, dtype=np.int16)
    u8 = np.frombuffer(ulaw_bytes, dtype=np.uint8)
    return _ULAW_DECODE_LUT[u8]


def _release_com_wstr(ptr_val: Optional[int]) -> None:
    if ptr_val:
        _ole32.CoTaskMemFree(c_void_p(ptr_val))


def get_audio_output_devices() -> List[Dict[str, object]]:
    """Return all active Windows audio output (render) endpoints."""
    comtypes.CoInitialize()
    devices: List[Dict[str, object]] = []
    try:
        enumerator = comtypes.client.CreateObject(CLSID_MMDeviceEnumerator, interface=IMMDeviceEnumerator)

        default_id: Optional[str] = None
        try:
            default_dev = enumerator.GetDefaultAudioEndpoint(0, 1)  # eRender, eMultimedia
            default_id = str(default_dev.GetId())
        except Exception:
            pass

        collection = enumerator.EnumAudioEndpoints(0, 1)  # eRender, DEVICE_STATE_ACTIVE
        count = collection.GetCount()
        for i in range(count):
            dev = collection.Item(i)
            dev_id = str(dev.GetId())
            name = f"Audio Device {i + 1}"
            try:
                props = dev.OpenPropertyStore(0)
                pv = props.GetValue(PKEY_Device_FriendlyName)
                try:
                    if pv.vt == VT_LPWSTR and pv.pwszVal:
                        name = str(pv.pwszVal)
                finally:
                    _ole32.PropVariantClear(byref(pv))
            except Exception:
                pass

            devices.append({
                "id": dev_id,
                "name": name,
                "is_default": (dev_id == default_id),
            })
    finally:
        comtypes.CoUninitialize()
    return devices


def _detect_mix_format(pwfx) -> Dict[str, object]:
    """Inspect WAVEFORMATEX / WAVEFORMATEXTENSIBLE pointer and return normalized format info."""
    wfx = pwfx.contents
    is_float = False
    if wfx.wFormatTag == WAVE_FORMAT_IEEE_FLOAT:
        is_float = True
    elif wfx.wFormatTag == WAVE_FORMAT_EXTENSIBLE:
        ext = ctypes.cast(pwfx, POINTER(WAVEFORMATEXTENSIBLE)).contents
        is_float = (ext.SubFormat == KSDATAFORMAT_SUBTYPE_IEEE_FLOAT)
    elif wfx.wFormatTag == WAVE_FORMAT_PCM:
        is_float = False

    return {
        "channels": int(wfx.nChannels),
        "sample_rate": int(wfx.nSamplesPerSec),
        "bits_per_sample": int(wfx.wBitsPerSample),
        "block_align": int(wfx.nBlockAlign),
        "is_float": is_float,
    }


def _raw_to_stereo_float32(raw: bytes, num_frames: int, fmt: Dict[str, object]) -> np.ndarray:
    """Convert raw WASAPI buffer bytes to normalized stereo float32 shape (num_frames, 2)."""
    dev_ch = fmt["channels"]
    bits = fmt["bits_per_sample"]
    is_float = fmt["is_float"]

    if is_float and bits == 32:
        arr = np.frombuffer(raw, dtype=np.float32).reshape(num_frames, dev_ch)
    elif (not is_float) and bits == 16:
        arr = np.frombuffer(raw, dtype=np.int16).reshape(num_frames, dev_ch).astype(np.float32) / 32768.0
    elif (not is_float) and bits == 32:
        arr = np.frombuffer(raw, dtype=np.int32).reshape(num_frames, dev_ch).astype(np.float32) / 2147483648.0
    elif (not is_float) and bits == 24:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(num_frames * dev_ch, 3)
        vals = (
            b[:, 0].astype(np.int32)
            | (b[:, 1].astype(np.int32) << 8)
            | (b[:, 2].astype(np.int32) << 16)
        )
        vals = (vals ^ 0x800000) - 0x800000
        arr = (vals.astype(np.float32) / 8388608.0).reshape(num_frames, dev_ch)
    else:
        return np.zeros((num_frames, 2), dtype=np.float32)

    if dev_ch == 1:
        return np.repeat(arr, 2, axis=1)
    if dev_ch == 2:
        return arr

    # Multichannel (e.g. 5.1 / 7.1) downmix to stereo
    left = arr[:, 0].copy()
    right = arr[:, 1].copy()
    if dev_ch >= 3:
        center = arr[:, 2] * 0.7071
        left += center
        right += center
    if dev_ch >= 6:
        left += arr[:, 4] * 0.5
        right += arr[:, 5] * 0.5
    if dev_ch >= 8:
        left += arr[:, 6] * 0.5
        right += arr[:, 7] * 0.5

    stereo = np.column_stack((left, right))
    return np.clip(stereo, -1.0, 1.0)


class AudioLoopbackCapture:
    """
    Low-latency WASAPI loopback capture worker with live device switching,
    stereo peak metering, and selectable codec mode.
    """

    def __init__(
        self,
        device_id: Optional[str] = None,
        audio_mode: str = MODE_PCM_STEREO,
        on_audio_chunk: Optional[Callable[[bytes, int, int, int], None]] = None,
        on_level_update: Optional[Callable[[float, float], None]] = None,
        on_error: Optional[Callable[[int, str], None]] = None,
    ):
        self.device_id = device_id
        self.audio_mode = audio_mode if audio_mode in MODE_PARAMS else MODE_PCM_STEREO
        self.on_audio_chunk = on_audio_chunk
        self.on_level_update = on_level_update
        self.on_error = on_error

        self.running = False
        self.muted = False
        self.thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.sample_rate = 48000
        self.channels = MODE_PARAMS[self.audio_mode][1]
        self.codec_id = MODE_PARAMS[self.audio_mode][0]

    def set_muted(self, muted: bool) -> None:
        self.muted = bool(muted)

    def set_audio_mode(self, audio_mode: str) -> None:
        if audio_mode in MODE_PARAMS:
            self.audio_mode = audio_mode
            self.codec_id, self.channels = MODE_PARAMS[audio_mode]

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            self.running = True
            self.thread = threading.Thread(target=self._capture_worker, daemon=True)
            self.thread.start()

    def stop(self) -> None:
        with self._lock:
            self.running = False
            t = self.thread
            self.thread = None
        if t and t.is_alive():
            t.join(timeout=1.5)

    def switch_device(self, device_id: Optional[str]) -> None:
        """Hot-switch capture to a different audio device without touching the server."""
        was_running = self.running
        if was_running:
            self.stop()
        self.device_id = device_id
        if was_running:
            self.start()

    def _encode_payload(self, stereo_float: np.ndarray) -> tuple[bytes, int, int]:
        mode = self.audio_mode
        codec_id, out_channels = MODE_PARAMS.get(mode, (CODEC_PCM16, 2))
        num_frames = stereo_float.shape[0]

        if self.muted:
            if codec_id == CODEC_ULAW8:
                return b"\xff" * (num_frames * out_channels), out_channels, codec_id
            return b"\x00" * (num_frames * out_channels * 2), out_channels, codec_id

        if mode == MODE_PCM_MONO:
            mono = np.clip((stereo_float[:, 0] + stereo_float[:, 1]) * 0.5, -1.0, 1.0)
            pcm16 = np.ascontiguousarray((mono * 32767.0).astype(np.int16))
            return pcm16.tobytes(), 1, CODEC_PCM16

        pcm16_stereo = np.ascontiguousarray((np.clip(stereo_float, -1.0, 1.0) * 32767.0).astype(np.int16))
        if mode == MODE_ULAW_STEREO:
            return encode_ulaw(pcm16_stereo), 2, CODEC_ULAW8

        return pcm16_stereo.tobytes(), 2, CODEC_PCM16

    def _capture_worker(self) -> None:
        comtypes.CoInitialize()
        client = None
        pwfx = None
        timer_handle = None
        used_time_period = False

        try:
            # Boost capture thread priority to prevent audio stutter under load
            try:
                _kernel32.SetThreadPriority(_kernel32.GetCurrentThread(), 2)  # THREAD_PRIORITY_HIGHEST
            except Exception:
                pass

            # High-resolution 2ms waitable timer (Windows 10 1803+)
            try:
                timer_handle = _kernel32.CreateWaitableTimerExW(None, None, 0x00000002, 0x1F0003)
            except Exception:
                timer_handle = None
            if not timer_handle:
                try:
                    _winmm.timeBeginPeriod(1)
                    used_time_period = True
                except Exception:
                    pass

            enumerator = comtypes.client.CreateObject(CLSID_MMDeviceEnumerator, interface=IMMDeviceEnumerator)
            if self.device_id:
                try:
                    device = enumerator.GetDevice(self.device_id)
                except Exception:
                    device = enumerator.GetDefaultAudioEndpoint(0, 1)
            else:
                device = enumerator.GetDefaultAudioEndpoint(0, 1)

            client = device.Activate(IID_IAudioClient, CLSCTX_ALL, None).QueryInterface(IAudioClient)
            pwfx = client.GetMixFormat()
            fmt = _detect_mix_format(pwfx)
            self.sample_rate = fmt["sample_rate"]
            block_align = fmt["block_align"]

            # Initialize WASAPI loopback with 20ms buffer (fallback to 50ms if rejected)
            try:
                client.Initialize(0, AUDCLNT_STREAMFLAGS_LOOPBACK, 200000, 0, pwfx, None)
            except COMError:
                client.Initialize(0, AUDCLNT_STREAMFLAGS_LOOPBACK, 500000, 0, pwfx, None)

            _ole32.CoTaskMemFree(pwfx)
            pwfx = None

            capture = client.GetService(IID_IAudioCaptureClient).QueryInterface(IAudioCaptureClient)
            client.Start()

            last_vu_time = 0.0
            last_packet_time = time.perf_counter()
            due_time = c_longlong(-20000)  # 2.0 ms relative wait

            while self.running:
                packet_size = capture.GetNextPacketSize()
                if packet_size == 0:
                    now_perf = time.perf_counter()
                    if self.on_level_update and (now_perf - last_packet_time > 0.045) and (now_perf - last_vu_time > 0.033):
                        last_vu_time = now_perf
                        self.on_level_update(0.0, 0.0)
                    if timer_handle:
                        _kernel32.SetWaitableTimer(timer_handle, byref(due_time), 0, None, None, False)
                        _kernel32.WaitForSingleObject(timer_handle, 20)
                    else:
                        time.sleep(0.002)
                    continue

                # Drain all queued WASAPI packets immediately for minimal latency
                while self.running:
                    packet_size = capture.GetNextPacketSize()
                    if packet_size == 0:
                        break

                    p_data, num_frames, flags, _dev_pos, _qpc_pos = capture.GetBuffer()
                    try:
                        if num_frames > 0:
                            last_packet_time = time.perf_counter()
                            if flags & AUDCLNT_BUFFERFLAGS_SILENT:
                                stereo_float = np.zeros((num_frames, 2), dtype=np.float32)
                                peak_l = 0.0
                                peak_r = 0.0
                            else:
                                raw = ctypes.string_at(p_data, num_frames * block_align)
                                stereo_float = _raw_to_stereo_float32(raw, num_frames, fmt)
                                peak_l = float(np.max(np.abs(stereo_float[:, 0])))
                                peak_r = float(np.max(np.abs(stereo_float[:, 1])))

                            payload, out_ch, codec_id = self._encode_payload(stereo_float)
                            if self.on_audio_chunk and payload:
                                self.on_audio_chunk(payload, self.sample_rate, out_ch, codec_id)

                            now_perf = time.perf_counter()
                            if self.on_level_update and (now_perf - last_vu_time > 0.033):
                                last_vu_time = now_perf
                                self.on_level_update(peak_l, peak_r)
                    finally:
                        capture.ReleaseBuffer(num_frames)

        except COMError as ce:
            if self.running and self.on_error:
                self.on_error(int(ce.hresult & 0xFFFFFFFF), str(ce))
        except Exception as e:
            if self.running and self.on_error:
                self.on_error(-1, str(e))
        finally:
            if pwfx is not None:
                try:
                    _ole32.CoTaskMemFree(pwfx)
                except Exception:
                    pass
            if client is not None:
                try:
                    client.Stop()
                except Exception:
                    pass
            if timer_handle:
                try:
                    _kernel32.CloseHandle(timer_handle)
                except Exception:
                    pass
            if used_time_period:
                try:
                    _winmm.timeEndPeriod(1)
                except Exception:
                    pass
            comtypes.CoUninitialize()


if __name__ == "__main__":
    devs = get_audio_output_devices()
    print("Active output devices:", len(devs))
    for d in devs:
        print(f" - {d['name']} (Default: {d['is_default']})")

    chunks = 0
    def _on_chunk(data, sr, ch, codec):
        global chunks
        chunks += 1

    cap = AudioLoopbackCapture(on_audio_chunk=_on_chunk)
    cap.start()
    time.sleep(1.0)
    cap.stop()
    print(f"Captured {chunks} chunks cleanly at {cap.sample_rate} Hz.")
