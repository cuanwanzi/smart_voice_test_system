import time
import threading
import nls
from pathlib import Path
from typing import Callable, Optional

class AliyunTTS():
    """阿里云语音合成封装类"""
    
    def __init__(self, config: dict):
        """
        初始化阿里云TTS
        :param config: 配置信息，包含url, token, appkey
        """
        self.url = config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1')
        self.token = config.get('token', '73c9897614b04804bf01937a15320c27')
        self.appkey = config.get('appkey', 'dARdaEToXpSjRMLW')
        self.default_voice = config.get('default_voice', 'ailun')
        
        # 回调函数
        self.on_data_callback: Optional[Callable] = None
        self.on_complete_callback: Optional[Callable] = None
        self.on_error_callback: Optional[Callable] = None
        
        # 合成状态
        self._synthesizing = False
        self._synthesis_thread = None
        self._audio_data = bytearray()
        
        nls.enableTrace(False)
    
    def _create_synthesizer(self, thread_id: str, output_file=None):
        """创建合成器实例"""
        # 如果指定了输出文件，打开文件句柄
        if output_file:
            self._output_file = open(output_file, 'wb')
        
        return nls.NlsSpeechSynthesizer(
            url=self.url,
            token=self.token,
            appkey=self.appkey,
            on_metainfo=self._on_metainfo,
            on_data=self._on_data,
            on_completed=self._on_completed,
            on_error=self._on_error,
            on_close=self._on_close,
            callback_args=[thread_id]
        )
    
    def synthesize(self, text: str, voice: str = None, output_file: str = None) -> bytes:
        """
        文本合成语音
        :param text: 要合成的文本
        :param voice: 音色
        :param output_file: 输出文件路径
        :return: 音频数据
        """
        voice = voice or self.default_voice
        self._audio_data = bytearray()
        
        # 创建合成线程
        self._synthesis_thread = threading.Thread(
            target=self._synthesize_thread,
            args=(text, voice, output_file)
        )
        self._synthesizing = True
        self._synthesis_thread.start()
        self._synthesis_thread.join()
        
        return bytes(self._audio_data)
    
    def _synthesize_thread(self, text: str, voice: str, output_file: str = None):
        """合成线程"""
        thread_id = threading.current_thread().name
        
        # 创建合成器
        synthesizer = self._create_synthesizer(thread_id, output_file)
        
        print(f"线程 {thread_id}: 开始合成")
        result = synthesizer.start(text, voice=voice)
        print(f"线程 {thread_id}: 合成完成，结果: {result}")
        
        # 关闭输出文件
        if hasattr(self, '_output_file'):
            self._output_file.close()
        
        self._synthesizing = False
    
    def synthesize_async(self, text: str, voice: str = None, 
                         on_data: Callable = None, 
                         on_complete: Callable = None):
        """
        异步合成
        :param text: 合成文本
        :param voice: 音色
        :param on_data: 数据回调
        :param on_complete: 完成回调
        """
        self.on_data_callback = on_data
        self.on_complete_callback = on_complete
        
        voice = voice or self.default_voice
        self._synthesis_thread = threading.Thread(
            target=self._synthesize_async_thread,
            args=(text, voice)
        )
        self._synthesizing = True
        self._synthesis_thread.start()
    
    def _synthesize_async_thread(self, text: str, voice: str):
        """异步合成线程"""
        thread_id = threading.current_thread().name
        synthesizer = self._create_synthesizer(thread_id)
        synthesizer.start(text, voice=voice)
    
    def _on_metainfo(self, message, *args):
        """元信息回调"""
        print(f"元信息: {message}")
        if self.on_data_callback:
            self.on_data_callback({
                'type': 'metainfo',
                'data': message
            })
    
    def _on_data(self, data, *args):
        """音频数据回调"""
        print(f"收到音频数据，大小: {len(data)}")
        self._audio_data.extend(data)
        
        # 如果指定了输出文件，写入数据
        if hasattr(self, '_output_file'):
            self._output_file.write(data)
        
        if self.on_data_callback:
            self.on_data_callback({
                'type': 'audio',
                'data': data
            })
    
    def _on_completed(self, message, *args):
        """合成完成回调"""
        print(f"合成完成: {message}")
        self._synthesizing = False
        
        if self.on_complete_callback:
            self.on_complete_callback(message)
        elif self.on_data_callback:
            self.on_data_callback({
                'type': 'completed',
                'data': message
            })
    
    def _on_error(self, message, *args):
        """错误回调"""
        print(f"合成错误: {message}")
        self._synthesizing = False
        
        if self.on_error_callback:
            self.on_error_callback(message)
        elif self.on_data_callback:
            self.on_data_callback({
                'type': 'error',
                'error': message
            })
    
    def _on_close(self, *args):
        """连接关闭回调"""
        print("连接关闭")
        self._synthesizing = False