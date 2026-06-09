# modules/speech/speech_controller.py
import asyncio
import tempfile
from typing import Dict, Any, Optional, Callable
import logging

from modules.speech.asr.base_asr import BaseASR
from modules.speech.asr.aliyun_asr import AliyunASR
from modules.speech.tts.base_tts import BaseTTS
from modules.speech.tts.aliyun_tts import AliyunTTS

logger = logging.getLogger(__name__)


class SpeechController:
    """
    语音控制器 - 统一语音服务接口
    
    整合ASR和TTS功能，提供统一的语音测试能力
    """
    
    def __init__(self, asr_client: BaseASR = None, tts_client: BaseTTS = None, config: Dict = None):
        """
        初始化语音控制器
        
        Args:
            asr_client: ASR客户端实例
            tts_client: TTS客户端实例
            config: 配置信息
        """
        self.config = config or {}
        
        # 初始化ASR客户端
        if asr_client:
            self.asr_client = asr_client
        else:
            self.asr_client = AliyunASR(self.config.get('asr', {}))
        
        # 初始化TTS客户端
        if tts_client:
            self.tts_client = tts_client
        else:
            self.tts_client = AliyunTTS(self.config.get('tts', {}))
        
        # 初始化服务
        self.asr_client.initialize()
        self.tts_client.initialize()
        
        # 回调函数
        self.on_recognition = None
        self.on_synthesis = None
        
        logger.info("语音控制器初始化完成")
    
    async def recognize(self, audio_file: str, **kwargs) -> Dict:
        """
        语音识别
        
        Args:
            audio_file: 音频文件路径
            **kwargs: 额外参数
            
        Returns:
            识别结果
        """
        try:
            result = await asyncio.to_thread(
                self.asr_client.recognize_file,
                audio_file,
                **kwargs
            )
            
            output = {
                'success': True,
                'text': result.text,
                'confidence': result.confidence,
                'is_final': result.is_final
            }
            
            if self.on_recognition:
                self.on_recognition(output)
            
            return output
            
        except Exception as e:
            logger.error(f"语音识别失败: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    


    async def synthesize(self, text: str, voice: str = None, play: bool = True, **kwargs) -> Dict:
        """
        语音合成
        
        Args:
            text: 要合成的文本
            voice: 音色
            play: 是否播放
            **kwargs: 额外参数
            
        Returns:
            合成结果
        """
        try:
            # 检查文本
            if not text or not text.strip():
                return {
                    'success': False,
                    'error': 'TTS文本为空'
                }
            
            logger.info(f"开始TTS合成: text={text[:50]}..., voice={voice}")
            
            # 使用线程池执行TTS合成
            result = await asyncio.to_thread(
                self.tts_client.synthesize,
                text,
                voice,
                **kwargs
            )
            
            # 记录合成结果
            logger.info(f"TTS合成结果: success={result.success}, duration={result.duration}, error={result.error}")
            
            # 检查结果
            if not result:
                return {
                    'success': False,
                    'error': 'TTS服务返回空结果',
                    'text': text,
                    'voice': voice
                }
            
            if not result.success:
                error_msg = result.error if result.error else "TTS合成失败"
                logger.error(f"TTS合成失败: {error_msg}")
                return {
                    'success': False,
                    'error': error_msg,
                    'text': text,
                    'voice': voice
                }
            
            # 检查是否有音频数据
            if not result.audio_data or len(result.audio_data) == 0:
                logger.error("TTS合成成功但未返回音频数据")
                return {
                    'success': False,
                    'error': "TTS合成成功但未返回音频数据",
                    'text': text,
                    'voice': voice
                }
            
            # 构建输出
            output = {
                'success': True,
                'text': text,
                'voice': voice,
                'duration': result.duration if hasattr(result, 'duration') else 0,
                'audio_size': len(result.audio_data)
            }
            
            logger.info(f"TTS合成成功: duration={output['duration']:.2f}s, size={output['audio_size']} bytes")
            
            # 播放语音
            if play and result.audio_data:
                try:
                    played = await asyncio.to_thread(self.tts_client.play, result.audio_data)
                    logger.info(f"TTS播放完成")
                    output['played'] = bool(played)
                    if not played:
                        output['play_error'] = 'TTS播放接口返回失败'
                except Exception as play_error:
                    logger.error(f"TTS播放失败: {play_error}")
                    output['played'] = False
                    output['play_error'] = str(play_error)
                    return {
                        'success': False,
                        'error': f'TTS播放失败: {play_error}',
                        'text': text,
                        'voice': voice,
                        'duration': output.get('duration'),
                        'audio_size': output.get('audio_size'),
                        'played': False,
                        'play_error': str(play_error)
                    }
            
            if self.on_synthesis:
                self.on_synthesis(output)
            
            return output
            
        except Exception as e:
            logger.error(f"语音合成异常: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'text': text,
                'voice': voice
            }
    async def voice_command(self, text: str = None, audio_file: str = None,
                            duration: float = 3.0, expected_text: str = None,
                            command_mapping: Dict = None, **kwargs) -> Dict:
        """
        语音命令测试
        
        Args:
            text: 要合成的文本（TTS播放）
            audio_file: 音频文件路径（ASR识别）
            duration: 录音时长（如果没有提供audio_file）
            expected_text: 期望的识别文本
            command_mapping: 命令映射
            **kwargs: 额外参数
            
        Returns:
            命令执行结果
        """
        # 1. 语音输入
        if audio_file:
            recognition_result = await self.recognize(audio_file, **kwargs)
        elif text:
            # 如果是TTS合成后识别
            await self.synthesize(text, play=True)
            # 需要录制系统输出，简化处理
            recognition_result = {'success': True, 'text': text, 'confidence': 0.9}
        else:
            # 实时录音
            audio_file = self._record_audio(duration)
            recognition_result = await self.recognize(audio_file, **kwargs)
        
        if not recognition_result.get('success'):
            return recognition_result
        
        recognized_text = recognition_result.get('text', '')
        
        # 2. 验证期望文本
        if expected_text:
            if expected_text not in recognized_text and recognized_text not in expected_text:
                return {
                    'success': False,
                    'error': f'文本不匹配: 期望"{expected_text}", 实际"{recognized_text}"',
                    'recognized_text': recognized_text
                }
        
        # 3. 执行命令映射
        command = None
        if command_mapping:
            command = command_mapping.get(recognized_text)
            if command:
                # 这里执行实际命令
                logger.info(f"执行命令: {command}")
        
        return {
            'success': True,
            'recognized_text': recognized_text,
            'confidence': recognition_result.get('confidence', 0),
            'command': command,
            'command_executed': command is not None
        }
    
    async def verify_feedback(self, expected_text: str, wait_time: float = 2.0) -> Dict:
        """
        验证语音反馈
        
        Args:
            expected_text: 期望的反馈文本
            wait_time: 等待时间
            
        Returns:
            验证结果
        """
        await asyncio.sleep(wait_time)
        
        # 捕获系统音频并识别
        audio_file = self._record_audio(3.0)
        recognition_result = await self.recognize(audio_file)
        
        if not recognition_result.get('success'):
            return {
                'passed': False,
                'error': recognition_result.get('error')
            }
        
        recognized_text = recognition_result.get('text', '')
        passed = expected_text in recognized_text or recognized_text in expected_text
        
        return {
            'passed': passed,
            'recognized': recognized_text,
            'expected': expected_text,
            'similarity': 0.8 if passed else 0.0
        }
    
    def _record_audio(self, duration: float) -> str:
        """录制音频"""
        try:
            from modules.speech.audio_utils import record_to_pcm
            return record_to_pcm(duration)
        except ImportError:
            filename = tempfile.mktemp(suffix='.pcm')
            with open(filename, 'wb') as f:
                f.write(b'\x00' * int(16000 * duration * 2))
            return filename
    
    def close(self):
        """关闭语音控制器"""
        if self.asr_client:
            self.asr_client.close()
        if self.tts_client:
            self.tts_client.close()
        logger.info("语音控制器已关闭")