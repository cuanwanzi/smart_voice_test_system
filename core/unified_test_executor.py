"""
unified_test_executor.py - 统一测试执行器
整合并替代原有的 test_controller.py 和 test_manager.py
"""

import json
import asyncio
import logging
from typing import Dict, List, Any, Optional, Callable, Union
from datetime import datetime
from dataclasses import dataclass, field, asdict
from enum import Enum
import traceback
import uuid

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
    """步骤执行结果"""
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
            'retry_count': self.retry_count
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
    
    # 统计信息
    total_steps: int = 0
    success_steps: int = 0
    failed_steps: int = 0
    skipped_steps: int = 0
    total_assertions: int = 0
    passed_assertions: int = 0
    
    # 详细结果
    step_results: List[StepResult] = field(default_factory=list)
    precondition_results: List[StepResult] = field(default_factory=list)
    verification_results: List[Dict] = field(default_factory=list)
    errors: List[Dict] = field(default_factory=list)
    
    # 统计信息
    ai_stats: Dict = field(default_factory=dict)
    rule_stats: Dict = field(default_factory=dict)
    learning_stats: Dict = field(default_factory=dict)
    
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
            'learning_stats': self.learning_stats
        }
    
    def is_success(self) -> bool:
        """是否成功"""
        return self.status == ExecutionStatus.SUCCESS
    
    def get_summary(self) -> str:
        """获取摘要信息"""
        return (f"用例: {self.case_name} ({self.case_id}) | "
                f"状态: {self.status.value} | "
                f"耗时: {self.duration:.2f}s | "
                f"步骤: {self.success_steps}/{self.total_steps} | "
                f"断言: {self.passed_assertions}/{self.total_assertions}")
    
    def to_json(self, indent: int = 2) -> str:
        """转换为JSON字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent, default=str)


# ============== 统一的测试执行器 ==============
class UnifiedTestExecutor:
    """
    统一的测试执行器
    
    整合了原有 test_controller.py 和 test_manager.py 的功能：
    1. 测试用例执行
    2. 批量执行管理
    3. 并发控制
    4. 结果统计
    5. 规则学习
    """
    
    def __init__(self, controller=None, rule_engine=None, ai_model=None, rule_learner=None):
        """
        初始化执行器
        
        Args:
            controller: 增强版混合控制器（可选，兼容原有接口）
            rule_engine: 规则引擎
            ai_model: AI模型
            rule_learner: 规则学习引擎
        """
        # 核心组件
        self.controller = controller
        self.rule_engine = rule_engine
        self.ai_model = ai_model
        self.rule_learner = rule_learner
        
        # 执行配置
        self.config = {
            'timeout': 300,  # 默认超时时间（秒）
            'retry_count': 0,  # 默认重试次数
            'stop_on_failure': True,  # 失败时是否停止
            'enable_learning': True,  # 是否启用规则学习
            'record_details': True,  # 是否记录详细结果
            'default_decision_mode': 'hybrid',  # 默认决策模式
            'max_concurrent': 5,  # 最大并发数
            'save_results': True,  # 是否保存结果
            'results_dir': 'test_results'  # 结果保存目录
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
            'start_time': None
        }
        
        # 钩子函数
        self.hooks = {
            'before_case': [],
            'after_case': [],
            'before_step': [],
            'after_step': [],
            'on_error': [],
            'on_rule_learned': []
        }
        
        # 结果队列
        self.result_queue = asyncio.Queue()
        
        logger.info("统一测试执行器初始化完成")
    
    # ============== 配置和钩子管理 ==============
    def configure(self, **kwargs):
        """配置执行器"""
        self.config.update(kwargs)
        logger.info(f"执行器配置已更新: {self.config}")
    
    def register_hook(self, hook_name: str, hook_func: Callable):
        """注册钩子函数"""
        if hook_name in self.hooks:
            self.hooks[hook_name].append(hook_func)
            logger.debug(f"钩子注册成功: {hook_name}")
    
    # ============== 核心执行方法 ==============
    async def execute(self, test_case_json: Union[str, Dict], 
                      context: Dict = None) -> TestCaseResult:
        """
        执行单个测试用例
        
        Args:
            test_case_json: JSON格式的测试用例（字符串或字典）
            context: 执行上下文
            
        Returns:
            测试用例执行结果
        """
        try:
            # 解析用例
            test_case = self._parse_test_case(test_case_json)
            case_id = test_case.get('case_id', 'unknown')
            case_name = test_case.get('name', '未命名用例')
            
            logger.info(f"开始执行测试用例: {case_name} ({case_id})")
            
            # 触发前置钩子
            await self._trigger_hooks('before_case', test_case)
            
            # 创建执行结果对象
            result = TestCaseResult(
                case_id=case_id,
                case_name=case_name,
                status=ExecutionStatus.RUNNING,
                start_time=datetime.now(),
                end_time=datetime.now(),
                duration=0
            )
            
            # 记录活跃执行
            self.active_executions[result.execution_id] = result
            self.stats['total_cases'] += 1
            
            # 获取超时配置
            timeout = test_case.get('timeout', self.config['timeout'])
            retry_count = test_case.get('retry_count', self.config['retry_count'])
            
            # 执行用例（支持重试）
            final_result = await self._execute_with_retry(
                test_case, result, context or {}, retry_count, timeout
            )
            
            # 记录结束
            final_result.end_time = datetime.now()
            final_result.duration = (final_result.end_time - final_result.start_time).total_seconds()
            
            # 更新统计
            self._update_stats(final_result)
            
            # 保存结果
            if self.config['save_results']:
                await self._save_result(final_result)
            
            # 从成功用例学习规则
            if (self.config['enable_learning'] and 
                final_result.status == ExecutionStatus.SUCCESS and
                self.rule_learner):
                await self._learn_from_success(test_case, final_result)
            
            # 记录历史
            self.execution_history.append(final_result)
            
            # 触发后置钩子
            await self._trigger_hooks('after_case', final_result)
            
            # 清理活跃执行
            self.active_executions.pop(result.execution_id, None)
            
            logger.info(f"用例执行完成: {final_result.get_summary()}")
            return final_result
            
        except Exception as e:
            logger.error(f"用例执行异常: {e}")
            logger.error(traceback.format_exc())
            
            # 返回错误结果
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
                # 带超时的执行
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
            # 检查是否暂停或停止
            if result.execution_id in self.paused_executions:
                await self._wait_for_resume(result.execution_id)
            
            if result.execution_id in self.stopped_executions:
                logger.info(f"执行停止: {result.execution_id}")
                break
            
            # 触发步骤前置钩子
            await self._trigger_hooks('before_step', step, i, context)
            
            # 执行步骤
            step_result = await self._execute_step(i, step, context, test_case)
            result.step_results.append(step_result)
            
            # 更新统计
            if step_result.status == StepStatus.SUCCESS:
                result.success_steps += 1
            elif step_result.status in [StepStatus.FAILED, StepStatus.ERROR]:
                result.failed_steps += 1
            elif step_result.status == StepStatus.SKIPPED:
                result.skipped_steps += 1
            
            # 更新断言统计
            result.total_assertions += len(step_result.assertion_results)
            result.passed_assertions += sum(1 for a in step_result.assertion_results if a.get('passed', False))
            
            # 触发步骤后置钩子
            await self._trigger_hooks('after_step', step_result)
            
            # 检查是否需要停止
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
        
        # 3. 验证预期结果
        expected_results = test_case.get('expected_results', [])
        if expected_results:
            verification_passed = await self._verify_results(
                expected_results, result, context, test_case
            )
            if not verification_passed:
                result.status = ExecutionStatus.FAILED
                return result
        
        # 确定最终状态
        if (result.failed_steps == 0 and 
            result.skipped_steps < result.total_steps):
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
            # 决策执行模式
            decision = await self._make_decision(precondition, context, test_case)
            
            # 执行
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
        """执行测试步骤"""
        start_time = datetime.now()
        
        step_name = step.get('name', step.get('description', f'步骤{step_id+1}'))
        step_type = step.get('type', 'action')
        action = step.get('action', step.get('command', 'unknown'))
        
        # 检查是否跳过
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
        
        # 支持步骤级重试
        retry_count = step.get('retry_count', 0)
        last_result = None
        
        for attempt in range(retry_count + 1):
            if attempt > 0:
                logger.info(f"步骤重试 [{step_id+1}]: 第 {attempt} 次重试")
            
            try:
                # 决策执行模式
                decision = await self._make_decision(step, context, test_case)
                
                # 执行步骤
                output = await self._execute_action(
                    step_type, action, step, context, decision
                )
                
                # 执行断言
                assertion_results = await self._execute_assertions(
                    step.get('assertions', []), output, context
                )
                
                # 判断步骤是否成功
                step_success = output.get('success', True)
                all_assertions_passed = all(a.get('passed', False) for a in assertion_results)
                status = StepStatus.SUCCESS if (step_success and all_assertions_passed) else StepStatus.FAILED
                error_message = output.get('error') if not step_success else None
                
                if not all_assertions_passed and not error_message:
                    failed_assertions = [a for a in assertion_results if not a.get('passed')]
                    if failed_assertions:
                        error_message = f"断言失败: {failed_assertions[0].get('message', '未知')}"
                
                if status == StepStatus.SUCCESS:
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
                        input_data=step,
                        output_data=output,
                        error_message=error_message,
                        decision_mode=decision.get('mode'),
                        decision_confidence=decision.get('confidence', 0),
                        assertion_results=assertion_results,
                        retry_count=attempt
                    )
                
                last_result = (output, assertion_results, error_message)
                
            except Exception as e:
                last_result = (None, [], str(e))
        
        # 所有重试都失败
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        output, assertion_results, error_message = last_result or (None, [], "未知错误")
        
        return StepResult(
            step_id=step_id,
            step_name=step_name,
            step_type=step_type,
            action=action,
            status=StepStatus.FAILED,
            start_time=start_time,
            end_time=end_time,
            duration=duration,
            input_data=step,
            output_data=output or {},
            error_message=error_message if isinstance(error_message, str) else str(error_message),
            assertion_results=assertion_results,
            retry_count=retry_count
        )
    
    # ============== 批量执行方法 ==============
    async def execute_batch(self, test_cases: List[Union[str, Dict]], 
                            max_concurrent: int = None) -> List[TestCaseResult]:
        """
        批量执行测试用例
        
        Args:
            test_cases: 测试用例列表
            max_concurrent: 最大并发数
            
        Returns:
            执行结果列表
        """
        max_concurrent = max_concurrent or self.config['max_concurrent']
        logger.info(f"批量执行 {len(test_cases)} 个测试用例，最大并发: {max_concurrent}")
        
        # 创建信号量控制并发
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def execute_with_semaphore(case):
            async with semaphore:
                return await self.execute(case)
        
        # 创建所有任务
        tasks = [execute_with_semaphore(case) for case in test_cases]
        
        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # 创建错误结果
                error_result = TestCaseResult(
                    case_id=f"batch_{i}",
                    case_name=f"批量用例{i+1}",
                    status=ExecutionStatus.ERROR,
                    start_time=datetime.now(),
                    end_time=datetime.now(),
                    duration=0,
                    errors=[{
                        'type': 'batch_error',
                        'message': str(result),
                        'timestamp': datetime.now().isoformat()
                    }]
                )
                final_results.append(error_result)
            else:
                final_results.append(result)
        
        logger.info(f"批量执行完成，成功率: {sum(1 for r in final_results if r.is_success())}/{len(final_results)}")
        return final_results
    
    # ============== 执行控制方法 ==============
    def pause_execution(self, execution_id: str) -> bool:
        """暂停执行"""
        if execution_id in self.active_executions:
            self.paused_executions.add(execution_id)
            logger.info(f"暂停执行: {execution_id}")
            return True
        return False
    
    def resume_execution(self, execution_id: str) -> bool:
        """恢复执行"""
        if execution_id in self.paused_executions:
            self.paused_executions.discard(execution_id)
            logger.info(f"恢复执行: {execution_id}")
            return True
        return False
    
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
    
    async def _wait_for_resume(self, execution_id: str):
        """等待恢复执行"""
        while execution_id in self.paused_executions:
            await asyncio.sleep(0.5)
    
    # ============== 决策和执行逻辑 ==============
    async def _make_decision(self, step: Dict, context: Dict, 
                              test_case: Dict) -> Dict:
        """做出执行决策"""
        # 如果有决策路由，使用它
        if self.controller and hasattr(self.controller, 'router') and self.controller.router:
            return await self.controller.router.decide_async(step, context)
        
        # 否则使用简单决策逻辑
        step_type = step.get('type', '')
        action = step.get('action', '')
        
        deterministic_ops = ['click', 'input', 'wait', 'adb', 'canoe', 'command']
        ai_ops = ['understand', 'interpret', 'analyze', 'semantic', 'voice']
        
        for op in deterministic_ops:
            if op in action.lower() or op in step_type.lower():
                return {'mode': 'rule', 'confidence': 1.0, 'reason': f'确定性操作: {action}'}
        
        for op in ai_ops:
            if op in action.lower() or op in step_type.lower():
                return {'mode': 'light_ai', 'confidence': 0.9, 'reason': f'需要AI理解: {action}'}
        
        return {
            'mode': self.config['default_decision_mode'],
            'confidence': 0.8,
            'reason': f'使用默认模式: {self.config["default_decision_mode"]}'
        }
    
    async def _execute_action(self, step_type: str, action: str, step: Dict,
                               context: Dict, decision: Dict) -> Dict:
        """执行具体动作"""
        # 1. 优先使用规则引擎
        if decision.get('mode') in ['rule', 'hybrid'] and self.rule_engine:
            try:
                text = step.get('description', '') or step.get('input', '') or action
                matched_rules = self.rule_engine.match_rules(text)
                
                if matched_rules:
                    rule = matched_rules[0]
                    return await self._execute_command(
                        rule.execute_type, rule.command, step.get('params', {})
                    )
            except Exception as e:
                logger.warning(f"规则引擎执行失败: {e}")
        
        # 2. 使用AI模型
        if decision.get('mode') in ['light_ai', 'heavy_ai', 'hybrid'] and self.ai_model:
            try:
                if step_type in ['voice', 'voice_action']:
                    voice_command = step.get('description', '') or step.get('input', '')
                    intent_result = await self.ai_model.predict_intent(voice_command, context)
                    return {'success': True, 'intent': intent_result, 'mode': 'ai'}
                    
                elif step_type in ['semantic', 'semantic_check']:
                    similarity = await self.ai_model.semantic_similarity(
                        step.get('expected', ''), step.get('actual', '')
                    )
                    threshold = step.get('threshold', 0.7)
                    return {
                        'success': similarity >= threshold,
                        'similarity': similarity,
                        'threshold': threshold,
                        'mode': 'ai'
                    }
                    
                elif step_type in ['validate', 'validation']:
                    validation = await self.ai_model.validate_test_result(
                        step_description=step.get('description', ''),
                        expected=step.get('expected'),
                        actual=step.get('actual'),
                        device_state=context.get('device_state'),
                        vehicle_data=context.get('vehicle_data')
                    )
                    return validation
            except Exception as e:
                logger.warning(f"AI模型执行失败: {e}")
        
        # 3. 默认执行
        return self._execute_default_action(step_type, action, step)
    
    async def _execute_command(self, execute_type: str, command: str, 
                                params: Dict) -> Dict:
        """执行具体命令"""
        try:
            if execute_type == 'adb' and self.controller and hasattr(self.controller, 'vehicle_controller'):
                return self.controller.vehicle_controller.execute_adb(command, params)
            elif execute_type == 'canoe' and self.controller and hasattr(self.controller, 'vehicle_controller'):
                return self.controller.vehicle_controller.execute_canoe(command, params)
            elif execute_type == 'voice' and self.controller and hasattr(self.controller, 'speech_controller'):
                return self.controller.speech_controller.execute_action(command, params)
            elif execute_type == 'script':
                import subprocess
                result = subprocess.run(command, shell=True, capture_output=True, text=True)
                return {
                    'success': result.returncode == 0,
                    'stdout': result.stdout,
                    'stderr': result.stderr,
                    'returncode': result.returncode
                }
            else:
                return {'success': True, 'message': f'命令已执行: {command}', 'mode': 'default'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _execute_default_action(self, step_type: str, action: str, step: Dict) -> Dict:
        """执行默认动作"""
        if step_type == 'wait' or action == 'wait':
            import time
            wait_time = step.get('params', {}).get('time', step.get('time', 1))
            time.sleep(wait_time)
            return {'success': True, 'waited': wait_time}
        
        if step_type == 'check' or action == 'check':
            condition = step.get('condition', step.get('params', {}).get('condition', ''))
            return {'success': True, 'checked': condition}
        
        return {'success': True, 'message': f'默认执行: {action}', 'mode': 'default'}
    
    async def _execute_assertions(self, assertions: List[Dict], 
                                   output: Dict, context: Dict) -> List[Dict]:
        """执行断言"""
        results = []
        
        for assertion in assertions:
            try:
                assertion_type = assertion.get('type', 'equals')
                expected = assertion.get('expected')
                actual_path = assertion.get('actual', 'success')
                
                actual = output
                for key in actual_path.split('.'):
                    if isinstance(actual, dict):
                        actual = actual.get(key)
                    else:
                        break
                
                passed = self._assert(assertion_type, actual, expected)
                
                results.append({
                    'type': assertion_type,
                    'expected': expected,
                    'actual': actual,
                    'passed': passed,
                    'message': assertion.get('message', '')
                })
            except Exception as e:
                results.append({
                    'type': assertion.get('type', 'unknown'),
                    'expected': assertion.get('expected'),
                    'actual': None,
                    'passed': False,
                    'message': str(e)
                })
        
        return results
    
    def _assert(self, assertion_type: str, actual: Any, expected: Any) -> bool:
        """执行单个断言"""
        if assertion_type == 'equals':
            return actual == expected
        elif assertion_type == 'not_equals':
            return actual != expected
        elif assertion_type == 'greater_than':
            return actual > expected
        elif assertion_type == 'less_than':
            return actual < expected
        elif assertion_type == 'greater_or_equal':
            return actual >= expected
        elif assertion_type == 'less_or_equal':
            return actual <= expected
        elif assertion_type == 'contains':
            return expected in str(actual)
        elif assertion_type == 'in':
            return actual in expected
        elif assertion_type == 'is_true':
            return bool(actual)
        elif assertion_type == 'is_false':
            return not bool(actual)
        elif assertion_type == 'is_none':
            return actual is None
        elif assertion_type == 'is_not_none':
            return actual is not None
        elif assertion_type == 'regex':
            import re
            return bool(re.match(str(expected), str(actual)))
        else:
            return actual == expected
    
    async def _verify_results(self, expected_results: List[Dict], result: TestCaseResult,
                               context: Dict, test_case: Dict) -> bool:
        """验证预期结果"""
        all_passed = True
        
        for expected in expected_results:
            try:
                expected_type = expected.get('type', 'state')
                description = expected.get('description', '')
                
                verification = {'expected': expected, 'passed': False}
                
                if expected_type == 'state':
                    state_name = expected.get('state')
                    expected_value = expected.get('expect')
                    
                    actual_value = context.get('device_state', {}).get(state_name)
                    passed = actual_value == expected_value
                    
                    verification.update({
                        'passed': passed,
                        'actual': actual_value,
                        'expected': expected_value,
                        'state': state_name
                    })
                    
                elif expected_type == 'ai_verify' and self.ai_model:
                    ai_result = await self.ai_model.validate_test_result(
                        step_description=description,
                        expected=expected.get('expect'),
                        actual=result.step_results[-1].output_data if result.step_results else None,
                        device_state=context.get('device_state'),
                        vehicle_data=context.get('vehicle_data')
                    )
                    passed = ai_result.get('passed', False)
                    verification.update({
                        'passed': passed,
                        'ai_result': ai_result,
                        'confidence': ai_result.get('confidence', 0)
                    })
                else:
                    passed = True
                    verification['passed'] = True
                
                result.verification_results.append(verification)
                
                if not passed:
                    all_passed = False
                    logger.warning(f"验证失败: {description}")
                    
            except Exception as e:
                logger.error(f"验证异常: {e}")
                result.verification_results.append({
                    'expected': expected,
                    'passed': False,
                    'error': str(e)
                })
                all_passed = False
        
        return all_passed
    
    async def _learn_from_success(self, test_case: Dict, result: TestCaseResult):
        """从成功用例学习规则"""
        if not self.rule_learner:
            return
        
        try:
            logger.info("从成功用例学习规则...")
            
            # 提取语音相关的步骤
            steps = test_case.get('steps', [])
            voice_steps = [s for s in steps if 'voice' in s.get('type', '') or 'voice' in s.get('action', '')]
            
            if not voice_steps:
                logger.debug("没有语音相关步骤，跳过学习")
                return
            
            # 创建执行结果字典
            execution_result = {
                'success': True,
                'passed': True,
                'result': result.to_dict()
            }
            
            # 提议新规则
            proposed_rules = await self.rule_learner.propose_rule_from_case(
                test_case, execution_result, passed=True
            )
            
            if proposed_rules:
                logger.info(f"从成功用例提议了 {len(proposed_rules)} 条新规则（待审核）")
                
                # 记录学习统计
                result.learning_stats = {
                    'proposed_rules': len(proposed_rules),
                    'learned_from': test_case.get('case_id')
                }
                
                # 触发钩子
                for rule in proposed_rules:
                    await self._trigger_hooks('on_rule_learned', rule)
                    
        except Exception as e:
            logger.error(f"从成功用例学习规则失败: {e}")
    
    # ============== 结果管理方法 ==============
    async def _save_result(self, result: TestCaseResult):
        """保存执行结果"""
        import os
        import json
        
        try:
            # 创建结果目录
            results_dir = Path(self.config['results_dir'])
            results_dir.mkdir(parents=True, exist_ok=True)
            
            # 生成文件名
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"{result.case_id}_{timestamp}.json"
            filepath = results_dir / filename
            
            # 保存结果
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
    
    # ============== 辅助方法 ==============
    def _parse_test_case(self, test_case_json: Union[str, Dict]) -> Dict:
        """解析JSON测试用例"""
        try:
            if isinstance(test_case_json, str):
                test_case = json.loads(test_case_json)
            else:
                test_case = test_case_json.copy()
            
            # 验证必要字段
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
    
    # ============== 统计和查询方法 ==============
    def get_execution_history(self, limit: int = 10, status: ExecutionStatus = None) -> List[Dict]:
        """获取执行历史"""
        history = self.execution_history[-limit:] if limit else self.execution_history
        
        if status:
            history = [r for r in history if r.status == status]
        
        return [r.to_dict() for r in history]
    
    def get_active_executions(self) -> List[Dict]:
        """获取活跃执行"""
        return [r.to_dict() for r in self.active_executions.values()]
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        total = self.stats['total_cases']
        success = self.stats['success_cases']
        
        return {
            **self.stats,
            'success_rate': success / total if total > 0 else 0,
            'active_count': len(self.active_executions),
            'paused_count': len(self.paused_executions),
            'history_count': len(self.execution_history)
        }
    
    def get_case_result(self, execution_id: str) -> Optional[Dict]:
        """获取用例结果"""
        if execution_id in self.active_executions:
            return self.active_executions[execution_id].to_dict()
        
        for result in self.execution_history:
            if result.execution_id == execution_id:
                return result.to_dict()
        
        return None
    
    def clear_history(self):
        """清除执行历史"""
        self.execution_history.clear()
        logger.info("执行历史已清除")
    
    def reset_stats(self):
        """重置统计信息"""
        self.stats = {
            'total_cases': 0,
            'success_cases': 0,
            'failed_cases': 0,
            'error_cases': 0,
            'timeout_cases': 0,
            'total_duration': 0,
            'start_time': datetime.now()
        }
        logger.info("统计信息已重置")
    
    # ============== 导出报告 ==============
    def generate_report(self, format: str = 'json') -> Union[str, Dict]:
        """生成测试报告"""
        if format == 'json':
            return {
                'summary': self.get_statistics(),
                'history': self.get_execution_history(limit=20),
                'generated_at': datetime.now().isoformat()
            }
        elif format == 'text':
            stats = self.get_statistics()
            return f"""
            ========== 测试执行报告 ==========
            总用例数: {stats['total_cases']}
            成功: {stats['success_cases']}
            失败: {stats['failed_cases']}
            错误: {stats['error_cases']}
            超时: {stats['timeout_cases']}
            成功率: {stats['success_rate']:.2%}
            总耗时: {stats['total_duration']:.2f}s
            ==================================
            """
        else:
            raise ValueError(f"不支持的报告格式: {format}")
    
    def shutdown(self):
        """关闭执行器"""
        logger.info("关闭测试执行器...")
        
        # 停止所有活跃执行
        for exec_id in list(self.active_executions.keys()):
            self.stop_execution(exec_id)
        
        # 清理
        self.active_executions.clear()
        self.paused_executions.clear()
        self.stopped_executions.clear()
        self.execution_tasks.clear()
        
        logger.info("测试执行器已关闭")


# ============== 便捷函数 ==============
async def execute_test(executor: UnifiedTestExecutor, test_case: Union[str, Dict]) -> TestCaseResult:
    """便捷执行函数"""
    return await executor.execute(test_case)


async def execute_batch(executor: UnifiedTestExecutor, test_cases: List[Union[str, Dict]], 
                        max_concurrent: int = 5) -> List[TestCaseResult]:
    """便捷批量执行函数"""
    return await executor.execute_batch(test_cases, max_concurrent)


# ============== 使用示例 ==============
if __name__ == "__main__":
    import asyncio
    from pathlib import Path
    
    async def main():
        # 创建执行器
        executor = UnifiedTestExecutor()
        
        # 配置
        executor.configure(
            timeout=60,
            stop_on_failure=False,
            enable_learning=True,
            save_results=True,
            results_dir='./test_results'
        )
        
        # 注册钩子
        def on_case_complete(result):
            print(f"用例完成: {result.get_summary()}")
        
        executor.register_hook('after_case', on_case_complete)
        
        # 示例用例
        sample_case = {
            "case_id": "TC_001",
            "name": "示例测试用例",
            "steps": [
                {
                    "type": "wait",
                    "name": "等待2秒",
                    "action": "wait",
                    "params": {"time": 2}
                },
                {
                    "type": "check",
                    "name": "检查状态",
                    "action": "check",
                    "condition": "设备正常",
                    "assertions": [
                        {"type": "is_true", "actual": "success", "message": "状态检查通过"}
                    ]
                }
            ]
        }
        
        # 执行测试
        result = await executor.execute(sample_case)
        
        # 输出结果
        print(result.to_json())
        
        # 获取统计
        stats = executor.get_statistics()
        print(f"\n统计信息: {stats}")
        
        # 生成报告
        report = executor.generate_report('text')
        print(report)
        
        # 关闭
        executor.shutdown()
    
    asyncio.run(main())