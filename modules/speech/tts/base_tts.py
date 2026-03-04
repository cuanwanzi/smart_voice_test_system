"""TTS base class."""

class BaseTTS:
    def synthesize(self, text):
        raise NotImplementedError
