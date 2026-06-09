#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
语音测试框架主模块

整合所有组件，提供统一的语音测试入口
支持从指定目录读取JSON测试用例
支持真实的语音识别和语音合成
"""

import asyncio
import json
import logging
import sys
import os
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import traceback

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 导入本地配置
try:
    from config.settings import (
        SERVICE_CONFIG, TIMEOUT_CONFIG, DIR_CONFIG, 
        TEST_CONFIG, VOICE_CONFIG
    )
    CONFIG_AVAILABLE = True
    logger_temp = logging.getLogger(__name__)
    logger_temp.info("成功加载本地配置文件")
except ImportError as e:
    CONFIG_AVAILABLE = False
    logger_temp = logging.getLogger(__name__)
    logger_temp.warning(f"无法导入本地配置文件: {e}，将使用默认配置")

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/voice_framework.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 确保日志目录存在
Path("logs").mkdir(parents=True, exist_ok=True)

# 导入统一测试执行器
try:
    from core.unified_test_executor import UnifiedTestExecutor, TestCaseResult, StepStatus, ExecutionStatus
    logger.info("成功导入统一测试执行器")
except ImportError as e:
    logger.error(f"导入统一测试执行器失败: {e}")
    raise RuntimeError(f"无法导入统一测试执行器: {e}")

# 导入语音控制器
try:
    from modules.speech.speech_controller import SpeechController
    SPEECH_AVAILABLE = True
    logger.info("成功导入语音控制器")
except ImportError as e:
    SPEECH_AVAILABLE = False
    logger.warning(f"无法导入语音控制器: {e}")

# 导入AI模型
try:
    from core.deepseek_ai.deepseek_ai_model import DeepSeekAIModel
    AI_AVAILABLE = True
except ImportError as e:
    AI_AVAILABLE = False
    logger.warning(f"无法导入AI模型: {e}")

# 导入增强版控制器
try:
    from core.enhanced.enhanced_test_controller import EnhancedHybridController
    CONTROLLER_AVAILABLE = True
except ImportError as e:
    CONTROLLER_AVAILABLE = False
    logger.warning(f"无法导入增强版控制器: {e}")


# ============== 语音测试框架 ==============
class VoiceTestFramework:
    """
    语音测试框架
    
    整合所有组件，提供统一的测试入口
    支持从指定目录读取JSON测试用例
    支持真实的语音识别和语音合成
    """
    
    def __init__(self, max_retry: int = 3):
        """初始化测试框架
        
        Args:
            max_retry: 用例最大重试次数
        """
        # 从本地配置加载设置
        self.config = self._load_config_from_settings()
        
        # 重试配置
        self.max_retry = max_retry
        
        # 核心组件
        self.controller = None
        self.ai_model = None
        self.speech_controller = None
        self.executor = None
        
        # 状态
        self.initialized = False
        self.test_results = []
        self.all_results = []
        
        # 规则学习回调
        self.pending_rules = []
        
        # 批量执行配置
        self.batch_config = {
            'stop_on_failure': TEST_CONFIG.get('stop_on_failure', False) if CONFIG_AVAILABLE else False,
            'continue_on_retry_fail': True,
            'max_retry': max_retry,
            'save_all_attempts': True
        }
        
        logger.info(f"语音测试框架初始化完成，最大重试次数: {max_retry}")
    
    def _load_config_from_settings(self) -> Dict:
        """从本地配置文件加载配置"""
        # 默认配置
        default_config = {
            'executor': {
                'timeout': 60,
                'retry_count': 2,
                'stop_on_failure': False,
                'enable_learning': True,
                'voice_enabled': True,
                'max_concurrent': 1,
                'save_results': True,
                'asr_confidence_threshold': 0.7,
                'default_voice': 'xiaoyun',
                'voice_timeout': 30
            },
            'deepseek': {
                'api_key': '',
                'base_url': 'https://api.deepseek.com/v1',
                'model': 'deepseek-chat'
            },
            'speech': {
                'asr': {
                    'access_key_id': '',
                    'access_key_secret': '',
                    'app_key': '',
                    'url': ''
                },
                'tts': {
                    'access_key_id': '',
                    'access_key_secret': '',
                    'app_key': '',
                    'url': '',
                    'default_voice': 'xiaoyun'
                }
            },
            'learning': {
                'enabled': True,
                'learn_from_ai': True,
                'learn_from_passed_cases': True,
                'min_confidence': 0.8,
                'auto_adjust_priority': True,
                'require_review': True
            },
            'paths': {
                'test_cases_dir': 'test_cases',
                'results_dir': 'test_results',
                'reports_dir': 'reports',
                'audio_dir': 'audio',
                'rules_file': 'config/rules.json'
            }
        }
        
        if not CONFIG_AVAILABLE:
            logger.warning("本地配置不可用，使用默认配置")
            return default_config
        
        # 从本地配置加载
        config = default_config.copy()
        
        # 执行器配置
        config['executor'] = {
            'timeout': TIMEOUT_CONFIG.get('test_case_timeout', 60),
            'retry_count': TEST_CONFIG.get('retry_count', 2),
            'stop_on_failure': TEST_CONFIG.get('stop_on_failure', False),
            'enable_learning': TEST_CONFIG.get('enable_learning', True),
            'voice_enabled': VOICE_CONFIG.get('enabled', True),
            'max_concurrent': TEST_CONFIG.get('max_concurrent', 1),
            'save_results': TEST_CONFIG.get('save_results', True),
            'asr_confidence_threshold': VOICE_CONFIG.get('asr_confidence_threshold', 0.7),
            'default_voice': VOICE_CONFIG.get('default_voice', 'xiaoyun'),
            'voice_timeout': TIMEOUT_CONFIG.get('voice_timeout', 30)
        }
        
        # DeepSeek配置
        deepseek_config = SERVICE_CONFIG.get('deepseek', {})
        config['deepseek'] = {
            'api_key': deepseek_config.get('api_key', ''),
            'base_url': deepseek_config.get('api_url', 'https://api.deepseek.com/v1'),
            'model': deepseek_config.get('model', 'deepseek-chat')
        }
        
        # 语音配置
        aliyun_config = SERVICE_CONFIG.get('aliyun', {})
        asr_config = aliyun_config.get('asr', {})
        tts_config = aliyun_config.get('tts', {})
        
        config['speech'] = {
            'asr': {
                'access_key_id': '',
                'access_key_secret': '',
                'app_key': asr_config.get('appkey', ''),
                'url': asr_config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1')
            },
            'tts': {
                'access_key_id': '',
                'access_key_secret': '',
                'app_key': tts_config.get('appkey', ''),
                'url': tts_config.get('url', 'wss://nls-gateway-cn-shanghai.aliyuncs.com/ws/v1'),
                'default_voice': VOICE_CONFIG.get('default_voice', 'xiaoyun')
            }
        }
        
        # 学习配置
        config['learning'] = {
            'enabled': TEST_CONFIG.get('enable_learning', True),
            'learn_from_ai': True,
            'learn_from_passed_cases': True,
            'min_confidence': VOICE_CONFIG.get('asr_confidence_threshold', 0.7),
            'auto_adjust_priority': True,
            'require_review': True
        }
        
        # 路径配置
        config['paths'] = {
            'test_cases_dir': str(DIR_CONFIG.get('test_cases', Path('data/test_cases'))) if CONFIG_AVAILABLE else 'test_cases',
            'results_dir': str(DIR_CONFIG.get('reports', Path('data/reports'))) if CONFIG_AVAILABLE else 'test_results',
            'reports_dir': str(DIR_CONFIG.get('reports', Path('data/reports'))) if CONFIG_AVAILABLE else 'reports',
            'audio_dir': str(DIR_CONFIG.get('audio_input', Path('data/audio_files/input'))) if CONFIG_AVAILABLE else 'audio',
            'rules_file': 'config/rules.json'
        }
        
        return config
    
    def _check_voice_config(self) -> Tuple[bool, str]:
        """检查语音配置是否完整
        
        Returns:
            (是否可用, 状态信息)
        """
        speech_config = self.config.get('speech', {})
        asr_config = speech_config.get('asr', {})
        tts_config = speech_config.get('tts', {})
        
        asr_key = asr_config.get('app_key', '')
        tts_key = tts_config.get('app_key', '')
        
        # 检查配置文件中的密钥
        if asr_key and tts_key:
            return True, "配置文件已配置"
        
        # 检查环境变量
        asr_env = os.environ.get('ALIYUN_ASR_APPKEY', '')
        tts_env = os.environ.get('ALIYUN_TTS_APPKEY', '')
        
        if asr_env and tts_env:
            return True, "环境变量已配置"
        
        return False, f"语音配置不完整 (ASR: {'已配置' if (asr_key or asr_env) else '未配置'}, TTS: {'已配置' if (tts_key or tts_env) else '未配置'})"
    
    async def initialize(self, enable_voice: bool = True, enable_ai: bool = True):
        """初始化所有组件"""
        logger.info("=" * 60)
        logger.info("开始初始化语音测试框架...")
        logger.info("=" * 60)
        
        try:
            # 1. 初始化语音控制器
            if enable_voice:
                logger.info("1. 初始化语音控制器...")
                speech_config = self.config.get('speech', {})
                
                # 检查语音配置
                voice_available, voice_status = self._check_voice_config()
                
                if voice_available:
                    try:
                        self.speech_controller = SpeechController(config=speech_config)
                        logger.info("   ✓ 语音控制器初始化成功")
                        
                        # 测试语音服务
                        try:
                            test_result = await self.speech_controller.synthesize(
                                text="语音服务测试",
                                play=False
                            )
                            if test_result.get('success'):
                                logger.info("   ✓ 语音服务测试通过")
                            else:
                                logger.warning(f"   ⚠ 语音服务测试失败: {test_result.get('error')}")
                        except Exception as e:
                            logger.warning(f"   ⚠ 语音服务测试异常: {e}")
                    except Exception as e:
                        logger.error(f"   ✗ 语音控制器初始化失败: {e}")
                        if self.config['executor'].get('voice_enabled', True):
                            raise RuntimeError(f"语音控制器初始化失败: {e}")
                        else:
                            logger.warning("   语音功能将禁用")
                            self.speech_controller = None
                else:
                    logger.warning(f"   ⚠ {voice_status}")
                    if self.config['executor'].get('voice_enabled', True):
                        logger.warning("   语音功能已启用但配置不完整，语音相关步骤将跳过")
                    self.speech_controller = None
            else:
                logger.info("1. 跳过语音控制器初始化（已禁用）")
                self.speech_controller = None
            
            # 2. 初始化AI模型
            if enable_ai and AI_AVAILABLE:
                logger.info("2. 初始化DeepSeek AI模型...")
                deepseek_config = self.config.get('deepseek', {})
                
                # 从本地配置获取API密钥
                api_key = deepseek_config.get('api_key', '')
                if not api_key and CONFIG_AVAILABLE:
                    api_key = SERVICE_CONFIG.get('deepseek', {}).get('api_key', '')
                
                if api_key:
                    try:
                        deepseek_config['api_key'] = api_key
                        self.ai_model = DeepSeekAIModel(deepseek_config)
                        logger.info("   ✓ DeepSeek AI模型初始化完成")
                    except Exception as e:
                        logger.warning(f"   ⚠ AI模型初始化失败: {e}")
                        self.ai_model = None
                else:
                    logger.warning("   ⚠ DeepSeek API密钥未配置，请在 config/settings.py 中设置 DEEPSEEK_API_KEY")
                    self.ai_model = None
            else:
                if enable_ai and not AI_AVAILABLE:
                    logger.warning("2. AI模型模块不可用，跳过")
                else:
                    logger.info("2. 跳过AI模型初始化（已禁用）")
                self.ai_model = None
            
            # 3. 初始化增强版控制器
            if CONTROLLER_AVAILABLE:
                logger.info("3. 初始化增强版混合控制器...")
                try:
                    self.controller = EnhancedHybridController()
                    controller_config = {
                        'rules_path': self.config['paths'].get('rules_file'),
                        'deepseek': self.config.get('deepseek', {}),
                        'learning': self.config.get('learning', {})
                    }
                    self.controller.initialize(controller_config)
                    
                    if self.speech_controller:
                        self.controller.speech_controller = self.speech_controller
                    if self.ai_model:
                        self.controller.ai_model = self.ai_model
                    
                    logger.info("   ✓ 增强版控制器初始化完成")
                except Exception as e:
                    logger.warning(f"   ⚠ 增强版控制器初始化失败: {e}")
                    self.controller = None
            else:
                logger.info("3. 增强版控制器模块不可用，跳过")
                self.controller = None
            
            # 4. 初始化执行器
            logger.info("4. 初始化统一测试执行器...")
            
            rule_engine = None
            rule_learner = None
            if self.controller:
                rule_engine = getattr(self.controller, 'rule_engine', None)
                rule_learner = getattr(self.controller, 'rule_learner', None)
            
            self.executor = UnifiedTestExecutor(
                controller=self.controller,
                rule_engine=rule_engine,
                ai_model=self.ai_model,
                rule_learner=rule_learner,
                speech_controller=self.speech_controller
            )
            
            executor_config = self.config['executor'].copy()
            executor_config['voice_enabled'] = enable_voice and self.speech_controller is not None
            executor_config['enable_learning'] = self.config['learning']['enabled']
            executor_config['retry_count'] = self.max_retry
            self.executor.configure(**executor_config)
            
            self._register_hooks()
            
            logger.info("   ✓ 统一测试执行器初始化完成")
            
            # 输出初始化状态摘要
            logger.info("=" * 60)
            logger.info("初始化状态摘要:")
            logger.info(f"  - 语音控制器: {'✓ 已启用' if self.speech_controller else '✗ 未启用'}")
            logger.info(f"  - AI模型: {'✓ 已启用' if self.ai_model else '✗ 未启用'}")
            logger.info(f"  - 增强版控制器: {'✓ 已启用' if self.controller else '✗ 未启用'}")
            logger.info(f"  - 测试执行器: {'✓ 已启用' if self.executor else '✗ 未启用'}")
            logger.info(f"  - 最大重试次数: {self.max_retry}")
            logger.info("=" * 60)
            
            self.initialized = True
            logger.info("语音测试框架初始化完成！")
            
        except Exception as e:
            logger.error(f"初始化失败: {e}")
            raise
    
    def _register_hooks(self):
        """注册钩子函数"""
        
        async def on_before_step(step, step_index, context):
            step_name = step.get('name', f'步骤{step_index+1}')
            logger.info(f"  🔄 执行步骤 [{step_index+1}]: {step_name}")
        
        async def on_after_step(step_result):
            icon = "✅" if step_result.status == StepStatus.SUCCESS else "❌"
            logger.info(f"  {icon} 步骤完成: {step_result.step_name} ({step_result.duration:.2f}s)")
            
            if hasattr(step_result, 'asr_result') and step_result.asr_result:
                asr_text = step_result.asr_result.get('text', '')
                if asr_text:
                    confidence = step_result.asr_result.get('confidence', 0)
                    logger.info(f"     🎤 识别结果: '{asr_text}' (置信度: {confidence:.2f})")
            if hasattr(step_result, 'tts_result') and step_result.tts_result:
                tts_text = step_result.tts_result.get('text', '')
                if tts_text:
                    duration = step_result.tts_result.get('duration', 0)
                    logger.info(f"     🔊 TTS播报: '{tts_text}' (时长: {duration:.2f}s)")
        
        async def on_voice_input(output):
            recognized_text = output.get('recognized_text', output.get('text', ''))
            confidence = output.get('confidence', 0)
            logger.info(f"  🎤 语音输入识别: '{recognized_text}' (置信度: {confidence:.2f})")
        
        async def on_voice_output(output):
            tts_text = output.get('text', '')
            duration = output.get('duration', 0)
            logger.info(f"  🔊 TTS播报: '{tts_text}' (时长: {duration:.2f}s)")
        
        async def on_asr_result(result):
            if result.get('text'):
                confidence = result.get('confidence', 0)
                logger.info(f"  🎤 ASR结果: '{result.get('text')}' (置信度: {confidence:.2f})")
        
        async def on_rule_learned(rule):
            keyword = getattr(rule, 'keyword', str(rule))
            command = getattr(rule, 'command', '')
            logger.info(f"  📚 学习到新规则: {keyword} -> {command}")
            if self.config['learning'].get('require_review', True):
                self.pending_rules.append(rule)
                logger.info(f"     ⏳ 规则已添加到待审核列表")
        
        if self.executor:
            self.executor.register_hook('before_step', on_before_step)
            self.executor.register_hook('after_step', on_after_step)
            self.executor.register_hook('on_voice_input', on_voice_input)
            self.executor.register_hook('on_voice_output', on_voice_output)
            self.executor.register_hook('on_asr_result', on_asr_result)
            self.executor.register_hook('on_rule_learned', on_rule_learned)
    
    def discover_test_cases(self, test_dir: str, pattern: str = "*.json") -> List[Path]:
        """发现指定目录下的所有测试用例文件"""
        test_path = Path(test_dir)
        
        if not test_path.exists():
            logger.warning(f"测试目录不存在: {test_dir}")
            return []
        
        test_files = list(test_path.rglob(pattern))
        test_files.sort()
        
        logger.info(f"发现 {len(test_files)} 个测试用例文件")
        for f in test_files:
            logger.info(f"  - {f.relative_to(test_path)}")
        
        return test_files
    
    def load_test_case(self, file_path: Path, case_id: str = None) -> Optional[Dict]:
        """加载单个测试用例文件 - 支持指定 case_id 和 step_validation_pairs 格式"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            if isinstance(data, list):
                if case_id:
                    found = next((item for item in data if isinstance(item, dict) and item.get('case_id') == case_id), None)
                    if found:
                        test_case = found
                    else:
                        logger.warning(f"未在文件 {file_path.name} 中找到 case_id={case_id}，将使用第一条用例")
                        test_case = next((item for item in data if isinstance(item, dict)), None)
                else:
                    test_case = next((item for item in data if isinstance(item, dict)), None)
                if not test_case:
                    test_case = {
                        'case_id': file_path.stem,
                        'name': file_path.stem,
                        'steps': []
                    }
            elif isinstance(data, dict):
                test_case = data
            else:
                logger.error(f"测试用例 {file_path} 格式错误")
                return None
            
            if 'case_id' not in test_case or not test_case['case_id']:
                test_case['case_id'] = file_path.stem
            
            if 'name' not in test_case or not test_case['name']:
                test_case['name'] = file_path.stem
            
            # 支持 step_validation_pairs 格式
            if 'step_validation_pairs' in test_case and test_case['step_validation_pairs']:
                steps = []
                expected_results = []
                
                for pair in test_case['step_validation_pairs']:
                    step = pair.get('step', {})
                    validation = pair.get('validation', {})
                    
                    if 'name' not in step:
                        step['name'] = f"步骤{len(steps)+1}"
                    
                    if 'type' not in step:
                        desc = step.get('description', '')
                        if '语音输入' in desc or '唤醒' in desc:
                            step['type'] = 'voice_input'  # 模拟用户语音输入
                        elif '播报' in desc or 'TTS' in desc:
                            step['type'] = 'voice_output'
                        else:
                            step['type'] = 'action'
                    else:
                        desc = step.get('description', '')
                        if step['type'] == 'voice_output' and ('语音输入' in desc or '唤醒' in desc or '免唤醒' in desc):
                            logger.warning(f"检测到可能错误的步骤类型: 将 '{step['name']}' 从 voice_output 修正为 voice_input")
                            step['type'] = 'voice_input'
                    
                    # ========== 关键修改：将验证配置附加到步骤 ==========
                    if validation:
                        step['validation_config'] = validation
                    
                    steps.append(step)
                    
                    if validation:
                        expected_results.append({
                            'type': validation.get('type', 'state'),
                            'description': validation.get('description', ''),
                            'expect': validation.get('expect', True)
                        })
                    else:
                        expected_results.append({
                            'type': 'state',
                            'description': f'步骤{len(steps)}执行成功',
                            'expect': True
                        })
                
                test_case['steps'] = steps
                test_case['expected_results'] = expected_results
                
                logger.info(f"从 step_validation_pairs 转换得到 {len(steps)} 个步骤")
            
            if 'steps' not in test_case:
                test_case['steps'] = []
            
            if 'expected_results' not in test_case:
                test_case['expected_results'] = []
            
            if not isinstance(test_case['steps'], list):
                test_case['steps'] = []
            
            for i, step in enumerate(test_case['steps']):
                if not isinstance(step, dict):
                    test_case['steps'][i] = {'name': f'步骤{i+1}', 'type': 'wait', 'time': 1}
            
            logger.info(f"加载成功: {test_case.get('case_id')} - {len(test_case['steps'])} 个步骤")
            return test_case
            
        except json.JSONDecodeError as e:
            logger.error(f"解析测试用例失败 {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"加载测试用例失败 {file_path}: {e}")
            return None   
    def validate_and_fix_test_case(self, test_case: Dict, file_path: Path = None) -> Dict:
        """验证并修复测试用例格式"""
        def normalize_step_type(step: Dict) -> str:
            desc = step.get('description', '') or ''
            desc = desc if isinstance(desc, str) else str(desc)
            step_type = step.get('type', '') or ''
            if step_type == 'voice_output' and any(keyword in desc for keyword in ['语音输入', '唤醒', '免唤醒', '说']):
                logger.warning(f"检测到可能错误的步骤类型: 将 '{step.get('name', '')}' 从 voice_output 修正为 voice_input")
                return 'voice_input'
            if step_type == 'voice_input' and any(keyword in desc for keyword in ['播报', 'TTS', '语音输出']):
                logger.warning(f"检测到可能错误的步骤类型: 将 '{step.get('name', '')}' 从 voice_input 修正为 voice_output")
                return 'voice_output'
            if not step_type:
                if any(keyword in desc for keyword in ['语音输入', '唤醒', '免唤醒', '说']):
                    return 'voice_input'
                if any(keyword in desc for keyword in ['播报', 'TTS', '语音输出']):
                    return 'voice_output'
                return 'wait'
            return step_type

        # 确保必要字段存在
        if 'case_id' not in test_case or not test_case['case_id']:
            test_case['case_id'] = file_path.stem if file_path else f"case_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        if 'name' not in test_case or not test_case['name']:
            test_case['name'] = test_case['case_id']
        
        if 'steps' not in test_case:
            test_case['steps'] = []
        
        if not isinstance(test_case['steps'], list):
            test_case['steps'] = []
        
        # 如果仍然使用 step_validation_pairs，则转换到 steps
        if not test_case['steps'] and test_case.get('step_validation_pairs'):
            steps = []
            for idx, pair in enumerate(test_case.get('step_validation_pairs', [])):
                if not isinstance(pair, dict):
                    continue
                step = pair.get('step', {}) if isinstance(pair.get('step', {}), dict) else {}
                validation = pair.get('validation', {}) if isinstance(pair.get('validation', {}), dict) else {}
                if 'name' not in step or not step.get('name'):
                    step['name'] = f'步骤{idx+1}'
                step['type'] = normalize_step_type(step)
                if validation:
                    step['validation_config'] = validation
                steps.append(step)
            test_case['steps'] = steps
        
        # 验证并修复每个步骤
        fixed_steps = []
        for i, step in enumerate(test_case['steps']):
            if not isinstance(step, dict):
                step = {
                    'name': f'步骤{i+1}',
                    'type': 'wait',
                    'time': 1
                }
            
            if 'name' not in step or not step['name']:
                step['name'] = f'步骤{i+1}'
            
            step['type'] = normalize_step_type(step)
            
            fixed_steps.append(step)
        
        test_case['steps'] = fixed_steps
        
        return test_case

    def _normalize_test_case_dict(self, test_case: Dict) -> Tuple[Dict, bool]:
        """将包含 step_validation_pairs 的用例转换为标准 steps 格式"""
        changed = False
        if not isinstance(test_case, dict):
            return test_case, False

        def normalize_step(step: Dict, idx: int) -> Dict:
            if not isinstance(step, dict):
                return {
                    'name': f'步骤{idx+1}',
                    'type': 'wait',
                    'time': 1
                }

            if 'name' not in step or not step.get('name'):
                step['name'] = f'步骤{idx+1}'

            step_type = step.get('type', '') or ''
            desc = step.get('description', '') or ''
            if not isinstance(desc, str):
                desc = str(desc)

            if step_type == 'voice_output' and any(keyword in desc for keyword in ['语音输入', '唤醒', '免唤醒', '说']):
                logger.warning(f"检测到可能错误的步骤类型: 将 '{step['name']}' 从 voice_output 修正为 voice_input")
                step_type = 'voice_input'
            elif step_type == 'voice_input' and any(keyword in desc for keyword in ['播报', 'TTS', '语音输出']):
                logger.warning(f"检测到可能错误的步骤类型: 将 '{step['name']}' 从 voice_input 修正为 voice_output")
                step_type = 'voice_output'
            elif not step_type:
                if any(keyword in desc for keyword in ['语音输入', '唤醒', '免唤醒', '说']):
                    step_type = 'voice_input'
                elif any(keyword in desc for keyword in ['播报', 'TTS', '语音输出']):
                    step_type = 'voice_output'
                else:
                    step_type = 'wait'

            step['type'] = step_type
            return step

        # 转换 step_validation_pairs 结构
        if test_case.get('step_validation_pairs'):
            steps = []
            expected_results = []
            for idx, pair in enumerate(test_case.get('step_validation_pairs', [])):
                if not isinstance(pair, dict):
                    continue

                step = pair.get('step', {}) if isinstance(pair.get('step', {}), dict) else {}
                validation = pair.get('validation', {}) if isinstance(pair.get('validation', {}), dict) else {}
                step = normalize_step(step, idx)

                if validation:
                    step['validation_config'] = validation
                    expected_results.append({
                        'type': validation.get('type', 'state'),
                        'description': validation.get('description', f'步骤{idx+1}验证'),
                        'expect': validation.get('expect', True)
                    })
                else:
                    expected_results.append({
                        'type': 'state',
                        'description': f'步骤{idx+1}执行成功',
                        'expect': True
                    })

                steps.append(step)

            if steps:
                test_case['steps'] = steps
                test_case['expected_results'] = expected_results
                test_case.pop('step_validation_pairs', None)
                changed = True

        # 规范已有 steps
        if isinstance(test_case.get('steps', []), list):
            normalized_steps = []
            for idx, step in enumerate(test_case.get('steps', [])):
                normalized_steps.append(normalize_step(step, idx))
            if normalized_steps != test_case.get('steps', []):
                test_case['steps'] = normalized_steps
                changed = True

        return test_case, changed

    def convert_test_case_file(self, file_path: Path, backup: bool = True) -> bool:
        """将单个测试用例文件中的 step_validation_pairs 转换为标准 steps 格式"""
        try:
            data = json.loads(file_path.read_text('utf-8'))
        except Exception as e:
            logger.error(f"读取文件失败 {file_path}: {e}")
            return False

        changed = False
        if isinstance(data, list):
            normalized_list = []
            for test_case in data:
                normalized, item_changed = self._normalize_test_case_dict(test_case)
                normalized_list.append(normalized)
                changed = changed or item_changed
            data = normalized_list
        elif isinstance(data, dict):
            data, changed = self._normalize_test_case_dict(data)
        else:
            logger.warning(f"跳过无法识别的测试用例类型: {file_path}")
            return False

        if not changed:
            logger.info(f"文件已标准化，无需修改: {file_path}")
            return True

        if backup:
            backup_path = file_path.with_suffix(file_path.suffix + '.bak')
            backup_path.write_text(file_path.read_text('utf-8'), 'utf-8')
            logger.info(f"已创建备份: {backup_path}")

        file_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), 'utf-8')
        logger.info(f"已转换并保存: {file_path}")
        return True

    def convert_test_directory(self, test_dir: str, pattern: str = "*.json", recursive: bool = True, backup: bool = True) -> List[Path]:
        """批量转换目录中的测试用例文件"""
        test_path = Path(test_dir)
        if not test_path.exists():
            logger.error(f"测试目录不存在: {test_dir}")
            return []

        if recursive:
            files = list(test_path.rglob(pattern))
        else:
            files = list(test_path.glob(pattern))

        converted_files = []
        for file_path in sorted(files):
            if self.convert_test_case_file(file_path, backup=backup):
                converted_files.append(file_path)

        return converted_files

    async def run_test_with_retry(self, test_case: Dict, max_retry: int = None) -> Tuple[Optional[TestCaseResult], List[Dict]]:
        """运行测试用例，支持重试"""
        if max_retry is None:
            max_retry = self.max_retry
        
        all_attempts = []
        case_id = test_case.get('case_id', 'unknown')
        case_name = test_case.get('name', '未命名')
        steps = test_case.get('steps', [])
        
        logger.info(f"\n{'='*60}")
        logger.info(f"开始测试用例: {case_name} ({case_id})")
        logger.info(f"最大重试次数: {max_retry}")
        logger.info(f"步骤数量: {len(steps)}")
        if steps:
            logger.info(f"步骤列表:")
            for i, step in enumerate(steps):
                logger.info(f"  {i+1}. {step.get('type', 'unknown')}: {step.get('name', '未命名')}")
        else:
            logger.warning(f"⚠️ 测试用例没有步骤!")
        logger.info(f"{'='*60}")
        
        final_result = None
        
        # 重试循环：从0到max_retry（包括初始尝试）
        for attempt in range(max_retry + 1):
            logger.info(f"\n--- 第 {attempt + 1}/{max_retry + 1} 次尝试 ---")
            
            try:
                result = await self.executor.execute(test_case)
                
                attempt_record = {
                    'attempt': attempt + 1,
                    'result': result,
                    'timestamp': datetime.now().isoformat()
                }
                all_attempts.append(attempt_record)
                
                if result.is_success():
                    logger.info(f"✅ 用例执行成功 (第 {attempt + 1} 次尝试)")
                    final_result = result
                    final_result.retry_count = attempt
                    break
                else:
                    logger.warning(f"❌ 用例执行失败 (第 {attempt + 1} 次尝试)")
                    final_result = result
                    
                    # 检查是否还有重试机会
                    if attempt < max_retry:
                        logger.info(f"准备重试... (剩余 {max_retry - attempt} 次)")
                        await asyncio.sleep(2)
                    else:
                        logger.error(f"用例最终失败，已重试 {max_retry} 次")
                        final_result.retry_count = attempt
                        
            except Exception as e:
                logger.error(f"用例执行异常 (第 {attempt + 1} 次尝试): {e}")
                attempt_record = {
                    'attempt': attempt + 1,
                    'error': str(e),
                    'timestamp': datetime.now().isoformat()
                }
                all_attempts.append(attempt_record)
                
                if attempt < max_retry:
                    logger.info(f"准备重试... (剩余 {max_retry - attempt} 次)")
                    await asyncio.sleep(2)
                else:
                    logger.error(f"用例最终失败，已重试 {max_retry} 次")
                    
                    error_result = TestCaseResult(
                        case_id=case_id,
                        case_name=case_name,
                        status=ExecutionStatus.ERROR,
                        start_time=datetime.now(),
                        end_time=datetime.now(),
                        duration=0,
                        errors=[{
                            'type': 'execution_error',
                            'message': str(e),
                            'traceback': traceback.format_exc(),
                            'timestamp': datetime.now().isoformat()
                        }],
                        retry_count=attempt
                    )
                    final_result = error_result
        
        if self.batch_config.get('save_all_attempts', True):
            self.all_results.append({
                'case_id': case_id,
                'case_name': case_name,
                'attempts': all_attempts,
                'final_result': final_result.to_dict() if final_result else None,
                'final_success': final_result.is_success() if final_result else False
            })
        
        return final_result, all_attempts
  
    async def run_test_file_with_retry(self, file_path: Path, case_id: str = None) -> Optional[TestCaseResult]:
        """运行单个测试用例文件（支持指定 case_id 和重试）"""
        if not self.executor:
            logger.error("执行器未初始化")
            return None
        
        logger.info(f"\n{'='*60}")
        logger.info(f"加载测试用例: {file_path.name}")
        logger.info(f"{'='*60}")
        
        test_case = self.load_test_case(file_path, case_id=case_id)
        if not test_case:
            return None
        
        logger.info(f"用例ID: {test_case.get('case_id')}")
        logger.info(f"用例名称: {test_case.get('name')}")
        
        steps = test_case.get('steps', [])
        logger.info(f"步骤数: {len(steps)}")
        
        voice_steps = [s for s in steps if s.get('type', '').startswith('voice')]
        if voice_steps:
            logger.info(f"语音步骤数: {len(voice_steps)}")
            if not self.speech_controller:
                logger.error("❌ 测试用例包含语音步骤，但语音控制器未初始化")
                logger.warning("   语音步骤将失败，请检查阿里云配置")
        
        result, attempts = await self.run_test_with_retry(test_case)
        
        if self.config['executor']['save_results']:
            await self._save_result_to_file(result, file_path, attempts)
        
        self.test_results.append(result)
        
        return result
    
    async def _save_result_to_file(self, result: TestCaseResult, source_file: Path, attempts: List = None):
        """保存测试结果到文件"""
        try:
            results_dir = Path(self.config['paths']['results_dir'])
            results_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            result_file = results_dir / f"{source_file.stem}_{timestamp}.json"
            
            result_dict = result.to_dict()
            if attempts:
                result_dict['attempts'] = [
                    {
                        'attempt': a.get('attempt'),
                        'success': a.get('result', {}).is_success() if a.get('result') else False,
                        'error': a.get('error'),
                        'timestamp': a.get('timestamp')
                    }
                    for a in attempts
                ]
            
            with open(result_file, 'w', encoding='utf-8') as f:
                json.dump(result_dict, f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"结果已保存: {result_file}")
        except Exception as e:
            logger.warning(f"保存结果失败: {e}")
    
    async def run_test_directory(self, test_dir: str, pattern: str = "*.json", 
                                recursive: bool = True, max_concurrent: int = 1) -> List[TestCaseResult]:
        """运行指定目录下的所有测试用例
        
        Args:
            test_dir: 测试用例目录
            pattern: 文件匹配模式
            recursive: 是否递归查找
            max_concurrent: 最大并发数（语音测试建议为1）
        """
        if not self.executor:
            logger.error("执行器未初始化")
            return []
        
        test_path = Path(test_dir)
        
        if not test_path.exists():
            logger.error(f"测试目录不存在: {test_dir}")
            return []
        
        if recursive:
            test_files = list(test_path.rglob(pattern))
        else:
            test_files = list(test_path.glob(pattern))
        
        test_files.sort()
        
        if not test_files:
            logger.warning(f"未找到测试用例文件: {test_dir}/{pattern}")
            return []
        
        logger.info(f"\n{'='*60}")
        logger.info(f"开始批量执行测试用例")
        logger.info(f"目录: {test_dir}")
        logger.info(f"文件数: {len(test_files)}")
        logger.info(f"最大重试次数: {self.max_retry}")
        logger.info(f"{'='*60}")
        
        test_cases = []
        valid_files = []
        failed_files = []
        
        for file_path in test_files:
            try:
                test_case = self.load_test_case(file_path)
                if test_case:
                    test_case = self.validate_and_fix_test_case(test_case, file_path)
                    test_cases.append(test_case)
                    valid_files.append(file_path)
                    logger.info(f"✓ 加载成功: {file_path.name} - {test_case.get('name')} ({len(test_case.get('steps', []))}步骤)")
                else:
                    failed_files.append(file_path)
                    logger.error(f"✗ 加载失败: {file_path.name}")
            except Exception as e:
                failed_files.append(file_path)
                logger.error(f"✗ 加载异常 {file_path.name}: {e}")
        
        if failed_files:
            logger.warning(f"加载失败的测试用例 ({len(failed_files)} 个):")
            for f in failed_files:
                logger.warning(f"  - {f.name}")
        
        if not test_cases:
            logger.error("没有有效的测试用例")
            return []
        
        # 语音测试建议串行执行
        max_concurrent = 1
        
        results = []
        passed_count = 0
        failed_count = 0
        
        for i, (test_case, file_path) in enumerate(zip(test_cases, valid_files)):
            logger.info(f"\n{'#'*60}")
            logger.info(f"执行用例 [{i+1}/{len(test_cases)}]: {file_path.name}")
            logger.info(f"{'#'*60}")
            
            try:
                result = await self.run_test_file_with_retry(file_path)
                if result:
                    results.append(result)
                    if result.is_success():
                        passed_count += 1
                        logger.info(f"✅ 用例通过: {file_path.name}")
                    else:
                        failed_count += 1
                        logger.error(f"❌ 用例失败: {file_path.name}")
                        
                        if self.batch_config.get('stop_on_failure', False):
                            logger.warning("因失败停止，不再执行后续用例")
                            break
                else:
                    failed_count += 1
                    logger.error(f"❌ 用例执行失败: {file_path.name}")
                    
            except Exception as e:
                failed_count += 1
                logger.error(f"❌ 用例执行异常 {file_path.name}: {e}")
                
                error_result = TestCaseResult(
                    case_id=test_case.get('case_id', file_path.stem),
                    case_name=test_case.get('name', file_path.stem),
                    status=ExecutionStatus.ERROR,
                    start_time=datetime.now(),
                    end_time=datetime.now(),
                    duration=0,
                    errors=[{
                        'type': 'execution_error',
                        'message': str(e),
                        'timestamp': datetime.now().isoformat()
                    }],
                    retry_count=0
                )
                results.append(error_result)
                
                if self.batch_config.get('stop_on_failure', False):
                    logger.warning("因失败停止，不再执行后续用例")
                    break
        
        for i, result in enumerate(results):
            if result and self.config['executor']['save_results'] and i < len(valid_files):
                await self._save_result_to_file(result, valid_files[i])
        
        self._print_batch_summary(results, valid_files[:len(results)], passed_count, failed_count)
        
        return results
    
    def _print_batch_summary(self, results: List[TestCaseResult], files: List[Path], 
                              passed_count: int, failed_count: int):
        """打印批量执行摘要"""
        total = len(results)
        passed = passed_count
        failed = failed_count
        
        retry_stats = {
            'total_retries': 0,
            'cases_with_retries': 0,
            'max_retries': 0
        }
        
        for r in results:
            if r and hasattr(r, 'retry_count') and r.retry_count > 0:
                retry_stats['cases_with_retries'] += 1
                retry_stats['total_retries'] += r.retry_count
                retry_stats['max_retries'] = max(retry_stats['max_retries'], r.retry_count)
        
        voice_stats = {
            'total_steps': 0,
            'success_steps': 0,
            'by_type': {}
        }
        
        for r in results:
            if r and hasattr(r, 'voice_stats') and r.voice_stats:
                voice_stats['total_steps'] += r.voice_stats.get('total', 0)
                voice_stats['success_steps'] += r.voice_stats.get('success', 0)
                for step_type, stats in r.voice_stats.get('types', {}).items():
                    if step_type not in voice_stats['by_type']:
                        voice_stats['by_type'][step_type] = {'total': 0, 'success': 0}
                    voice_stats['by_type'][step_type]['total'] += stats.get('total', 0)
                    voice_stats['by_type'][step_type]['success'] += stats.get('success', 0)
        
        logger.info(f"\n{'='*60}")
        logger.info("批量执行完成")
        logger.info(f"{'='*60}")
        logger.info(f"总用例数: {total}")
        logger.info(f"通过: {passed}")
        logger.info(f"失败: {failed}")
        if total > 0:
            logger.info(f"通过率: {passed/total*100:.1f}%")
        
        if retry_stats['total_retries'] > 0:
            logger.info(f"\n--- 重试统计 ---")
            logger.info(f"重试用例数: {retry_stats['cases_with_retries']}")
            logger.info(f"总重试次数: {retry_stats['total_retries']}")
            logger.info(f"最大重试次数: {retry_stats['max_retries']}")
        
        if voice_stats['total_steps'] > 0:
            logger.info(f"\n--- 语音统计 ---")
            logger.info(f"语音步骤: {voice_stats['success_steps']}/{voice_stats['total_steps']} 成功")
            logger.info(f"语音成功率: {voice_stats['success_steps']/voice_stats['total_steps']*100:.1f}%")
        
        if failed > 0:
            logger.info(f"\n失败的用例:")
            for i, (result, file) in enumerate(zip(results, files)):
                if result and not result.is_success():
                    retry_info = f" [重试{result.retry_count}次]" if hasattr(result, 'retry_count') and result.retry_count > 0 else ""
                    logger.info(f"  ❌ {file.name}{retry_info}")
    
    async def run_single_file(self, file_path: str, case_id: str = None) -> Optional[TestCaseResult]:
        """运行单个测试用例文件或指定 case_id 的用例"""
        path = Path(file_path)
        
        if not path.exists():
            logger.error(f"文件不存在: {file_path}")
            return None
        
        if not path.suffix.lower() == '.json':
            logger.error(f"不支持的文件类型: {path.suffix}")
            return None
        
        result = await self.run_test_file_with_retry(path, case_id=case_id)
        
        if result:
            logger.info(f"\n结果摘要:")
            logger.info(f"  状态: {result.status.value if hasattr(result.status, 'value') else result.status}")
            logger.info(f"  重试次数: {result.retry_count}")
            logger.info(f"  耗时: {result.duration:.2f}s")
            logger.info(f"  步骤: {result.success_steps}/{result.total_steps} 成功")
        
        return result
    
    async def review_pending_rules(self, auto_approve: bool = False):
        """审核待处理的规则"""
        if not self.pending_rules:
            logger.info("没有待审核的规则")
            return
        
        logger.info(f"\n{'='*60}")
        logger.info(f"规则审核 - 共 {len(self.pending_rules)} 条待审核规则")
        logger.info(f"{'='*60}")
        
        approved_count = 0
        rejected_count = 0
        
        for rule in self.pending_rules:
            confidence = getattr(rule, 'confidence', 1.0)
            keyword = getattr(rule, 'keyword', str(rule))
            
            if auto_approve and confidence >= self.config['learning']['min_confidence']:
                approved = True
                approved_count += 1
            else:
                approved = confidence >= 0.7
                if approved:
                    approved_count += 1
                else:
                    rejected_count += 1
            
            if approved:
                logger.info(f"  ✅ 规则已通过: {keyword} (置信度: {confidence:.2%})")
                if self.controller and hasattr(self.controller, 'rule_engine'):
                    try:
                        self.controller.rule_engine.add_rule(rule)
                    except Exception as e:
                        logger.warning(f"添加规则失败: {e}")
            else:
                logger.info(f"  ❌ 规则已拒绝: {keyword} (置信度: {confidence:.2%})")
        
        logger.info(f"\n审核完成: 通过 {approved_count} 条, 拒绝 {rejected_count} 条")
        self.pending_rules.clear()
    
    def generate_report(self, output_file: str = None) -> Dict:
        """生成测试报告"""
        if not self.test_results:
            return {'error': '没有测试结果'}
        
        total = len(self.test_results)
        passed = sum(1 for r in self.test_results if r.is_success())
        failed = total - passed
        
        retry_summary = {
            'total_retries': sum(r.retry_count for r in self.test_results if hasattr(r, 'retry_count')),
            'cases_with_retries': sum(1 for r in self.test_results if hasattr(r, 'retry_count') and r.retry_count > 0),
            'max_retries': max((r.retry_count for r in self.test_results if hasattr(r, 'retry_count')), default=0)
        }
        
        voice_total = 0
        voice_success = 0
        voice_types = {}
        for r in self.test_results:
            if hasattr(r, 'voice_stats') and r.voice_stats:
                voice_total += r.voice_stats.get('total', 0)
                voice_success += r.voice_stats.get('success', 0)
                for step_type, stats in r.voice_stats.get('types', {}).items():
                    if step_type not in voice_types:
                        voice_types[step_type] = {'total': 0, 'success': 0}
                    voice_types[step_type]['total'] += stats.get('total', 0)
                    voice_types[step_type]['success'] += stats.get('success', 0)
        
        executor_stats = {}
        if self.executor:
            executor_stats = self.executor.get_statistics()
        
        report = {
            'summary': {
                'total_cases': total,
                'passed': passed,
                'failed': failed,
                'pass_rate': passed / total if total > 0 else 0,
                'total_duration': sum(r.duration for r in self.test_results),
                'execution_time': datetime.now().isoformat(),
                'max_retry': self.max_retry,
                'retry_summary': retry_summary
            },
            'voice_summary': {
                'total_steps': voice_total,
                'success': voice_success,
                'success_rate': voice_success / voice_total if voice_total > 0 else 0,
                'by_type': voice_types
            },
            'executor_stats': executor_stats,
            'results': [r.to_dict() for r in self.test_results]
        }
        
        try:
            if output_file:
                report_path = Path(output_file)
            else:
                reports_dir = Path(self.config['paths']['reports_dir'])
                reports_dir.mkdir(parents=True, exist_ok=True)
                report_path = reports_dir / f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            
            with open(report_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"报告已保存: {report_path}")
        except Exception as e:
            logger.warning(f"保存报告失败: {e}")
        
        return report
    
    def print_summary(self):
        """打印测试摘要"""
        if not self.test_results:
            print("没有测试结果")
            return
        
        total = len(self.test_results)
        passed = sum(1 for r in self.test_results if r.is_success())
        
        retry_cases = sum(1 for r in self.test_results if hasattr(r, 'retry_count') and r.retry_count > 0)
        total_retries = sum(r.retry_count for r in self.test_results if hasattr(r, 'retry_count'))
        
        voice_total = 0
        voice_success = 0
        for r in self.test_results:
            if hasattr(r, 'voice_stats') and r.voice_stats:
                voice_total += r.voice_stats.get('total', 0)
                voice_success += r.voice_stats.get('success', 0)
        
        print("\n" + "=" * 70)
        print("语音测试执行摘要")
        print("=" * 70)
        print(f"总用例数: {total}")
        print(f"通过: {passed}")
        print(f"失败: {total - passed}")
        if total > 0:
            print(f"通过率: {passed/total*100:.1f}%")
        print(f"总耗时: {sum(r.duration for r in self.test_results):.2f}s")
        
        print("\n--- 重试统计 ---")
        print(f"重试用例数: {retry_cases}")
        print(f"总重试次数: {total_retries}")
        
        print("\n--- 语音测试统计 ---")
        print(f"语音步骤总数: {voice_total}")
        print(f"语音成功: {voice_success}")
        if voice_total > 0:
            print(f"语音成功率: {voice_success/voice_total*100:.1f}%")
        print("=" * 70)
    
    async def shutdown(self):
        """关闭框架"""
        logger.info("\n正在关闭语音测试框架...")
        
        if self.executor:
            try:
                self.executor.shutdown()
            except Exception as e:
                logger.warning(f"关闭执行器失败: {e}")
        
        if self.speech_controller:
            try:
                self.speech_controller.close()
            except Exception as e:
                logger.warning(f"关闭语音控制器失败: {e}")
        
        if self.controller:
            try:
                self.controller.shutdown()
            except Exception as e:
                logger.warning(f"关闭控制器失败: {e}")
        
        logger.info("语音测试框架已关闭")


