# modules/speech/tts/aliyun_tts.py
import time
import threading
from typing import Dict, Optional
import logging

try:
    import nls
    NLS_AVAILABLE = True
except ImportError:
    NLS_AVAILABLE = False
    print("Warning: nls module not installed, AliyunTTS will use mock mode")

from modules.speech.tts.base_tts import BaseTTS, TTSResult
from config.settings import SERVICE_CONFIG, VOICE_CONFIG

logger = logging.getLogger(__name__)


class AliyunTTS(BaseTTS):
    """阿里云语音合成适配器"""
    
    def __init__(self, config: Dict = None):
        super().__init__(config or {})
        
        # 从全局配置获取
        tts_config = SERVICE_CONFIG.get('aliyun', {}).get('tts', {})
        self.url = tts_config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1')
        self.token = tts_config.get('token', '')
        self.appkey = tts_config.get('appkey', '')
        self.default_voice = tts_config.get('default_voice', VOICE_CONFIG['default_voice'])
        
        # 本地配置覆盖
        if config:
            self.url = config.get('url', self.url)
            self.token = config.get('token', self.token)
            self.appkey = config.get('appkey', self.appkey)
            self.default_voice = config.get('default_voice', self.default_voice)
        
        self._audio_data = bytearray()
        self._synthesizing = False
        self._synthesis_error = None
        self._synthesis_success = False
        self._completed = threading.Event()
        self._started = threading.Event()
        
        if NLS_AVAILABLE:
            nls.enableTrace(False)
    
    def initialize(self) -> bool:
        """初始化TTS服务"""
        if not NLS_AVAILABLE:
            logger.warning("AliyunTTS: nls模块未安装，使用模拟模式")
            self._initialized = True
            return True
        
        if not self.appkey or not self.token:
            logger.warning("AliyunTTS: appkey或token未配置，使用模拟模式")
            self._initialized = True
            return True
        
        self._initialized = True
        return True
    
    def _create_synthesizer(self, thread_id: str, callbacks: Dict):
        """创建合成器实例"""
        if not NLS_AVAILABLE:
            return None
        
        try:
            synthesizer = nls.NlsSpeechSynthesizer(
                url=self.url,
                token=self.token,
                appkey=self.appkey,
                on_metainfo=callbacks.get('on_metainfo'),
                on_data=callbacks.get('on_data'),
                on_completed=callbacks.get('on_completed'),
                on_error=callbacks.get('on_error'),
                on_close=callbacks.get('on_close'),
                callback_args=[thread_id]
            )
            return synthesizer
        except Exception as e:
            logger.error(f"创建TTS合成器失败: {e}")
            return None
    
    def synthesize(self, text: str, voice: str = None, **kwargs) -> TTSResult:
        """合成语音"""
        if not self._initialized:
            self.initialize()
        
        voice = voice or self.default_voice
        
        # 检查文本
        if not text or not text.strip():
            return TTSResult(
                success=False,
                error="TTS文本为空",
                audio_data=None,
                duration=0
            )
        
        # 模拟模式
        if not NLS_AVAILABLE or not self.appkey:
            duration = len(text) * 0.1
            audio_size = int(duration * 16000 * 2)
            audio_data = b'\x00' * audio_size
            
            logger.info(f"TTS模拟模式: text={text[:50]}, duration={duration:.2f}s")
            
            return TTSResult(
                success=True,
                audio_data=audio_data,
                duration=duration,
                format='pcm',
                sample_rate=16000
            )
        
        # 真实合成
        try:
            # 重置状态
            self._audio_data = bytearray()
            self._synthesizing = True
            self._synthesis_error = None
            self._synthesis_success = False
            self._completed.clear()
            self._started.clear()
            
            thread_id = threading.current_thread().name
            callbacks = {
                'on_metainfo': self._on_metainfo,
                'on_data': self._on_data,
                'on_completed': self._on_completed,
                'on_error': self._on_error,
                'on_close': self._on_close
            }
            
            synthesizer = self._create_synthesizer(thread_id, callbacks)
            
            if not synthesizer:
                return TTSResult(
                    success=False,
                    error="创建TTS合成器失败",
                    audio_data=None,
                    duration=0
                )
            
            logger.info(f"开始TTS合成: text={text[:50]}..., voice={voice}")
            
            # 启动合成（注意：start方法可能不返回值或返回None）
            try:
                synthesizer.start(text, voice=voice)
                logger.info("TTS合成已启动，等待回调...")
            except Exception as e:
                logger.error(f"TTS合成启动异常: {e}")
                return TTSResult(
                    success=False,
                    error=f"TTS合成启动异常: {str(e)}",
                    audio_data=None,
                    duration=0
                )
            
            # 等待合成完成（超时30秒）
            timeout = 30
            completed = self._completed.wait(timeout)
            
            if not completed:
                logger.error("TTS合成超时")
                return TTSResult(
                    success=False,
                    error="TTS合成超时（30秒）",
                    audio_data=None,
                    duration=0
                )
            
            # 检查是否有错误
            if self._synthesis_error:
                logger.error(f"TTS合成错误: {self._synthesis_error}")
                return TTSResult(
                    success=False,
                    error=self._synthesis_error,
                    audio_data=None,
                    duration=0
                )
            
            # 检查是否有音频数据
            if not self._audio_data:
                logger.error("TTS合成失败，未生成音频数据")
                return TTSResult(
                    success=False,
                    error="TTS合成失败，未生成音频数据",
                    audio_data=None,
                    duration=0
                )
            
            # 计算时长（16kHz, 16bit = 32000 bytes/s）
            duration = len(self._audio_data) / 32000.0
            
            logger.info(f"TTS合成成功: duration={duration:.2f}s, audio_size={len(self._audio_data)}")
            
            return TTSResult(
                success=True,
                audio_data=bytes(self._audio_data),
                duration=duration,
                format='pcm',
                sample_rate=16000
            )
            
        except Exception as e:
            logger.error(f"TTS合成异常: {e}", exc_info=True)
            return TTSResult(
                success=False,
                error=str(e),
                audio_data=None,
                duration=0
            )
        finally:
            self._synthesizing = False
    
    def play(self, audio_data: bytes, **kwargs) -> bool:
        """播放语音"""
        try:
            # 尝试导入音频播放模块
            try:
                from modules.speech.audio_utils import play_pcm_bytes
                play_pcm_bytes(audio_data)
                return True
            except ImportError:
                # 使用 sounddevice
                import sounddevice as sd
                import numpy as np
                arr = np.frombuffer(audio_data, dtype='<i2').astype('float32') / 32767.0
                sd.play(arr, 16000)
                sd.wait()
                return True
        except Exception as e:
            logger.error(f"播放语音失败: {e}")
            return False
    
    def _on_metainfo(self, message, *args):
        """元信息回调"""
        logger.debug(f"TTS元信息: {message}")
    
    def _on_data(self, data, *args):
        """音频数据回调"""
        if data:
            self._audio_data.extend(data)
            logger.debug(f"接收音频数据: {len(data)} bytes, 总大小: {len(self._audio_data)}")
    
    def _on_completed(self, message, *args):
        """合成完成回调"""
        import json
        logger.info(f"TTS完成: {message}")
        
        # 解析消息
        try:
            if isinstance(message, str):
                msg_dict = json.loads(message)
            else:
                msg_dict = message
            
            # 检查状态码
            header = msg_dict.get('header', {})
            status = header.get('status', -1)
            status_text = header.get('status_text', '')
            
            if status == 20000000:  # 成功
                self._synthesis_success = True
                logger.info(f"TTS合成成功完成: {status_text}")
            else:
                self._synthesis_error = f"TTS合成失败: {status_text} (code: {status})"
                logger.error(self._synthesis_error)
                
        except json.JSONDecodeError:
            # 如果消息不是JSON格式
            if "SUCCESS" in str(message) or "success" in str(message).lower():
                self._synthesis_success = True
                logger.info("TTS合成成功完成")
            else:
                self._synthesis_error = f"TTS合成失败: {message}"
                logger.error(self._synthesis_error)
        except Exception as e:
            logger.error(f"解析完成消息失败: {e}")
            # 如果解析失败但消息看起来是成功的
            if "20000000" in str(message) or "SUCCESS" in str(message):
                self._synthesis_success = True
                logger.info("TTS合成成功完成")
        
        self._synthesizing = False
        self._completed.set()
    
    def _on_error(self, message, *args):
        """错误回调"""
        import json
        logger.error(f"TTS错误: {message}")
        
        try:
            if isinstance(message, str):
                msg_dict = json.loads(message)
            else:
                msg_dict = message
            
            header = msg_dict.get('header', {})
            status_text = header.get('status_text', 'Unknown error')
            status = header.get('status', -1)
            self._synthesis_error = f"TTS错误: {status_text} (code: {status})"
            
        except Exception:
            self._synthesis_error = f"TTS错误: {message}"
        
        self._synthesizing = False
        self._completed.set()
    
    def _on_close(self, *args):
        """连接关闭回调"""
        logger.info("TTS连接关闭")
        self._synthesizing = False
        self._completed.set()
    
    def close(self):
        """关闭TTS服务"""
        self._initialized = False
        logger.info("TTS服务已关闭")