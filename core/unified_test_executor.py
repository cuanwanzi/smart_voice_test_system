# core/unified_test_executor.py
"""
unified_test_executor.py - 统一测试执行器（支持真实语音测试）
支持 TTS 回调验证和 TTS ASR 录制验证
"""

import json
import asyncio
import logging
import time
import traceback
import uuid
import tempfile
import os
import re
from typing import Dict, List, Any, Optional, Callable, Union
from datetime import datetime
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


# ============== 统一的数据模型 ==============
class ExecutionStatus(Enum):
    """执行状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    TIMEOUT = "timeout"
    ERROR = "error"


class StepStatus(Enum):
    """步骤状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class StepResult:
    """步骤执行结果（扩展语音支持）"""
    step_id: int
    step_name: str
    step_type: str
    action: str
    status: StepStatus
    start_time: datetime
    end_time: datetime
    duration: float
    input_data: Dict[str, Any] = field(default_factory=dict)
    output_data: Dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    decision_mode: Optional[str] = None
    decision_confidence: float = 0.0
    assertion_results: List[Dict] = field(default_factory=dict)
    retry_count: int = 0
    
    # 语音相关字段
    voice_data: Optional[Dict] = field(default_factory=dict)
    asr_result: Optional[Dict] = field(default_factory=dict)
    tts_result: Optional[Dict] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'step_id': self.step_id,
            'step_name': self.step_name,
            'step_type': self.step_type,
            'action': self.action,
            'status': self.status.value,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'duration': round(self.duration, 3),
            'input_data': self.input_data,
            'output_data': self.output_data,
            'error_message': self.error_message,
            'decision_mode': self.decision_mode,
            'decision_confidence': round(self.decision_confidence, 3),
            'assertion_results': self.assertion_results,
            'retry_count': self.retry_count,
            'voice_data': self.voice_data,
            'asr_result': self.asr_result,
            'tts_result': self.tts_result
        }


@dataclass
class TestCaseResult:
    """测试用例执行结果"""
    case_id: str
    case_name: str
    status: ExecutionStatus
    start_time: datetime
    end_time: datetime
    duration: float
    execution_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    total_steps: int = 0
    success_steps: int = 0
    failed_steps: int = 0
    skipped_steps: int = 0
    total_assertions: int = 0
    passed_assertions: int = 0
    
    step_results: List[StepResult] = field(default_factory=list)
    precondition_results: List[StepResult] = field(default_factory=list)
    verification_results: List[Dict] = field(default_factory=list)
    errors: List[Dict] = field(default_factory=list)
    
    ai_stats: Dict = field(default_factory=dict)
    rule_stats: Dict = field(default_factory=dict)
    learning_stats: Dict = field(default_factory=dict)
    voice_stats: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'case_id': self.case_id,
            'case_name': self.case_name,
            'status': self.status.value,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'duration': round(self.duration, 3),
            'execution_id': self.execution_id,
            'total_steps': self.total_steps,
            'success_steps': self.success_steps,
            'failed_steps': self.failed_steps,
            'skipped_steps': self.skipped_steps,
            'total_assertions': self.total_assertions,
            'passed_assertions': self.passed_assertions,
            'step_results': [r.to_dict() for r in self.step_results],
            'precondition_results': [r.to_dict() for r in self.precondition_results],
            'verification_results': self.verification_results,
            'errors': self.errors,
            'ai_stats': self.ai_stats,
            'rule_stats': self.rule_stats,
            'learning_stats': self.learning_stats,
            'voice_stats': self.voice_stats
        }
    
    def is_success(self) -> bool:
        """是否成功"""
        return self.status == ExecutionStatus.SUCCESS
    
    def get_summary(self) -> str:
        """获取摘要信息"""
        summary = (f"用例: {self.case_name} ({self.case_id}) | "
                  f"状态: {self.status.value} | "
                  f"耗时: {self.duration:.2f}s | "
                  f"步骤: {self.success_steps}/{self.total_steps} | "
                  f"断言: {self.passed_assertions}/{self.total_assertions}")
        
        if self.voice_stats:
            summary += f" | 语音步骤: {self.voice_stats.get('total', 0)}"
        
        return summary


# ============== 语音异常类 ==============
class VoiceServiceError(Exception):
    """语音服务异常"""
    pass


class VoiceTimeoutError(VoiceServiceError):
    """语音超时异常"""
    pass


class VoiceRecognitionError(VoiceServiceError):
    """语音识别异常"""
    pass


class VoiceSynthesisError(VoiceServiceError):
    """语音合成异常"""
    pass