# ============== 示例测试用例生成 ==============
def create_sample_test_cases(output_dir: str = None):
    """创建示例测试用例文件"""
    output_dir = output_dir or 'test_cases'
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    sample_test = {
        "case_id": "SAMPLE_001",
        "name": "示例测试用例 - 等待测试",
        "description": "这是一个示例测试用例，包含等待步骤",
        "steps": [
            {"name": "等待1秒", "type": "wait", "time": 1},
            {"name": "等待2秒", "type": "wait", "time": 2},
            {"name": "检查状态", "type": "check", "condition": "OK"}
        ],
        "expected_results": [
            {"type": "state", "description": "等待完成", "expect": True}
        ]
    }
    
    filepath = output_path / "sample_test.json"
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(sample_test, f, ensure_ascii=False, indent=2)
    logger.info(f"创建示例测试用例: {filepath}")
    
    # 创建语音测试示例
    voice_sample = {
        "case_id": "SAMPLE_002",
        "name": "示例测试用例 - 语音测试",
        "description": "这是一个语音测试示例",
        "steps": [
            {
                "name": "语音输入测试",
                "type": "voice_input",
                "description": "进行语音输入测试",
                "duration": 5,
                "expected_text": "你好"
            },
            {
                "name": "等待响应",
                "type": "wait",
                "time": 2
            }
        ],
        "expected_results": [
            {"type": "state", "description": "语音识别成功", "expect": True}
        ]
    }
    
    voice_filepath = output_path / "voice_sample.json"
    with open(voice_filepath, 'w', encoding='utf-8') as f:
        json.dump(voice_sample, f, ensure_ascii=False, indent=2)
    logger.info(f"创建语音测试示例: {voice_filepath}")


