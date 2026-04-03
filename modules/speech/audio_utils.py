import sounddevice as sd
import numpy as np
import tempfile

SR = 16000


def record_to_pcm(duration: float, filename: str = None, samplerate: int = SR) -> str:
    """Record microphone input for `duration` seconds and save as raw PCM16LE file.

    Returns the path to the saved .pcm file.
    """
    if filename is None:
        filename = tempfile.mktemp(suffix='.pcm')

    frames = sd.rec(int(duration * samplerate), samplerate=samplerate, channels=1, dtype='float32')
    sd.wait()

    int16 = (frames.flatten() * 32767).astype('<i2')
    with open(filename, 'wb') as f:
        f.write(int16.tobytes())

    return filename


def play_pcm_file(filename: str, samplerate: int = SR):
    """Play a raw PCM16LE file."""
    with open(filename, 'rb') as f:
        data = f.read()
    arr = np.frombuffer(data, dtype='<i2').astype('float32') / 32767.0
    sd.play(arr, samplerate)
    sd.wait()


def play_pcm_bytes(b: bytes, samplerate: int = SR):
    """Play raw PCM16LE from bytes."""
    arr = np.frombuffer(b, dtype='<i2').astype('float32') / 32767.0
    sd.play(arr, samplerate)
    sd.wait()
