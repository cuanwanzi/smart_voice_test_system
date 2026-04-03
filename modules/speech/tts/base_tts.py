# modules/speech/tts/base_tts.py
from abc import ABC, abstractmethod
from typing import Dict, Optional
from dataclasses import dataclass


@dataclass
class TTSResult:
    """TTS合成结果"""
    success: bool
    audio_data: Optional[bytes] = None
    duration: float = 0.0
    error: Optional[str] = None
    format: str = 'pcm'
    sample_rate: int = 16000


class BaseTTS(ABC):
    """TTS基类"""
    
    def __init__(self, config: Dict):
        self.config = config
        self._initialized = False
    
    @abstractmethod
    def initialize(self) -> bool:
        """初始化TTS服务"""
        pass
    
    @abstractmethod
    def synthesize(self, text: str, voice: str = None, **kwargs) -> TTSResult:
        """合成语音"""
        pass
    
    @abstractmethod
    def play(self, audio_data: bytes, **kwargs) -> bool:
        """播放语音"""
        pass
    
    @abstractmethod
    def close(self):
        """关闭TTS服务"""
        pass
    
    def is_initialized(self) -> bool:
        return self._initialized