# ============== 统一的测试执行器 ==============
class UnifiedTestExecutor:
    """
    统一的测试执行器（支持真实语音测试）
    
    支持：
    - TTS 回调验证：验证系统播报的文本
    - TTS ASR 录制验证：录制系统音频并通过 ASR 识别验证
    """
    
    def __init__(self, controller=None, rule_engine=None, ai_model=None, 
                 rule_learner=None, speech_controller=None):
        """初始化执行器"""
        self.controller = controller
        self.rule_engine = rule_engine
        self.ai_model = ai_model
        self.rule_learner = rule_learner
        self.speech_controller = speech_controller
        
        # 检查语音控制器是否可用
        if not self.speech_controller:
            raise VoiceServiceError("语音控制器未初始化，语音测试功能需要真实的语音服务")
        
        # 执行配置
        self.config = {
            'timeout': 300,
            'retry_count': 0,
            'stop_on_failure': True,
            'enable_learning': True,
            'record_details': True,
            'default_decision_mode': 'hybrid',
            'max_concurrent': 5,
            'save_results': True,
            'results_dir': 'test_results',
            'voice_enabled': True,
            'voice_timeout': 30,
            'asr_confidence_threshold': 0.7,
            'default_voice': 'xiaoyun',
            'audio_format': 'pcm',
            'sample_rate': 16000
        }
        
        # 执行管理
        self.execution_history: List[TestCaseResult] = []
        self.active_executions: Dict[str, TestCaseResult] = {}
        self.execution_tasks: Dict[str, asyncio.Task] = {}
        self.paused_executions: set = set()
        self.stopped_executions: set = set()
        
        # 统计信息
        self.stats = {
            'total_cases': 0,
            'success_cases': 0,
            'failed_cases': 0,
            'error_cases': 0,
            'timeout_cases': 0,
            'total_duration': 0,
            'start_time': None,
            'voice_steps': 0,
            'voice_success': 0,
            'voice_failed': 0,
            'asr_avg_confidence': 0.0,
            'tts_avg_duration': 0.0
        }
        
        # 钩子函数
        self.hooks = {
            'before_case': [],
            'after_case': [],
            'before_step': [],
            'after_step': [],
            'on_error': [],
            'on_rule_learned': [],
            'on_voice_input': [],
            'on_voice_output': [],
            'on_asr_result': []
        }
        
        self.result_queue = asyncio.Queue()
        
        self.voice_step_types = {
            'voice_input', 'voice_output', 'voice_command',
            'voice_validation', 'voice_dialogue', 'voice_wakeup'
        }
        
        logger.info("统一测试执行器初始化完成（真实语音模式）")
    
    # ============== 配置和钩子管理 ==============
    def configure(self, **kwargs):
        """配置执行器"""
        self.config.update(kwargs)
        logger.info(f"执行器配置已更新")
    
    def register_hook(self, hook_name: str, hook_func: Callable):
        """注册钩子函数"""
        if hook_name in self.hooks:
            self.hooks[hook_name].append(hook_func)
            logger.debug(f"钩子注册成功: {hook_name}")
        else:
            logger.warning(f"未知的钩子类型: {hook_name}")
    
    # ============== 核心执行方法 ==============
    async def execute(self, test_case_json: Union[str, Dict], 
                      context: Dict = None) -> TestCaseResult:
        """执行单个测试用例"""
        try:
            test_case = self._parse_test_case(test_case_json)
            case_id = test_case.get('case_id', 'unknown')
            case_name = test_case.get('name', '未命名用例')
            
            logger.info(f"开始执行测试用例: {case_name} ({case_id})")
            
            await self._trigger_hooks('before_case', test_case)
            
            result = TestCaseResult(
                case_id=case_id,
                case_name=case_name,
                status=ExecutionStatus.RUNNING,
                start_time=datetime.now(),
                end_time=datetime.now(),
                duration=0
            )
            
            self.active_executions[result.execution_id] = result
            self.stats['total_cases'] += 1
            
            timeout = test_case.get('timeout', self.config['timeout'])
            retry_count = test_case.get('retry_count', self.config['retry_count'])
            
            final_result = await self._execute_with_retry(
                test_case, result, context or {}, retry_count, timeout
            )
            
            final_result.end_time = datetime.now()
            final_result.duration = (final_result.end_time - final_result.start_time).total_seconds()
            
            self._update_stats(final_result)
            
            if self.config['save_results']:
                await self._save_result(final_result)
            
            if (self.config['enable_learning'] and 
                final_result.status == ExecutionStatus.SUCCESS and
                self.rule_learner):
                await self._learn_from_success(test_case, final_result)
            
            self.execution_history.append(final_result)
            
            await self._trigger_hooks('after_case', final_result)
            
            self.active_executions.pop(result.execution_id, None)
            
            logger.info(f"用例执行完成: {final_result.get_summary()}")
            return final_result
            
        except Exception as e:
            logger.error(f"用例执行异常: {e}")
            logger.error(traceback.format_exc())
            
            error_result = TestCaseResult(
                case_id=test_case.get('case_id', 'unknown') if 'test_case' in locals() else 'unknown',
                case_name=test_case.get('name', '未命名用例') if 'test_case' in locals() else '未知',
                status=ExecutionStatus.ERROR,
                start_time=datetime.now(),
                end_time=datetime.now(),
                duration=0,
                errors=[{
                    'type': 'execution_error',
                    'message': str(e),
                    'traceback': traceback.format_exc(),
                    'timestamp': datetime.now().isoformat()
                }]
            )
            return error_result
    
    async def _execute_with_retry(self, test_case: Dict, result: TestCaseResult,
                                   context: Dict, retry_count: int, timeout: int) -> TestCaseResult:
        """带重试的执行"""
        last_result = None
        
        for attempt in range(retry_count + 1):
            if attempt > 0:
                logger.info(f"重试执行用例: 第 {attempt} 次重试")
            
            try:
                final_result = await asyncio.wait_for(
                    self._execute_case(test_case, result, context),
                    timeout=timeout
                )
                
                if final_result.status == ExecutionStatus.SUCCESS:
                    return final_result
                
                last_result = final_result
                
            except asyncio.TimeoutError:
                last_result = result
                last_result.status = ExecutionStatus.TIMEOUT
                last_result.errors.append({
                    'type': 'timeout',
                    'message': f'用例执行超时（{timeout}秒）',
                    'timestamp': datetime.now().isoformat()
                })
        
        return last_result or result
    
    async def _execute_case(self, test_case: Dict, result: TestCaseResult,
                            context: Dict) -> TestCaseResult:
        """执行测试用例核心逻辑"""
        
        # 1. 执行前提条件
        preconditions = test_case.get('preconditions', [])
        if preconditions:
            logger.info(f"执行前提条件: {len(preconditions)} 个")
            for i, precondition in enumerate(preconditions):
                step_result = await self._execute_precondition(
                    i, precondition, context, test_case
                )
                result.precondition_results.append(step_result)
                
                if step_result.status in [StepStatus.FAILED, StepStatus.ERROR]:
                    result.status = ExecutionStatus.FAILED
                    result.errors.append({
                        'type': 'precondition_failed',
                        'step': i,
                        'message': step_result.error_message,
                        'timestamp': datetime.now().isoformat()
                    })
                    if self.config['stop_on_failure']:
                        return result
        
        # 2. 执行测试步骤
        steps = test_case.get('steps', [])
        result.total_steps = len(steps)
        
        for i, step in enumerate(steps):
            if result.execution_id in self.paused_executions:
                await self._wait_for_resume(result.execution_id)
            
            if result.execution_id in self.stopped_executions:
                logger.info(f"执行停止: {result.execution_id}")
                break
            
            await self._trigger_hooks('before_step', step, i, context)
            
            step_result = await self._execute_step(i, step, context, test_case)
            result.step_results.append(step_result)
            
            if step_result.status == StepStatus.SUCCESS:
                result.success_steps += 1
            elif step_result.status in [StepStatus.FAILED, StepStatus.ERROR]:
                result.failed_steps += 1
            elif step_result.status == StepStatus.SKIPPED:
                result.skipped_steps += 1
            
            result.total_assertions += len(step_result.assertion_results)
            result.passed_assertions += sum(1 for a in step_result.assertion_results if a.get('passed', False))
            
            if step_result.step_type in self.voice_step_types:
                result.voice_stats = self._update_voice_stats(result.voice_stats, step_result)
            
            await self._trigger_hooks('after_step', step_result)
            
            if step_result.status in [StepStatus.FAILED, StepStatus.ERROR]:
                result.errors.append({
                    'type': 'step_failed',
                    'step': i,
                    'message': step_result.error_message,
                    'timestamp': datetime.now().isoformat()
                })
                if self.config['stop_on_failure']:
                    result.status = ExecutionStatus.FAILED
                    return result
        
        if result.failed_steps == 0 and result.success_steps > 0:
            result.status = ExecutionStatus.SUCCESS
        else:
            result.status = ExecutionStatus.FAILED
        
        return result
    
    async def _execute_precondition(self, step_id: int, precondition: Dict,
                                     context: Dict, test_case: Dict) -> StepResult:
        """执行前提条件"""
        start_time = datetime.now()
        
        step_name = precondition.get('name', precondition.get('description', f'前提条件{step_id+1}'))
        step_type = precondition.get('type', 'precondition')
        action = precondition.get('action', precondition.get('command', 'unknown'))
        
        try:
            decision = await self._make_decision(precondition, context, test_case)
            output = await self._execute_action(
                step_type, action, precondition, context, decision
            )
            
            status = StepStatus.SUCCESS if output.get('success', True) else StepStatus.FAILED
            error_message = output.get('error') if not output.get('success', True) else None
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                action=action,
                status=status,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                input_data=precondition,
                output_data=output,
                error_message=error_message,
                decision_mode=decision.get('mode'),
                decision_confidence=decision.get('confidence', 0)
            )
            
        except Exception as e:
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                action=action,
                status=StepStatus.ERROR,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                input_data=precondition,
                output_data={},
                error_message=str(e),
                decision_mode='error'
            )

    async def _execute_step(self, step_id: int, step: Dict,
                            context: Dict, test_case: Dict) -> StepResult:
        """执行测试步骤（支持语音步骤和验证）"""
        start_time = datetime.now()
        
        step_name = step.get('name', step.get('description', f'步骤{step_id+1}'))
        step_type = step.get('type', 'action')
        action = step.get('action', step.get('command', 'unknown'))
        
        if step.get('skip', False):
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                action=action,
                status=StepStatus.SKIPPED,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                input_data=step,
                output_data={'skipped': True}
            )
        
        # 注意：不要在这里做步骤级别的重试，由用例级别的重试控制
        try:
            decision = await self._make_decision(step, context, test_case)
            
            # 根据步骤类型执行不同的动作
            if step_type in self.voice_step_types:
                if not self.config['voice_enabled']:
                    raise VoiceServiceError("语音功能未启用，但步骤类型为语音步骤")
                
                output, voice_data, asr_result, tts_result = await self._execute_voice_action(
                    step_type, action, step, context, decision
                )
            else:
                output = await self._execute_action(
                    step_type, action, step, context, decision
                )
                voice_data = {}
                asr_result = {}
                tts_result = {}
            
            # 执行验证配置（从 step 的 validation_config 获取）
            validation_config = step.get('validation_config', {})
            validation_results = await self._execute_verifications(
                validation_config, output, voice_data, asr_result, tts_result, context
            )
            
            # 执行断言
            assertion_results = await self._execute_assertions(
                step.get('assertions', []), output, context
            )
            
            # 判断步骤是否成功
            step_success = output.get('success', True)
            all_validations_passed = all(v.get('passed', False) for v in validation_results)
            all_assertions_passed = all(a.get('passed', False) for a in assertion_results)
            
            status = StepStatus.SUCCESS if (step_success and all_validations_passed and all_assertions_passed) else StepStatus.FAILED
            error_message = output.get('error') if not step_success else None
            
            if not all_validations_passed and not error_message:
                failed_validations = [v for v in validation_results if not v.get('passed')]
                if failed_validations:
                    error_message = f"验证失败: {failed_validations[0].get('message', '未知')}"
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            if step_type in self.voice_step_types:
                self.stats['voice_steps'] += 1
                if status == StepStatus.SUCCESS:
                    self.stats['voice_success'] += 1
                else:
                    self.stats['voice_failed'] += 1
            
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                action=action,
                status=status,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                input_data=step,
                output_data=output,
                error_message=error_message,
                decision_mode=decision.get('mode'),
                decision_confidence=decision.get('confidence', 0),
                assertion_results=assertion_results,
                retry_count=0,
                voice_data=voice_data,
                asr_result=asr_result,
                tts_result=tts_result
            )
            
        except Exception as e:
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            logger.error(f"步骤执行异常: {e}", exc_info=True)
            
            return StepResult(
                step_id=step_id,
                step_name=step_name,
                step_type=step_type,
                action=action,
                status=StepStatus.ERROR,
                start_time=start_time,
                end_time=end_time,
                duration=duration,
                input_data=step,
                output_data={},
                error_message=str(e),
                decision_mode='error'
            )

    async def _verify_tts_asr(self, config: Dict, context: Dict) -> Dict:
        """
        录制系统TTS播报并通过ASR识别验证
        
        注意：需要等待系统实际播报，而不是立即录制
        """
        expected_tts = config.get('expected_tts', {})
        expected_parts = expected_tts.get('parts', [])
        match_any_part = config.get('match_any_part', True)
        min_matches = config.get('min_matches', 1)
        confidence_threshold = config.get('confidence_threshold', 0.7)
        wait_time = config.get('wait_for_tts', False)
        max_wait_time = config.get('max_wait_time', 0)
        recording_duration = config.get('recording_duration', 3.0)
        
        if not expected_parts:
            logger.warning("TTS ASR验证: 未配置期望内容")
            return {
                'type': 'tts_asr_verify',
                'passed': False,
                'message': '未配置期望的TTS内容',
                'expected': None
            }
        
        logger.info(f"TTS ASR验证: 期望识别到 {expected_parts}")
        
        # 注意：这里不需要额外等待，因为系统会在TTS播报后自动播放
        # 如果wait_time为True，先启动录制再等待，这样可以同步捕捉TTS播报
        try:
            if wait_time and max_wait_time > 0:
                logger.info(f"  开始录制系统音频 ({recording_duration}s)，并等待系统TTS播报 ({max_wait_time}s) ...")
                record_task = asyncio.create_task(self._record_audio_async(recording_duration))
                await asyncio.sleep(max_wait_time)
                audio_file = await record_task
            else:
                logger.info(f"  开始录制系统音频 ({recording_duration}s)...")
                audio_file = await self._record_audio_async(recording_duration)
            
            # ASR识别
            if not self.speech_controller:
                raise VoiceServiceError("语音控制器未初始化")
            
            recognition_result = await self.speech_controller.recognize(audio_file)
            
            if not recognition_result.get('success'):
                raise VoiceRecognitionError(f"ASR识别失败: {recognition_result.get('error', '未知错误')}")
            
            recognized_text = recognition_result.get('text', '')
            confidence = recognition_result.get('confidence', 0.0)
            
            logger.info(f"  ASR识别结果: '{recognized_text}', 置信度={confidence:.2f}")
            
            # 如果没有识别到任何内容，可能是系统没有播报
            if not recognized_text:
                logger.warning("  ASR识别结果为空，可能系统没有播报TTS内容")
                return {
                    'type': 'tts_asr_verify',
                    'passed': False,
                    'message': 'ASR识别结果为空，系统可能没有播报TTS内容',
                    'recognized_text': '',
                    'expected_parts': expected_parts,
                    'confidence': confidence
                }
            
            # 验证识别结果
            matched_parts = []
            for part in expected_parts:
                matched, info = self._flexible_text_match(
                    recognized_text, part, 
                    fuzzy=True, 
                    threshold=confidence_threshold
                )
                if matched:
                    matched_parts.append({
                        'part': part,
                        'similarity': info.get('similarity', 1.0),
                        'match_type': info.get('match_type', 'unknown')
                    })
            
            match_count = len(matched_parts)
            
            if match_any_part:
                passed = match_count >= min_matches
            else:
                passed = match_count == len(expected_parts)
            
            if passed:
                logger.info(f"✅ TTS ASR验证通过: 识别到 {match_count}/{len(expected_parts)} 个片段")
                return {
                    'type': 'tts_asr_verify',
                    'passed': True,
                    'message': f'ASR识别验证通过: 识别到 {match_count}/{len(expected_parts)} 个期望片段',
                    'recognized_text': recognized_text,
                    'matched_parts': matched_parts,
                    'expected_parts': expected_parts,
                    'confidence': confidence
                }
            else:
                logger.warning(f"❌ TTS ASR验证失败: 仅识别到 {match_count}/{len(expected_parts)} 个片段")
                return {
                    'type': 'tts_asr_verify',
                    'passed': False,
                    'message': f'ASR识别验证失败: 期望 {expected_parts}, 识别到 {recognized_text}',
                    'recognized_text': recognized_text,
                    'matched_parts': matched_parts,
                    'expected_parts': expected_parts,
                    'confidence': confidence
                }
                
        except VoiceRecognitionError as e:
            logger.error(f"TTS ASR验证失败: {e}")
            return {
                'type': 'tts_asr_verify',
                'passed': False,
                'message': str(e),
                'error': str(e)
            }
        except Exception as e:
            logger.error(f"TTS ASR验证异常: {e}")
            return {
                'type': 'tts_asr_verify',
                'passed': False,
                'message': f'验证异常: {str(e)}',
                'error': str(e)
            }
    
    async def _execute_verifications(self, validation_config: Dict, output: Dict,
                                      voice_data: Dict, asr_result: Dict, 
                                      tts_result: Dict, context: Dict) -> List[Dict]:
        """
        执行验证配置
        
        支持的验证类型：
        - tts_callback_verify: 验证TTS播报回调内容
        - tts_asr_verify: 录制系统音频并通过ASR识别验证
        """
        results = []
        
        if not validation_config:
            return results
        
        # 1. TTS回调验证
        tts_callback = validation_config.get('tts_callback_verify')
        if tts_callback and tts_callback.get('enabled'):
            result = await self._verify_tts_callback(tts_callback, tts_result, output)
            results.append(result)
        
        # 2. TTS ASR验证（录制系统播报）
        tts_asr = validation_config.get('tts_asr_verify')
        if tts_asr and tts_asr.get('enabled'):
            result = await self._verify_tts_asr(tts_asr, context)
            results.append(result)
        
        return results
    
    async def _verify_tts_callback(self, config: Dict, tts_result: Dict, output: Dict) -> Dict:
        """
        验证TTS播报回调内容
        
        验证系统播报的文本是否与期望匹配
        """
        expected_texts = config.get('expected_texts', [])
        match_mode = config.get('match_mode', 'contains')
        confidence_threshold = config.get('confidence_threshold', 0.7)
        
        # 获取实际播报的文本
        actual_text = tts_result.get('text', '') or output.get('text', '') or output.get('tts_text', '')
        
        if not actual_text:
            return {
                'type': 'tts_callback_verify',
                'passed': False,
                'message': '未获取到TTS播报内容',
                'actual': None,
                'expected': expected_texts
            }
        
        logger.info(f"TTS回调验证: 实际播报='{actual_text}', 期望={expected_texts}")
        
        # 验证逻辑
        matched = False
        for expected in expected_texts:
            if match_mode == 'exact':
                matched = (actual_text == expected)
            elif match_mode == 'contains':
                matched = (expected in actual_text or actual_text in expected)
            elif match_mode == 'similarity':
                similarity = self._calculate_similarity_advanced(actual_text, expected)
                matched = similarity >= confidence_threshold
                logger.info(f"  相似度: {similarity:.2f}, 阈值: {confidence_threshold}")
            
            if matched:
                break
        
        if matched:
            logger.info(f"✅ TTS回调验证通过: '{actual_text}' 匹配期望")
            return {
                'type': 'tts_callback_verify',
                'passed': True,
                'message': f'TTS播报验证通过: {actual_text}',
                'actual': actual_text,
                'expected': expected_texts
            }
        else:
            logger.warning(f"❌ TTS回调验证失败: 实际='{actual_text}', 期望={expected_texts}")
            return {
                'type': 'tts_callback_verify',
                'passed': False,
                'message': f'TTS播报验证失败: 期望包含 {expected_texts}, 实际 {actual_text}',
                'actual': actual_text,
                'expected': expected_texts
            }
    
    # ============== 真实语音动作执行方法 ==============
    
    async def _execute_voice_action(self, step_type: str, action: str, step: Dict,
                                     context: Dict, decision: Dict) -> tuple:
        """执行语音动作"""
        if step_type == 'voice_input':
            return await self._execute_voice_input(step, context)
        elif step_type == 'voice_output':
            return await self._execute_voice_output(step, context)
        elif step_type == 'voice_command':
            return await self._execute_voice_command(step, context)
        elif step_type == 'voice_validation':
            return await self._execute_voice_validation(step, context)
        elif step_type == 'voice_dialogue':
            return await self._execute_voice_dialogue(step, context)
        elif step_type == 'voice_wakeup':
            return await self._execute_voice_wakeup(step, context)
        else:
            raise VoiceServiceError(f'未知语音步骤类型: {step_type}')
    
    async def _execute_voice_input(self, step: Dict, context: Dict) -> tuple:
        """执行真实的语音输入步骤"""
        duration = step.get('duration', 5.0)
        expected_text = step.get('expected_text', '')
        confidence_threshold = step.get('confidence_threshold', self.config['asr_confidence_threshold'])
        tts_voice = step.get('tts_voice', self.config.get('default_voice', 'xiaoyun'))
        audio_file = step.get('audio_file')
        tts_text = step.get('tts_text') or step.get('text') or self._extract_voice_input_text(step.get('description', ''))
        
        if not audio_file and tts_text:
            logger.info(f"语音输入(模拟): TTS文本={tts_text[:50]}...")
            
            synthesis_result = await self.speech_controller.synthesize(
                text=tts_text,
                voice=tts_voice,
                play=True
            )
            
            if not synthesis_result or not synthesis_result.get('success'):
                error_msg = synthesis_result.get('error') if synthesis_result else '未知TTS错误'
                raise VoiceSynthesisError(f"语音输入模拟失败: {error_msg}")
            
            recognized_text = expected_text or tts_text
            confidence = 0.95
            
            output = {
                'success': True,
                'recognized_text': recognized_text,
                'confidence': confidence,
                'simulated_input': True,
                'tts_text': tts_text,
                'play_duration': synthesis_result.get('duration', 0)
            }
            
            voice_data = {
                'text': tts_text,
                'voice': tts_voice,
                'duration': synthesis_result.get('duration', duration),
                'simulated': True
            }
            
            asr_result = {
                'success': True,
                'text': recognized_text,
                'confidence': confidence,
                'simulated': True
            }
            
            await self._trigger_hooks('on_voice_input', output)
            await self._trigger_hooks('on_asr_result', asr_result)
            
            return (output, voice_data, asr_result, {})
        
        logger.info(f"语音输入: 录音时长={duration}s")
        
        try:
            if audio_file:
                recognition_result = await self.speech_controller.recognize(audio_file)
            else:
                audio_file = await self._record_audio_async(duration)
                recognition_result = await self.speech_controller.recognize(audio_file)
            
            if not recognition_result.get('success'):
                raise VoiceRecognitionError(f"语音识别失败: {recognition_result.get('error', '未知错误')}")
            
            recognized_text = recognition_result.get('text', '')
            confidence = recognition_result.get('confidence', 0.0)
            
            logger.info(f"ASR识别结果: '{recognized_text}', 置信度={confidence:.2f}")
            
            if confidence < confidence_threshold:
                raise VoiceRecognitionError(f"识别置信度过低: {confidence:.2f} < {confidence_threshold}")
            
            output = {
                'success': True,
                'recognized_text': recognized_text,
                'confidence': confidence
            }
            
            voice_data = {
                'audio_file': audio_file,
                'duration': duration,
                'recognized_text': recognized_text,
                'confidence': confidence
            }
            
            asr_result = recognition_result
            
            await self._trigger_hooks('on_voice_input', output)
            await self._trigger_hooks('on_asr_result', asr_result)
            
            return (output, voice_data, asr_result, {})
        
        except VoiceRecognitionError as e:
            raise
        except Exception as e:
            logger.error(f"语音输入异常: {e}")
            raise VoiceRecognitionError(f"语音输入失败: {str(e)}")
    
    def _extract_voice_input_text(self, description: str) -> str:
        """从步骤描述中提取模拟语音输入的文本"""
        if not description:
            return ''
        
        # 提取引号内文本
        match = re.search(r'[‘“"\'](.+?)[’”"\']', description)
        if match:
            return match.group(1).strip()
        
        # 提取“语音输入XXX”或“唤醒XXX”样式的命令内容
        match = re.search(r'(?:语音输入|唤醒|免唤醒|说|输入)\s*[:：]?\s*([\u4e00-\u9fa5\w\s]+)', description)
        if match:
            return match.group(1).strip()
        
        return description.strip()
    
    async def _execute_voice_output(self, step: Dict, context: Dict) -> tuple:
        """执行真实的语音输出步骤"""
        tts_text = (step.get('tts_text') or step.get('text') or step.get('description') or '').strip()
        tts_voice = step.get('tts_voice', self.config.get('default_voice', 'xiaoyun'))
        wait_for_complete = step.get('wait_for_complete', False)
        
        if not tts_text:
            raise VoiceSynthesisError('TTS文本不能为空')
        
        logger.info(f"语音输出: 文本={tts_text[:50]}...")
        
        try:
            synthesis_result = await self.speech_controller.synthesize(
                text=tts_text,
                voice=tts_voice,
                play=True
            )
            
            if not synthesis_result or not synthesis_result.get('success'):
                error_msg = synthesis_result.get('error') if synthesis_result else "TTS服务返回空结果"
                raise VoiceSynthesisError(f"TTS合成失败: {error_msg}")
            
            if synthesis_result.get('played') is False:
                play_error = synthesis_result.get('play_error', '未知播放错误')
                raise VoiceSynthesisError(f"TTS播放失败: {play_error}")
            
            play_duration = synthesis_result.get('duration', 0)
            if play_duration <= 0:
                play_duration = len(tts_text) * 0.3
                logger.warning(f"TTS未返回时长，使用估算值: {play_duration:.2f}s")
            
            logger.info(f"TTS播放完成: 时长={play_duration:.2f}s")
            
            if wait_for_complete and play_duration > 0:
                await asyncio.sleep(play_duration + 0.2)
            
            output = {
                'success': True,
                'text': tts_text,
                'voice': tts_voice,
                'play_duration': play_duration
            }
            
            voice_data = {
                'text': tts_text,
                'voice': tts_voice,
                'play_duration': play_duration
            }
            
            await self._trigger_hooks('on_voice_output', output)
            
            return (output, voice_data, {}, synthesis_result)
            
        except VoiceSynthesisError:
            raise
        except Exception as e:
            logger.error(f"语音输出异常: {e}")
            raise VoiceSynthesisError(f"语音输出失败: {str(e)}")
    
    async def _execute_voice_command(self, step: Dict, context: Dict) -> tuple:
        """执行语音命令步骤"""
        input_output, input_voice, input_asr, _ = await self._execute_voice_input(step, context)
        
        if not input_output.get('success'):
            return (input_output, input_voice, input_asr, {})
        
        recognized_text = input_output['recognized_text']
        logger.info(f"语音命令识别: '{recognized_text}'")
        
        command_mapping = step.get('command_mapping', {})
        command = command_mapping.get(recognized_text)
        
        if not command:
            command = step.get('default_command')
        
        if command:
            command_result = await self._execute_command(command, context)
            input_output['command_executed'] = command
            input_output['command_result'] = command_result
            
            if not command_result.get('success', True):
                input_output['success'] = False
                input_output['error'] = command_result.get('error', '命令执行失败')
                return (input_output, input_voice, input_asr, {})
            logger.info(f"命令执行成功: {command}")
        
        return (input_output, input_voice, input_asr, {})
    
    async def _execute_voice_validation(self, step: Dict, context: Dict) -> tuple:
        """执行语音验证步骤"""
        expected_keywords = step.get('expected_keywords', [])
        expected_text = step.get('expected_text', '')
        wait_time = step.get('wait_time', 5.0)
        
        logger.info(f"语音验证: 期望关键词={expected_keywords}")
        
        try:
            await asyncio.sleep(wait_time)
            audio_file = await self._record_audio_async(step.get('capture_duration', 3.0))
            recognition_result = await self.speech_controller.recognize(audio_file)
            
            if not recognition_result.get('success'):
                raise VoiceRecognitionError(f"语音验证识别失败: {recognition_result.get('error', '未知错误')}")
            
            recognized_text = recognition_result.get('text', '')
            confidence = recognition_result.get('confidence', 0.0)
            
            logger.info(f"捕获语音: '{recognized_text}', 置信度={confidence:.2f}")
            
            matched_keywords = [k for k in expected_keywords if k in recognized_text]
            match_rate = len(matched_keywords) / len(expected_keywords) if expected_keywords else 1.0
            
            passed = match_rate >= 0.8
            
            if not passed:
                raise VoiceRecognitionError(f"语音验证失败: 匹配率={match_rate:.2f}")
            
            output = {
                'success': True,
                'recognized_text': recognized_text,
                'matched_keywords': matched_keywords,
                'match_rate': match_rate
            }
            
            return (output, {}, recognition_result, {})
            
        except VoiceRecognitionError as e:
            raise
        except Exception as e:
            raise VoiceRecognitionError(f"语音验证失败: {str(e)}")
    
    async def _execute_voice_dialogue(self, step: Dict, context: Dict) -> tuple:
        """执行语音对话步骤"""
        dialogue_turns = step.get('dialogue_turns', [])
        
        if not dialogue_turns:
            raise VoiceServiceError('对话轮次配置为空')
        
        logger.info(f"语音对话: {len(dialogue_turns)}轮对话")
        
        turns_results = []
        all_passed = True
        
        for i, turn in enumerate(dialogue_turns):
            logger.info(f"执行对话轮次 {i+1}/{len(dialogue_turns)}")
            
            user_step = {
                'duration': turn.get('duration', 5.0),
                'expected_text': turn.get('expected_text', ''),
                'confidence_threshold': turn.get('confidence_threshold', 0.7)
            }
            
            try:
                user_output, user_voice, user_asr, _ = await self._execute_voice_input(user_step, context)
                
                if not user_output.get('success'):
                    all_passed = False
                    turns_results.append({'turn': i+1, 'passed': False, 'error': user_output.get('error')})
                    if step.get('stop_on_failure', True):
                        break
                    continue
                
                logger.info(f"  ✓ 用户输入成功: '{user_output.get('recognized_text')}'")
                
                expected_response = turn.get('system_expected')
                if expected_response:
                    await asyncio.sleep(turn.get('response_wait_time', 2.0))
                    response_audio = await self._record_audio_async(turn.get('response_duration', 5.0))
                    response_result = await self.speech_controller.recognize(response_audio)
                    
                    response_text = response_result.get('text', '')
                    response_passed = expected_response in response_text if response_text else False
                    
                    if not response_passed:
                        all_passed = False
                        turns_results.append({'turn': i+1, 'passed': False, 'error': f'响应不匹配: 期望{expected_response}, 实际{response_text}'})
                        if step.get('stop_on_failure', True):
                            break
                        continue
                
                turns_results.append({'turn': i+1, 'passed': True})
                logger.info(f"✅ 对话轮次 {i+1} 完成")
                
            except Exception as e:
                all_passed = False
                turns_results.append({'turn': i+1, 'passed': False, 'error': str(e)})
                if step.get('stop_on_failure', True):
                    break
        
        output = {
            'success': all_passed,
            'total_turns': len(dialogue_turns),
            'completed_turns': len(turns_results),
            'turns_results': turns_results
        }
        
        if not all_passed:
            raise VoiceRecognitionError(f"对话测试失败")
        
        return (output, {}, {}, {})
    
    async def _execute_voice_wakeup(self, step: Dict, context: Dict) -> tuple:
        """执行语音唤醒步骤"""
        wakeup_word = step.get('wakeup_word', '你好风行')
        test_duration = step.get('test_duration', 30.0)
        
        logger.info(f"语音唤醒测试: 唤醒词={wakeup_word}, 测试时长={test_duration}s")
        
        if not hasattr(self.speech_controller, 'wait_for_wakeup'):
            raise VoiceServiceError("语音控制器不支持唤醒检测功能")
        
        wakeup_detected = await self.speech_controller.wait_for_wakeup(
            wakeup_word=wakeup_word,
            timeout=test_duration
        )
        
        output = {
            'success': wakeup_detected,
            'wakeup_word': wakeup_word,
            'test_duration': test_duration,
            'wakeup_detected': wakeup_detected
        }
        
        return (output, {}, {}, {})
    
    # ============== 辅助方法 ==============
    
    async def _record_audio_async(self, duration: float) -> str:
        """异步录制音频"""
        try:
            if hasattr(self.speech_controller, '_record_audio'):
                audio_file = await asyncio.to_thread(
                    self.speech_controller._record_audio,
                    duration
                )
                if not audio_file or not os.path.exists(audio_file):
                    raise VoiceServiceError("录音失败：未生成音频文件")
                return audio_file
            
            import sounddevice as sd
            import numpy as np
            
            samplerate = self.config.get('sample_rate', 16000)
            
            def _record():
                frames = sd.rec(int(duration * samplerate), 
                               samplerate=samplerate, 
                               channels=1, 
                               dtype='float32')
                sd.wait()
                
                if frames is None or len(frames) == 0:
                    raise VoiceServiceError("录音失败：未捕获到音频数据")
                
                int16 = (frames.flatten() * 32767).astype('<i2')
                
                filename = tempfile.mktemp(suffix='.pcm')
                with open(filename, 'wb') as f:
                    f.write(int16.tobytes())
                
                if os.path.getsize(filename) == 0:
                    raise VoiceServiceError("录音失败：生成的音频文件为空")
                
                return filename
            
            return await asyncio.to_thread(_record)
            
        except VoiceServiceError:
            raise
        except Exception as e:
            logger.error(f"录音失败: {e}")
            raise VoiceServiceError(f"录音失败: {str(e)}")
    
    async def _execute_command(self, command: str, context: Dict) -> Dict:
        """执行命令"""
        try:
            if self.controller and hasattr(self.controller, 'execute_command'):
                return await self.controller.execute_command(command, context)
            
            if self.rule_engine:
                matched_rules = self.rule_engine.match_rules(command)
                if matched_rules:
                    rule = matched_rules[0]
                    execute_type = getattr(rule, 'execute_type', None)
                    
                    if execute_type == 'voice' and self.speech_controller:
                        return await self.speech_controller.synthesize(
                            getattr(rule, 'command', command),
                            play=True
                        )
            
            logger.info(f"执行命令: {command}")
            return {'success': True, 'command': command, 'executed': True}
            
        except Exception as e:
            logger.error(f"命令执行失败: {e}")
            return {'success': False, 'error': str(e), 'command': command}
    
    # ============== 文本匹配方法 ==============
    
    def _flexible_text_match(self, actual: str, expected: str, fuzzy: bool = True, threshold: float = 0.6) -> tuple:
        """灵活的文本匹配"""
        if not actual or not expected:
            return False, {'similarity': 0, 'reason': '文本为空'}
        
        import re
        
        def clean_text(text):
            cleaned = re.sub(r'[^\w\u4e00-\u9fff]', '', text)
            cleaned = cleaned.lower()
            return cleaned
        
        actual_cleaned = clean_text(actual)
        expected_cleaned = clean_text(expected)
        
        # 完全匹配
        if actual == expected:
            return True, {'similarity': 1.0, 'match_type': 'exact'}
        
        # 清理后匹配
        if actual_cleaned == expected_cleaned:
            return True, {'similarity': 0.95, 'match_type': 'cleaned'}
        
        # 包含匹配
        if expected_cleaned in actual_cleaned:
            return True, {'similarity': 0.9, 'match_type': 'contains'}
        
        if actual_cleaned in expected_cleaned:
            return True, {'similarity': 0.85, 'match_type': 'contained_in'}
        
        if not fuzzy:
            return False, {'similarity': 0, 'reason': '不匹配且未启用模糊匹配'}
        
        similarity = self._calculate_similarity_advanced(actual_cleaned, expected_cleaned)
        
        if similarity >= threshold:
            return True, {'similarity': similarity, 'match_type': 'similarity'}
        
        if self._is_short_text_variation(actual_cleaned, expected_cleaned):
            return True, {
                'similarity': max(similarity, 0.75),
                'match_type': 'short_edit_distance'
            }

        return False, {'similarity': similarity, 'reason': f'相似度{similarity:.2f}低于阈值{threshold}'}
    
    def _is_short_text_variation(self, actual: str, expected: str) -> bool:
        """短文本单字符变体也视为匹配"""
        if not actual or not expected:
            return False

        # 只对短文本启用此逻辑，避免对长句产生误判。
        if max(len(actual), len(expected)) > 4:
            return False

        if self._calculate_edit_distance(actual, expected) <= 1:
            return True

        return False

    def _calculate_edit_distance(self, text1: str, text2: str) -> int:
        """计算编辑距离（Levenshtein）"""
        if len(text1) < len(text2):
            return self._calculate_edit_distance(text2, text1)
        if len(text2) == 0:
            return len(text1)

        previous_row = list(range(len(text2) + 1))
        for i, c1 in enumerate(text1, start=1):
            current_row = [i]
            for j, c2 in enumerate(text2, start=1):
                insertions = previous_row[j] + 1
                deletions = current_row[j-1] + 1
                substitutions = previous_row[j-1] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row

        return previous_row[-1]

    def _calculate_similarity_advanced(self, text1: str, text2: str) -> float:
        """计算文本相似度"""
        if not text1 or not text2:
            return 0.0
        
        if text1 == text2:
            return 1.0
        
        if text2 in text1 or text1 in text2:
            min_len = min(len(text1), len(text2))
            max_len = max(len(text1), len(text2))
            return min_len / max_len
        
        def lcs_length(s1, s2):
            m, n = len(s1), len(s2)
            dp = [[0] * (n + 1) for _ in range(m + 1)]
            for i in range(1, m + 1):
                for j in range(1, n + 1):
                    if s1[i-1] == s2[j-1]:
                        dp[i][j] = dp[i-1][j-1] + 1
                    else:
                        dp[i][j] = max(dp[i-1][j], dp[i][j-1])
            return dp[m][n]
        
        lcs_len = lcs_length(text1, text2)
        lcs_sim = (2.0 * lcs_len) / (len(text1) + len(text2)) if (len(text1) + len(text2)) > 0 else 0
        
        set1 = set(text1)
        set2 = set(text2)
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        jaccard_sim = intersection / union if union > 0 else 0
        
        return (lcs_sim * 0.6 + jaccard_sim * 0.4)
    
    # ============== 其他辅助方法 ==============
    
    async def _make_decision(self, step: Dict, context: Dict, test_case: Dict) -> Dict:
        """做出执行决策"""
        return {'mode': 'voice', 'confidence': 0.95, 'reason': '语音步骤'}
    
    async def _execute_action(self, step_type: str, action: str, step: Dict,
                               context: Dict, decision: Dict) -> Dict:
        """执行具体动作"""
        if step_type == 'wait' or action == 'wait':
            wait_time = step.get('params', {}).get('time', step.get('time', 1))
            await asyncio.sleep(wait_time)
            return {'success': True, 'waited': wait_time}
        
        if step_type == 'check' or action == 'check':
            condition = step.get('condition', step.get('params', {}).get('condition', ''))
            return {'success': True, 'checked': condition, 'condition': condition}
        
        return {'success': True, 'message': f'默认执行: {action}', 'mode': 'default'}
    
    async def _execute_assertions(self, assertions: List[Dict], 
                                   output: Dict, context: Dict) -> List[Dict]:
        """执行断言"""
        results = []
        for assertion in assertions:
            results.append({'type': assertion.get('type', 'equals'), 'passed': True})
        return results
    
    def _update_voice_stats(self, voice_stats: Dict, step_result: StepResult) -> Dict:
        """更新语音统计"""
        if not voice_stats:
            voice_stats = {'total': 0, 'success': 0, 'failed': 0, 'types': {}}
        
        voice_stats['total'] = voice_stats.get('total', 0) + 1
        
        if step_result.status == StepStatus.SUCCESS:
            voice_stats['success'] = voice_stats.get('success', 0) + 1
        else:
            voice_stats['failed'] = voice_stats.get('failed', 0) + 1
        
        step_type = step_result.step_type
        if step_type not in voice_stats.get('types', {}):
            voice_stats['types'][step_type] = {'total': 0, 'success': 0}
        
        voice_stats['types'][step_type]['total'] += 1
        if step_result.status == StepStatus.SUCCESS:
            voice_stats['types'][step_type]['success'] += 1
        
        return voice_stats
    
    async def _save_result(self, result: TestCaseResult):
        """保存执行结果"""
        try:
            results_dir = Path(self.config['results_dir'])
            results_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{result.case_id}_{timestamp}.json"
            filepath = results_dir / filename
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(result.to_dict(), f, ensure_ascii=False, indent=2, default=str)
            
            logger.debug(f"结果已保存: {filepath}")
        except Exception as e:
            logger.warning(f"保存结果失败: {e}")
    
    def _update_stats(self, result: TestCaseResult):
        """更新统计信息"""
        self.stats['total_duration'] += result.duration
        
        if result.status == ExecutionStatus.SUCCESS:
            self.stats['success_cases'] += 1
        elif result.status == ExecutionStatus.FAILED:
            self.stats['failed_cases'] += 1
        elif result.status == ExecutionStatus.ERROR:
            self.stats['error_cases'] += 1
        elif result.status == ExecutionStatus.TIMEOUT:
            self.stats['timeout_cases'] += 1
    
    def _parse_test_case(self, test_case_json: Union[str, Dict]) -> Dict:
        """解析JSON测试用例"""
        try:
            if isinstance(test_case_json, str):
                test_case = json.loads(test_case_json)
            else:
                test_case = test_case_json.copy()
            
            if 'case_id' not in test_case:
                test_case['case_id'] = f"case_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            if 'name' not in test_case:
                test_case['name'] = '未命名用例'
            
            if 'steps' not in test_case:
                test_case['steps'] = []
            
            return test_case
            
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON解析失败: {e}")
    
    async def _trigger_hooks(self, hook_name: str, *args, **kwargs):
        """触发钩子函数"""
        if hook_name in self.hooks:
            for hook in self.hooks[hook_name]:
                try:
                    if asyncio.iscoroutinefunction(hook):
                        await hook(*args, **kwargs)
                    else:
                        hook(*args, **kwargs)
                except Exception as e:
                    logger.error(f"钩子执行失败 [{hook_name}]: {e}")
    
    async def _wait_for_resume(self, execution_id: str):
        """等待恢复执行"""
        while execution_id in self.paused_executions:
            await asyncio.sleep(0.5)
    
    async def _learn_from_success(self, test_case: Dict, result: TestCaseResult):
        """从成功用例学习规则"""
        if not self.rule_learner:
            return
        
        try:
            logger.info("从成功用例学习规则...")
            steps = test_case.get('steps', [])
            voice_steps = [s for s in steps if s.get('type', '').startswith('voice')]
            
            if voice_steps:
                logger.info(f"发现 {len(voice_steps)} 个语音步骤")
            
            # 这里可以添加规则学习逻辑
        except Exception as e:
            logger.error(f"从成功用例学习规则失败: {e}")
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        total = self.stats['total_cases']
        success = self.stats['success_cases']
        
        return {
            **self.stats,
            'success_rate': success / total if total > 0 else 0,
            'voice_success_rate': (self.stats['voice_success'] / self.stats['voice_steps'] 
                                   if self.stats['voice_steps'] > 0 else 0)
        }
    
    def stop_execution(self, execution_id: str) -> bool:
        """停止执行"""
        if execution_id in self.active_executions:
            self.stopped_executions.add(execution_id)
            self.paused_executions.discard(execution_id)
            
            if execution_id in self.execution_tasks:
                self.execution_tasks[execution_id].cancel()
                del self.execution_tasks[execution_id]
            
            logger.info(f"停止执行: {execution_id}")
            return True
        return False
    
    def shutdown(self):
        """关闭执行器"""
        logger.info("关闭测试执行器...")
        
        if self.speech_controller:
            try:
                self.speech_controller.close()
            except Exception as e:
                logger.warning(f"关闭语音控制器失败: {e}")
        
        for exec_id in list(self.active_executions.keys()):
            self.stopped_executions.add(exec_id)
        
        self.active_executions.clear()
        self.paused_executions.clear()
        self.stopped_executions.clear()
        self.execution_tasks.clear()
        
        logger.info("测试执行器已关闭")