# modules/speech/asr/base_asr.py
from abc import ABC, abstractmethod
from typing import Dict, Optional, Any
from dataclasses import dataclass


@dataclass
class ASRResult:
    """ASR识别结果"""
    text: str
    confidence: float
    is_final: bool = False
    word_timestamps: Optional[list] = None
    raw_result: Optional[Dict] = None


class BaseASR(ABC):
    """ASR基类"""
    
    def __init__(self, config: Dict):
        self.config = config
        self._initialized = False
    
    @abstractmethod
    def initialize(self) -> bool:
        """初始化ASR服务"""
        pass
    
    @abstractmethod
    def recognize_file(self, audio_file: str, **kwargs) -> ASRResult:
        """识别音频文件"""
        pass
    
    @abstractmethod
    def recognize_stream(self, audio_stream, **kwargs) -> ASRResult:
        """流式识别"""
        pass
    
    @abstractmethod
    def close(self):
        """关闭ASR服务"""
        pass
    
    def is_initialized(self) -> bool:
        return self._initialized