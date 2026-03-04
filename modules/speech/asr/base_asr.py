"""ASR base class."""

class BaseASR:
    def transcribe(self, audio):
        raise NotImplementedError
