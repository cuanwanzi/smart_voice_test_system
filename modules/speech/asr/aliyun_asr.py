import time
import threading
import nls
from typing import Callable, Optional
from dataclasses import dataclass


@dataclass
class ASRResult:
    """ASR识别结果"""
    text: str
    confidence: float
    sentence_begin: Optional[dict] = None
    sentence_end: Optional[dict] = None
    is_final: bool = False

class AliyunASR():
    """阿里云语音识别封装类"""
    
    def __init__(self, config: dict):
        """
        初始化阿里云ASR
        :param config: 配置信息，包含url, token, appkey
        """
        self.url = config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1')
        self.token = config.get('token', '73c9897614b04804bf01937a15320c27')
        self.appkey = config.get('appkey', 'WsUnkzoBhXeeA8ZZ')
        
        # 识别结果回调
        self.on_result_callback: Optional[Callable] = None
        self.on_error_callback: Optional[Callable] = None
        
        # 当前识别结果
        self.current_result = ASRResult(text='', confidence=0.0)
        self._recognition_thread = None
        self._is_recognizing = False
        
        # 启用调试
        nls.enableTrace(False)
    
    def _create_recognizer(self, thread_id: str):
        """创建识别器实例"""
        return nls.NlsSpeechTranscriber(
            url=self.url,
            token=self.token,
            appkey=self.appkey,
            on_sentence_begin=self._on_sentence_begin,
            on_sentence_end=self._on_sentence_end,
            on_start=self._on_start,
            on_result_changed=self._on_result_changed,
            on_completed=self._on_completed,
            on_error=self._on_error,
            on_close=self._on_close,
            callback_args=[thread_id]
        )
    
    def recognize_file(self, audio_file: str, callback: Optional[Callable] = None) -> ASRResult:
        """
        识别音频文件
        :param audio_file: 音频文件路径
        :param callback: 实时结果回调
        :return: 识别结果
        """
        self.on_result_callback = callback
        
        # 创建识别线程
        self._recognition_thread = threading.Thread(
            target=self._recognize_file_thread,
            args=(audio_file,)
        )
        self._is_recognizing = True
        self._recognition_thread.start()
        self._recognition_thread.join()
        
        return self.current_result
    
    def _recognize_file_thread(self, audio_file: str):
        """识别线程"""
        thread_id = threading.current_thread().name
        
        # 加载音频数据
        with open(audio_file, 'rb') as f:
            audio_data = f.read()
        
        # 创建识别器
        recognizer = self._create_recognizer(thread_id)
        
        # 启动识别会话
        recognizer.start(
            aformat="pcm",
            enable_intermediate_result=True,
            enable_punctuation_prediction=True,
            enable_inverse_text_normalization=True
        )
        
        # 分片发送音频数据
        chunk_size = 640
        for i in range(0, len(audio_data), chunk_size):
            chunk = audio_data[i:i+chunk_size]
            recognizer.send_audio(bytes(chunk))
            time.sleep(0.01)
        
        # 停止识别
        recognizer.stop()
        self._is_recognizing = False
    
    def recognize_stream(self, audio_stream, callback: Callable):
        """
        流式识别
        :param audio_stream: 音频数据流
        :param callback: 结果回调
        """
        self.on_result_callback = callback
        # 流式识别实现...
    
    def _on_sentence_begin(self, message, *args):
        """句子开始回调"""
        print(f"句子开始: {message}")
        if self.on_result_callback:
            self.on_result_callback({
                'type': 'sentence_begin',
                'data': message
            })
    
    def _on_sentence_end(self, message, *args):
        """句子结束回调"""
        print(f"句子结束: {message}")
        parsed = message
        if isinstance(message, str):
            try:
                import json
                parsed = json.loads(message)
            except Exception:
                parsed = message

        if isinstance(parsed, dict) and 'payload' in parsed and isinstance(parsed['payload'], dict) and 'result' in parsed['payload']:
            self.current_result.text = parsed['payload']['result']
            self.current_result.sentence_end = parsed
            self.current_result.is_final = True

        if self.on_result_callback:
            self.on_result_callback({
                'type': 'sentence_end',
                'data': parsed,
                'result': self.current_result
            })
    
    def _on_start(self, message, *args):
        """识别开始回调"""
        print(f"识别开始: {message}")
        if self.on_result_callback:
            self.on_result_callback({
                'type': 'start',
                'data': message
            })
    
    def _on_result_changed(self, message, *args):
        """中间结果回调"""
        print(f"中间结果: {message}")
        parsed = message
        if isinstance(message, str):
            try:
                import json
                parsed = json.loads(message)
            except Exception:
                parsed = message

        if isinstance(parsed, dict) and 'payload' in parsed and isinstance(parsed['payload'], dict) and 'result' in parsed['payload']:
            self.current_result.text = parsed['payload']['result']
            self.current_result.is_final = False

        if self.on_result_callback:
            self.on_result_callback({
                'type': 'intermediate',
                'data': parsed,
                'result': self.current_result
            })
    
    def _on_completed(self, message, *args):
        """识别完成回调"""
        print(f"识别完成: {message}")
        self._is_recognizing = False
        if self.on_result_callback:
            self.on_result_callback({
                'type': 'completed',
                'data': message
            })
    
    def _on_error(self, message, *args):
        """错误回调"""
        print(f"识别错误: {message}")
        self._is_recognizing = False
        if self.on_error_callback:
            self.on_error_callback(message)
        elif self.on_result_callback:
            self.on_result_callback({
                'type': 'error',
                'error': message
            })
    
    def _on_close(self, *args):
        """连接关闭回调"""
        print("连接关闭")
        self._is_recognizing = False