# ============== 命令行入口 ==============
async def main():
    """主程序入口"""
    parser = argparse.ArgumentParser(description='语音测试框架')
    parser.add_argument('-d', '--directory', type=str, default='test_cases',
                        help='测试用例目录')
    parser.add_argument('-f', '--file', type=str,
                        help='单个测试用例文件路径')
    parser.add_argument('-p', '--pattern', type=str, default='*.json',
                        help='文件匹配模式')
    parser.add_argument('-r', '--recursive', action='store_true', default=True,
                        help='递归查找子目录')
    parser.add_argument('--retry', type=int, default=3,
                        help='最大重试次数')
    parser.add_argument('--no-voice', action='store_true',
                        help='禁用语音功能')
    parser.add_argument('--no-ai', action='store_true',
                        help='禁用AI功能')
    parser.add_argument('--sample', action='store_true',
                        help='创建示例测试用例')
    parser.add_argument('--normalize', action='store_true',
                        help='批量转换 step_validation_pairs 为标准 steps 格式')
    parser.add_argument('--no-backup', action='store_true',
                        help='在转换时不创建备份文件')
    parser.add_argument('--report', type=str,
                        help='报告输出路径')
    parser.add_argument('--stop-on-failure', action='store_true',
                        help='用例失败后停止执行')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='详细输出')
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    if args.sample:
        create_sample_test_cases()
        print("✅ 示例测试用例已创建")
        return

    if args.normalize:
        converted = framework.convert_test_directory(
            args.directory,
            pattern=args.pattern,
            recursive=args.recursive,
            backup=not args.no_backup
        )
        print(f"✅ 已转换 {len(converted)} 个文件")
        if converted:
            for f in converted:
                print(f"  - {f}")
        return
    
    # 创建必要的目录
    if CONFIG_AVAILABLE:
        for dir_path in DIR_CONFIG.values():
            dir_path.mkdir(parents=True, exist_ok=True)
    else:
        Path("test_results").mkdir(exist_ok=True)
        Path("reports").mkdir(exist_ok=True)
        Path("test_cases").mkdir(exist_ok=True)
        Path("audio").mkdir(exist_ok=True)
        Path("logs").mkdir(exist_ok=True)
        Path("config").mkdir(exist_ok=True)
    
    framework = VoiceTestFramework(max_retry=args.retry)
    
    if args.stop_on_failure:
        framework.batch_config['stop_on_failure'] = True
    
    try:
        await framework.initialize(
            enable_voice=not args.no_voice,
            enable_ai=not args.no_ai
        )
        
        if args.file:
            result = await framework.run_single_file(args.file)
            if not result or not result.is_success():
                sys.exit(1)
        else:
            results = await framework.run_test_directory(
                test_dir=args.directory,
                pattern=args.pattern,
                recursive=args.recursive
            )
            
            if not results:
                print("❌ 没有找到测试用例")
                sys.exit(1)
            
            failed = [r for r in results if r and not r.is_success()]
            if failed:
                print(f"\n❌ 有 {len(failed)} 个测试失败")
                sys.exit(1)
        
        await framework.review_pending_rules(auto_approve=True)
        framework.print_summary()
        framework.generate_report(output_file=args.report)
        
    except KeyboardInterrupt:
        print("\n⚠️ 用户中断测试")
        sys.exit(1)
    except Exception as e:
        logger.error(f"测试执行失败: {e}")
        traceback.print_exc()
        sys.exit(1)
    finally:
        await framework.shutdown()


if __name__ == "__main__":
    asyncio.run(main())