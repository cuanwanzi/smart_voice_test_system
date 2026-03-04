import sys
import os
# ensure project root is in sys.path so modules package can be imported
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if root not in sys.path:
    sys.path.insert(0, root)

import threading
import tempfile
import os
import tkinter as tk
from tkinter import scrolledtext, messagebox

from modules.speech.asr.aliyun_asr import AliyunASR
from modules.speech.tts.aliyun_tts import AliyunTTS
from tests.test_speech.audio_utils import record_to_pcm, play_pcm_bytes, play_pcm_file


ASR_CONFIG = {}
TTS_CONFIG = {}


class SpeechTestApp:
    def __init__(self, root):
        self.root = root
        root.title('Speech Test UI')

        # ASR/TTS instances
        self.asr = AliyunASR(ASR_CONFIG)
        self.tts = AliyunTTS(TTS_CONFIG)

        # Transcript display
        tk.Label(root, text='Transcript / Logs:').pack(anchor='w')
        self.log_box = scrolledtext.ScrolledText(root, height=10)
        self.log_box.pack(fill='both', expand=True)

        # Controls frame
        frame = tk.Frame(root)
        frame.pack(fill='x')

        self.record_btn = tk.Button(frame, text='Record (5s) -> ASR', command=self._on_record)
        self.record_btn.pack(side='left', padx=4, pady=6)

        self.speak_transcript_btn = tk.Button(frame, text='Speak Transcript', command=self._on_speak_transcript)
        self.speak_transcript_btn.pack(side='left', padx=4)

        # Text-to-speech area
        tk.Label(root, text='Text to speak:').pack(anchor='w')
        self.text_entry = tk.Text(root, height=4)
        self.text_entry.pack(fill='x')

        tts_frame = tk.Frame(root)
        tts_frame.pack(fill='x')
        self.speak_text_btn = tk.Button(tts_frame, text='Speak Text', command=self._on_speak_text)
        self.speak_text_btn.pack(side='left', padx=4, pady=6)

        # internal
        self.last_transcript = ''

    def log(self, *args):
        text = ' '.join(map(str, args)) + '\n'
        self.log_box.insert(tk.END, text)
        self.log_box.see(tk.END)

    def _on_record(self):
        t = threading.Thread(target=self._record_and_recognize, args=(5,))
        t.daemon = True
        t.start()

    def _record_and_recognize(self, duration):
        try:
            self.record_btn.config(state='disabled')
            self.log('Recording for', duration, 'seconds...')
            pcm_path = record_to_pcm(duration)
            self.log('Saved PCM to', pcm_path)

            # Call ASR
            self.log('Starting ASR...')

            def asr_callback(msg):
                if isinstance(msg, dict) and msg.get('type') in ('intermediate', 'sentence_end'):
                    result = msg.get('result')
                    if result:
                        self.last_transcript = result.text
                        self.log('ASR update:', result.text)

            result = self.asr.recognize_file(pcm_path, callback=asr_callback)
            if result and result.text:
                self.last_transcript = result.text
                self.log('ASR final:', result.text)
            else:
                self.log('ASR returned no text')

            # Play recorded audio for verification
            try:
                self.log('Playback recorded audio...')
                play_pcm_file(pcm_path)
            except Exception as e:
                self.log('Playback failed:', e)

        except Exception as e:
            self.log('Error during record/ASR:', e)
        finally:
            try:
                os.remove(pcm_path)
            except Exception:
                pass
            self.record_btn.config(state='normal')

    def _on_speak_text(self):
        text = self.text_entry.get('1.0', tk.END).strip()
        if not text:
            messagebox.showinfo('Info', 'Please enter text to speak.')
            return
        t = threading.Thread(target=self._synthesize_and_play, args=(text,))
        t.daemon = True
        t.start()

    def _on_speak_transcript(self):
        if not self.last_transcript:
            messagebox.showinfo('Info', 'No transcript available. Record first.')
            return
        t = threading.Thread(target=self._synthesize_and_play, args=(self.last_transcript,))
        t.daemon = True
        t.start()

    def _synthesize_and_play(self, text):
        try:
            self.log('Synthesizing text...')
            audio_bytes = self.tts.synthesize(text)
            if audio_bytes:
                self.log('Synthesis finished, playing audio...')
                try:
                    play_pcm_bytes(audio_bytes)
                except Exception as e:
                    self.log('Play failed:', e)
            else:
                self.log('No audio returned from synthesize')
        except Exception as e:
            self.log('Error during TTS:', e)


if __name__ == '__main__':
    root = tk.Tk()
    app = SpeechTestApp(root)
    root.mainloop()
