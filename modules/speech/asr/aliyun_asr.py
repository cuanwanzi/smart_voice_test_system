# modules/speech/asr/aliyun_asr.py
import time
import threading
from typing import Dict, Optional, Callable
from dataclasses import dataclass

try:
    import nls
    NLS_AVAILABLE = True
except ImportError:
    NLS_AVAILABLE = False
    print("Warning: nls module not installed, AliyunASR will use mock mode")

from modules.speech.asr.base_asr import BaseASR, ASRResult
from config.settings import SERVICE_CONFIG, VOICE_CONFIG


class AliyunASR(BaseASR):
    """阿里云语音识别适配器"""
    
    def __init__(self, config: Dict = None):
        super().__init__(config or {})
        
        # 从全局配置获取
        asr_config = SERVICE_CONFIG.get('aliyun', {}).get('asr', {})
        self.url = asr_config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1')
        self.token = asr_config.get('token', '')
        self.appkey = asr_config.get('appkey', '')
        
        # 本地配置覆盖
        if config:
            self.url = config.get('url', self.url)
            self.token = config.get('token', self.token)
            self.appkey = config.get('appkey', self.appkey)
        
        self.current_result = ASRResult(text='', confidence=0.0)
        self._is_recognizing = False
        
        # 启用调试
        if NLS_AVAILABLE:
            nls.enableTrace(False)
    
    def initialize(self) -> bool:
        """初始化ASR服务"""
        if not NLS_AVAILABLE:
            print("AliyunASR: nls模块未安装，使用模拟模式")
            self._initialized = True
            return True
        
        if not self.appkey or not self.token:
            print("AliyunASR: appkey或token未配置，使用模拟模式")
            self._initialized = True
            return True
        
        self._initialized = True
        return True
    
    def _create_recognizer(self, thread_id: str, callbacks: Dict):
        """创建识别器实例"""
        if not NLS_AVAILABLE:
            return None
        
        return nls.NlsSpeechTranscriber(
            url=self.url,
            token=self.token,
            appkey=self.appkey,
            on_sentence_begin=callbacks.get('on_sentence_begin'),
            on_sentence_end=callbacks.get('on_sentence_end'),
            on_start=callbacks.get('on_start'),
            on_result_changed=callbacks.get('on_result_changed'),
            on_completed=callbacks.get('on_completed'),
            on_error=callbacks.get('on_error'),
            on_close=callbacks.get('on_close'),
            callback_args=[thread_id]
        )
    
    def recognize_file(self, audio_file: str, **kwargs) -> ASRResult:
        """识别音频文件"""
        if not self._initialized:
            self.initialize()
        
        # 模拟模式
        if not NLS_AVAILABLE or not self.appkey:
            import random
            return ASRResult(
                text=kwargs.get('mock_text', '测试语音'),
                confidence=random.uniform(0.7, 0.95),
                is_final=True
            )
        
        # 真实识别
        thread_id = threading.current_thread().name
        callbacks = {
            'on_sentence_begin': self._on_sentence_begin,
            'on_sentence_end': self._on_sentence_end,
            'on_result_changed': self._on_result_changed,
            'on_completed': self._on_completed,
            'on_error': self._on_error,
            'on_close': self._on_close
        }
        
        recognizer = self._create_recognizer(thread_id, callbacks)
        
        # 加载音频数据
        with open(audio_file, 'rb') as f:
            audio_data = f.read()
        
        # 启动识别会话
        recognizer.start(
            aformat="pcm",
            enable_intermediate_result=True,
            enable_punctuation_prediction=True,
            enable_inverse_text_normalization=True
        )
        
        # 分片发送音频数据
        chunk_size = VOICE_CONFIG['chunk_size']
        for i in range(0, len(audio_data), chunk_size):
            chunk = audio_data[i:i+chunk_size]
            recognizer.send_audio(bytes(chunk))
            time.sleep(0.01)
        
        # 停止识别
        recognizer.stop()
        
        return self.current_result
    
    def recognize_stream(self, audio_stream, **kwargs) -> ASRResult:
        """流式识别"""
        # 简化实现
        return self.recognize_file(audio_stream, **kwargs)
    
    def _on_sentence_begin(self, message, *args):
        """句子开始回调"""
        print(f"ASR句子开始: {message}")
    
    def _on_sentence_end(self, message, *args):
        """句子结束回调"""
        import json
        parsed = json.loads(message) if isinstance(message, str) else message
        
        if isinstance(parsed, dict) and 'payload' in parsed:
            payload = parsed['payload']
            if isinstance(payload, dict) and 'result' in payload:
                self.current_result.text = payload['result']
                self.current_result.confidence = payload.get('confidence', 0.8)
                self.current_result.is_final = True
    
    def _on_result_changed(self, message, *args):
        """中间结果回调"""
        import json
        parsed = json.loads(message) if isinstance(message, str) else message
        
        if isinstance(parsed, dict) and 'payload' in parsed:
            payload = parsed['payload']
            if isinstance(payload, dict) and 'result' in payload:
                self.current_result.text = payload['result']
                self.current_result.is_final = False
    
    def _on_start(self, message, *args):
        print(f"ASR开始: {message}")
    
    def _on_completed(self, message, *args):
        print(f"ASR完成: {message}")
    
    def _on_error(self, message, *args):
        print(f"ASR错误: {message}")
    
    def _on_close(self, *args):
        print("ASR连接关闭")
    
    def close(self):
        """关闭ASR服务"""
        self._initialized = False