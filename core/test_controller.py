
import json
import asyncio
import logging
from typing import Dict, List, Any, Optional, Union
from datetime import datetime
from enum import Enum
import traceback

from core.model.models import TestCase, ExecutionContext, StepResult, Decision, DecisionMode
from core.rule_engine import RuleEngine
from core.deepseek_ai.deepseek_ai_model import DeepSeekAIModel
from core.deepseek_ai.enhanced_decision_router import EnhancedDecisionRouter
from core.model.context_manager import ContextManager

# 配置日志
logger = logging.getLogger(__name__)

class ControllerStatus(Enum):
    """控制器状态"""
    INITIALIZING = "initializing"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"

class HybridController:
    """
    混合控制器 - 测试主控制器
    
    职责：
    1. 解析和执行测试用例
    2. 协调规则引擎和AI模型
    3. 管理执行上下文
    4. 处理测试步骤和结果验证
    5. 集成ADB/CANoe硬件接口
    """
    
    def __init__(self):
        # 核心组件
        self.rule_engine = RuleEngine()
        self.ai_model = None  # 初始化时创建
        self.router = None    # 初始化时创建
        self.context_manager = ContextManager()
        
        # 外部模块引用（由外部注入）
        self.test_manager = None
        self.result_analyzer = None
        self.speech_controller = None
        self.vehicle_controller = None
        
        # 执行控制
        self.execution_queue = asyncio.Queue()
        self.active_executions = {}  # context_id -> execution_info
        self.paused_executions = set()
        self.stopped_executions = set()
        self.execution_tasks = {}    # context_id -> asyncio.Task
        
        # 控制器状态
        self.status = ControllerStatus.INITIALIZING
        self.config = {}
        self.running = False
        
        # 统计信息
        self.stats = {
            'total_cases': 0,
            'success_cases': 0,
            'failed_cases': 0,
            'total_steps': 0,
            'total_duration': 0,
            'start_time': None
        }
        
        # 钩子函数
        self.hooks = {
            'before_case': [],
            'after_case': [],
            'before_step': [],
            'after_step': [],
            'on_error': []
        }
    
    def initialize(self, config: Dict) -> None:
        """
        初始化控制器
        
        Args:
            config: 配置字典，包含以下字段：
                - deepseek: DeepSeek API配置
                - rules_path: 规则文件路径
                - strategy_weights: 决策策略权重
                - complexity_thresholds: 复杂度阈值
                - hooks: 钩子函数配置
        """
        logger.info("初始化混合控制器...")
        self.status = ControllerStatus.INITIALIZING
        self.config = config
        self.stats['start_time'] = datetime.now()
        
        try:
            # 1. 加载规则引擎
            if 'rules_path' in config:
                logger.info(f"加载规则文件: {config['rules_path']}")
                self.rule_engine.load_rules(config['rules_path'])
            
            # 2. 注册规则函数
            self._register_rule_functions()
            logger.info("规则函数注册完成")
            
            # 3. 初始化DeepSeek AI模型
            deepseek_config = config.get('deepseek', {})
            if not deepseek_config and 'deepseek_api_key' in config:
                # 兼容旧配置
                deepseek_config = {
                    'api_key': config['deepseek_api_key'],
                    'model': config.get('deepseek_model', 'deepseek-chat'),
                    'timeout': config.get('api_timeout', 30),
                    'max_retries': config.get('api_max_retries', 3),
                    'cache_enabled': config.get('api_cache_enabled', True),
                    'daily_budget': config.get('daily_budget', 10.0)
                }
            
            if deepseek_config:
                logger.info(f"初始化DeepSeek AI模型: {deepseek_config.get('model')}")
                self.ai_model = DeepSeekAIModel(deepseek_config)
            else:
                logger.warning("未配置DeepSeek API，将使用规则引擎模式")
                self.ai_model = None
            
            # 4. 初始化增强版决策路由
            logger.info("初始化决策路由")
            self.router = EnhancedDecisionRouter(self.rule_engine, self.ai_model)
            
            # 5. 设置路由策略权重
            if 'strategy_weights' in config:
                for strategy, weight in config['strategy_weights'].items():
                    self.router.set_strategy_weight(strategy, weight)
                logger.info(f"策略权重设置: {config['strategy_weights']}")
            
            # 6. 注册钩子函数
            if 'hooks' in config:
                self._register_hooks(config['hooks'])
            
            self.status = ControllerStatus.READY
            self.running = True
            logger.info("混合控制器初始化完成，状态: READY")
            
        except Exception as e:
            self.status = ControllerStatus.ERROR
            logger.error(f"控制器初始化失败: {e}")
            logger.error(traceback.format_exc())
            raise
    
    def _register_rule_functions(self):
        """注册规则中使用的函数"""
        
        # ADB命令执行函数
        def execute_adb_command(command: str, params: Dict = None) -> Dict:
            """执行ADB命令"""
            if self.vehicle_controller:
                try:
                    return self.vehicle_controller.execute_adb(command, params or {})
                except Exception as e:
                    logger.error(f"ADB命令执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'vehicle_controller未初始化'}
        
        # CANoe命令执行函数
        def execute_canoe_command(command: str, params: Dict = None) -> Dict:
            """执行CANoe命令"""
            if self.vehicle_controller:
                try:
                    return self.vehicle_controller.execute_canoe(command, params or {})
                except Exception as e:
                    logger.error(f"CANoe命令执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'vehicle_controller未初始化'}
        
        # 语音操作函数
        def execute_voice_action(action: str, params: Dict = None) -> Dict:
            """执行语音操作"""
            if self.speech_controller:
                try:
                    return self.speech_controller.execute_action(action, params or {})
                except Exception as e:
                    logger.error(f"语音操作执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'speech_controller未初始化'}
        
        # 数据验证函数
        def validate_data(data: Any, expected: Any, operator: str = '==') -> bool:
            """验证数据"""
            try:
                if operator == '==':
                    return data == expected
                elif operator == '!=':
                    return data != expected
                elif operator == '>':
                    return data > expected
                elif operator == '>=':
                    return data >= expected
                elif operator == '<':
                    return data < expected
                elif operator == '<=':
                    return data <= expected
                elif operator == 'in':
                    return data in expected
                elif operator == 'contains':
                    return expected in data
                elif operator == 'regex':
                    import re
                    return bool(re.match(str(expected), str(data)))
                elif operator == 'between':
                    return expected[0] <= data <= expected[1]
                return False
            except Exception as e:
                logger.error(f"数据验证失败: {e}")
                return False
        
        # 设备状态检查函数
        def check_device_state(state_name: str, expected_value: Any) -> bool:
            """检查设备状态"""
            if self.vehicle_controller:
                try:
                    actual = self.vehicle_controller.get_device_state(state_name)
                    return actual == expected_value
                except Exception as e:
                    logger.error(f"设备状态检查失败: {e}")
            return False
        
        # 等待函数
        def wait_for_condition(condition_func: str, timeout: int = 30, interval: int = 1) -> bool:
            """等待条件满足"""
            import time
            start_time = time.time()
            while time.time() - start_time < timeout:
                try:
                    # 执行条件函数
                    if condition_func in self.rule_functions:
                        result = self.rule_functions[condition_func]()
                        if result:
                            return True
                except:
                    pass
                time.sleep(interval)
            return False
        
        # 注册所有函数
        rule_functions = {
            'execute_adb_command': execute_adb_command,
            'execute_canoe_command': execute_canoe_command,
            'execute_voice_action': execute_voice_action,
            'validate_data': validate_data,
            'check_device_state': check_device_state,
            'wait_for_condition': wait_for_condition
        }
        
        for name, func in rule_functions.items():
            self.rule_engine.register_rule_function(name, func)
    
    def _register_hooks(self, hooks_config: Dict):
        """注册钩子函数"""
        for hook_name, hook_funcs in hooks_config.items():
            if hook_name in self.hooks:
                if isinstance(hook_funcs, list):
                    for func in hook_funcs:
                        self.register_hook(hook_name, func)
                else:
                    self.register_hook(hook_name, hook_funcs)
                logger.info(f"注册钩子: {hook_name}")
    
    def register_hook(self, hook_name: str, hook_func: callable) -> None:
        """注册钩子函数"""
        if hook_name in self.hooks:
            self.hooks[hook_name].append(hook_func)
            logger.debug(f"钩子注册成功: {hook_name}")
        else:
            logger.warning(f"未知的钩子名称: {hook_name}")
    
    def inject_modules(self, test_manager=None, result_analyzer=None, 
                      speech_controller=None, vehicle_controller=None):
        """注入依赖模块"""
        if test_manager:
            self.test_manager = test_manager
            logger.info("注入测试管理器")
        
        if result_analyzer:
            self.result_analyzer = result_analyzer
            logger.info("注入结果分析器")
        
        if speech_controller:
            self.speech_controller = speech_controller
            logger.info("注入语音控制器")
        
        if vehicle_controller:
            self.vehicle_controller = vehicle_controller
            logger.info("注入车辆控制器")
    
    async def execute_case(self, test_case_json: str) -> Dict:
        """
        执行测试用例
        
        Args:
            test_case_json: JSON格式的测试用例字符串
            
        Returns:
            执行结果字典
        """
        context_id = None
        try:
            # 触发前置钩子
            await self._trigger_hooks('before_case', test_case_json)
            
            # 解析用例
            logger.info("解析测试用例...")
            test_case = self._parse_test_case(test_case_json)
            
            # 创建上下文
            context_id = self.context_manager.create_context(
                test_case.case_id,
                {'test_case': test_case.__dict__}
            )
            logger.info(f"创建执行上下文: {context_id}")
            
            # 记录开始
            self.active_executions[context_id] = {
                'case': test_case,
                'start_time': datetime.now(),
                'status': 'running'
            }
            self.stats['total_cases'] += 1
            
            # 创建执行任务
            task = asyncio.create_task(
                self._execute_with_context(context_id, test_case)
            )
            self.execution_tasks[context_id] = task
            
            # 等待执行完成
            result = await task
            
            # 记录结束
            self.active_executions[context_id]['end_time'] = datetime.now()
            self.active_executions[context_id]['result'] = result
            self.active_executions[context_id]['status'] = result.get('status')
            
            # 更新统计
            if result.get('status') == 'completed':
                self.stats['success_cases'] += 1
            else:
                self.stats['failed_cases'] += 1
            
            self.stats['total_steps'] += result.get('step_count', 0)
            self.stats['total_duration'] += result.get('duration', 0)
            
            # 触发后置钩子
            await self._trigger_hooks('after_case', context_id, result)
            
            logger.info(f"用例执行完成: {test_case.case_id}, 状态: {result.get('status')}")
            return result
            
        except json.JSONDecodeError as e:
            error_msg = f"JSON解析失败: {e}"
            logger.error(error_msg)
            await self._trigger_hooks('on_error', {'error': error_msg, 'phase': 'parse'})
            return {
                'status': 'error',
                'error': error_msg,
                'phase': 'parse'
            }
            
        except Exception as e:
            error_msg = f"用例执行异常: {e}"
            logger.error(error_msg)
            logger.error(traceback.format_exc())
            await self._trigger_hooks('on_error', {
                'error': error_msg,
                'phase': 'execution',
                'context_id': context_id
            })
            return {
                'status': 'error',
                'error': error_msg,
                'execution_id': context_id,
                'traceback': traceback.format_exc()
            }
            
        finally:
            # 清理
            if context_id and context_id in self.execution_tasks:
                del self.execution_tasks[context_id]
    
    async def execute_batch(self, test_cases: List[str], max_concurrent: int = 5) -> List[Dict]:
        """
        批量执行测试用例
        
        Args:
            test_cases: 测试用例JSON列表
            max_concurrent: 最大并发数
            
        Returns:
            执行结果列表
        """
        logger.info(f"批量执行 {len(test_cases)} 个测试用例，最大并发: {max_concurrent}")
        
        # 创建信号量控制并发
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def execute_with_semaphore(case_json):
            async with semaphore:
                return await self.execute_case(case_json)
        
        # 创建所有任务
        tasks = [execute_with_semaphore(case) for case in test_cases]
        
        # 并发执行
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        final_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                final_results.append({
                    'index': i,
                    'status': 'error',
                    'error': str(result)
                })
            else:
                final_results.append(result)
        
        logger.info(f"批量执行完成，成功率: {sum(1 for r in final_results if r.get('status') == 'completed')}/{len(final_results)}")
        return final_results
    
    async def _execute_with_context(self, context_id: str, test_case: TestCase) -> Dict:
        """在指定上下文中执行用例"""
        logger.info(f"开始执行用例: {test_case.case_id}")
        
        # 1. 执行前提条件
        logger.debug("执行前提条件...")
        precondition_result = await self._execute_preconditions(context_id, test_case.preconditions)
        if not precondition_result['success']:
            self.context_manager.set_status(context_id, 'failed')
            error_msg = precondition_result.get('error', '前提条件失败')
            logger.error(f"前提条件失败: {error_msg}")
            return {
                'status': 'failed',
                'phase': 'precondition',
                'error': error_msg,
                'execution_id': context_id
            }
        
        # 2. 执行测试步骤
        step_results = []
        for step_index, step in enumerate(test_case.steps):
            # 检查是否暂停或停止
            if context_id in self.paused_executions:
                logger.info(f"执行暂停: {context_id}")
                await self._wait_for_resume(context_id)
            
            if context_id in self.stopped_executions:
                logger.info(f"执行停止: {context_id}")
                break
            
            # 触发步骤前置钩子
            await self._trigger_hooks('before_step', context_id, step, step_index)
            
            # 执行单个步骤
            logger.info(f"执行步骤 {step_index + 1}/{len(test_case.steps)}: {step.get('action')}")
            step_result = await self._execute_step(context_id, step, step_index)
            
            # 保存步骤结果
            self.context_manager.append_step_result(context_id, step_result)
            step_results.append(step_result)
            
            # 触发步骤后置钩子
            await self._trigger_hooks('after_step', context_id, step_result)
            
            # 检查步骤结果
            if step_result['status'] in ['failed', 'error', 'timeout']:
                logger.error(f"步骤执行失败: {step_result.get('error_message')}")
                self.context_manager.set_status(context_id, 'failed')
                break
        
        # 3. 验证预期结果
        logger.debug("验证预期结果...")
        verification_result = await self._verify_results(context_id, test_case.expected_results)
        
        # 4. 确定最终状态
        final_status = 'completed'
        if not verification_result['success']:
            final_status = 'failed'
        elif any(s['status'] in ['failed', 'error'] for s in step_results):
            final_status = 'failed'
        
        self.context_manager.set_status(context_id, final_status)
        
        # 5. 获取完整上下文
        context = self.context_manager.get_context(context_id)
        
        # 6. 使用结果分析器进行增强分析
        analysis = {}
        if self.result_analyzer and final_status == 'failed':
            try:
                analysis = self.result_analyzer.analyze_failure(
                    context_id,
                    step_results,
                    verification_result
                )
            except Exception as e:
                logger.error(f"结果分析失败: {e}")
        
        # 7. 构建执行结果
        result = {
            'status': final_status,
            'execution_id': context_id,
            'case_id': test_case.case_id,
            'case_name': test_case.name,
            'step_count': len(test_case.steps),
            'successful_steps': len([s for s in step_results if s['status'] == 'success']),
            'failed_steps': len([s for s in step_results if s['status'] in ['failed', 'error']]),
            'duration': (datetime.now() - context['start_time']).total_seconds() if context['start_time'] else 0,
            'verification': verification_result,
            'steps': step_results,
            'analysis': analysis,
            'errors': context.get('errors', [])
        }
        
        # 添加AI统计信息
        if self.ai_model:
            result['ai_stats'] = self.ai_model.get_stats()
        
        logger.info(f"用例执行完成: {test_case.case_id}, 状态: {final_status}, 耗时: {result['duration']:.2f}s")
        return result
    
    async def _execute_preconditions(self, context_id: str, preconditions: List[Dict]) -> Dict:
        """执行前提条件"""
        if not preconditions:
            return {'success': True}
        
        logger.debug(f"执行 {len(preconditions)} 个前提条件")
        
        for i, precondition in enumerate(preconditions):
            logger.debug(f"前提条件 {i+1}: {precondition.get('description', '')}")
            
            # 获取上下文
            context = self.context_manager.get_context(context_id)
            
            # 决策使用什么方式处理
            decision = await self.router.decide_async(
                {'type': 'precondition', **precondition},
                context
            )
            
            # 执行
            try:
                if decision['mode'] == 'rule':
                    result = self.rule_engine.evaluate_all({
                        'precondition': precondition,
                        'context': context
                    })
                elif decision['mode'] in ['light_ai', 'heavy_ai'] and self.ai_model:
                    # AI处理前提条件
                    if precondition.get('type') == 'device_state':
                        # 设备状态检查
                        state_name = precondition.get('state')
                        expected = precondition.get('expected')
                        actual = self.vehicle_controller.get_device_state(state_name) if self.vehicle_controller else None
                        
                        result = {
                            'success': actual == expected,
                            'actual': actual,
                            'expected': expected
                        }
                    else:
                        # 通用AI理解
                        result = await self.ai_model.predict_intent(
                            precondition.get('description', ''),
                            context
                        )
                        result['success'] = result.get('confidence', 0) > 0.7
                else:
                    result = {'success': False, 'error': '未知处理模式'}
                
                # 检查结果
                if not result.get('success', True):
                    error_msg = result.get('error', f'前提条件 {i+1} 失败')
                    logger.error(error_msg)
                    return {'success': False, 'error': error_msg, 'precondition_index': i}
                    
            except Exception as e:
                error_msg = f"前提条件执行异常: {e}"
                logger.error(error_msg)
                return {'success': False, 'error': error_msg, 'precondition_index': i}
        
        return {'success': True}
    
    async def _execute_step(self, context_id: str, step: Dict, step_index: int) -> Dict:
        """执行单个步骤"""
        start_time = datetime.now()
        logger.debug(f"执行步骤 {step_index + 1}: {step.get('action')}")
        
        # 获取上下文
        context = self.context_manager.get_context(context_id)
        
        # 使用增强版决策路由
        decision = await self.router.decide_async(step, context)
        logger.debug(f"决策结果: {decision['mode']}, 置信度: {decision.get('confidence', 0):.2f}")
        
        # 执行
        result = None
        error = None
        
        try:
            if decision['mode'] == 'rule':
                # 规则执行
                result = self.rule_engine.evaluate_all({
                    'step': step,
                    'context': context
                })
                
                # 规范化结果
                if isinstance(result, dict):
                    result['success'] = result.get('success', True)
                else:
                    result = {'success': True, 'data': result}
                
            elif decision['mode'] in ['light_ai', 'heavy_ai'] and self.ai_model:
                # 使用DeepSeek AI执行
                step_type = step.get('type')
                action = step.get('action')
                params = step.get('params', {})
                
                if step_type == 'voice_action' or action == 'voice':
                    # 语音动作，需要理解意图
                    intent_result = await self.ai_model.predict_intent(
                        step.get('description', '') or step.get('input', ''),
                        context
                    )
                    
                    # 根据意图执行具体操作
                    if self.speech_controller:
                        speech_result = self.speech_controller.execute_action(
                            intent_result.get('intent', action),
                            {**params, 'confidence': intent_result.get('confidence', 0)}
                        )
                        result = {
                            'success': speech_result.get('success', False),
                            'intent': intent_result,
                            'speech_result': speech_result
                        }
                    else:
                        result = {
                            'success': True,
                            'intent': intent_result,
                            'data': 'AI意图理解完成'
                        }
                        
                elif step_type == 'semantic_check' or action == 'check_semantic':
                    # 语义检查
                    similarity = await self.ai_model.semantic_similarity(
                        step.get('expected', ''),
                        step.get('actual', '')
                    )
                    threshold = step.get('threshold', 0.7)
                    passed = similarity >= threshold
                    
                    result = {
                        'success': passed,
                        'similarity': similarity,
                        'threshold': threshold,
                        'passed': passed
                    }
                    
                elif step_type == 'dialogue' or action == 'understand':
                    # 对话理解
                    dialogue_result = await self.ai_model.understand_dialogue(
                        context.get('dialogue_history', []),
                        step.get('input', '')
                    )
                    result = {
                        'success': True,
                        'dialogue': dialogue_result
                    }
                    
                    # 更新对话历史
                    history = context.get('dialogue_history', [])
                    history.append({
                        'input': step.get('input'),
                        'result': dialogue_result,
                        'timestamp': datetime.now().isoformat()
                    })
                    self.context_manager.set_variable(context_id, 'dialogue_history', history)
                    
                elif step_type == 'generate_response' or action == 'respond':
                    # 生成回复
                    response = await self.ai_model.generate_response(
                        scenario=step.get('scenario', 'general'),
                        intent=step.get('intent', 'unknown'),
                        content=step.get('content', ''),
                        tone=step.get('tone', 'neutral')
                    )
                    result = {
                        'success': True,
                        'response': response
                    }
                    
                elif step_type == 'validate' or action == 'validate':
                    # 结果验证
                    validation = await self.ai_model.validate_test_result(
                        step_description=step.get('description', ''),
                        expected=step.get('expected'),
                        actual=step.get('actual'),
                        device_state=context.get('device_state'),
                        vehicle_data=context.get('vehicle_data')
                    )
                    result = validation
                    
                else:
                    # 通用AI处理
                    messages = [
                        {"role": "system", "content": "你是一个智能测试助手，请执行指定的测试步骤。"},
                        {"role": "user", "content": f"步骤: {step}\n上下文: {json.dumps(context, ensure_ascii=False)}"}
                    ]
                    
                    response = await self.ai_model.client.chat_completion(
                        messages=messages,
                        temperature=0.3,
                        max_tokens=500
                    )
                    
                    content = response['choices'][0]['message']['content']
                    result = {
                        'success': True,
                        'response': content,
                        'usage': response.get('usage', {})
                    }
            
            else:
                # 没有AI模型，使用规则兜底
                logger.warning("AI模型未初始化，使用规则引擎兜底")
                result = self.rule_engine.evaluate_all({
                    'step': step,
                    'context': context
                })
            
        except Exception as e:
            error = str(e)
            logger.error(f"步骤执行异常: {e}")
            logger.error(traceback.format_exc())
            result = {'success': False, 'error': error}
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # 记录决策结果
        self.router.record_result(
            step,
            decision,
            result.get('success', False) if result else False
        )
        
        # 构建步骤结果
        step_result = {
            'step_id': step_index + 1,
            'step_type': step.get('type', 'unknown'),
            'action': step.get('action', 'unknown'),
            'status': 'success' if result and result.get('success', False) and not error else 'failed',
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'duration': round(duration, 3),
            'input_data': step,
            'output_data': result,
            'decision_mode': decision['mode'],
            'decision_confidence': round(decision.get('confidence', 1.0), 3),
            'decision_reason': decision.get('reason', '')
        }
        
        if error:
            step_result['error_message'] = error
            self.context_manager.add_error(context_id, {
                'step': step_index + 1,
                'error': error,
                'decision': decision
            })
        
        # 添加AI使用信息
        if decision['mode'] != 'rule' and self.ai_model:
            step_result['ai_usage'] = self.ai_model.get_stats()
        
        logger.debug(f"步骤执行完成: 状态={step_result['status']}, 耗时={duration:.3f}s")
        return step_result
    
    async def _verify_results(self, context_id: str, expected_results: List[Dict]) -> Dict:
        """验证结果"""
        if not expected_results:
            return {'success': True, 'verifications': []}
        
        logger.debug(f"验证 {len(expected_results)} 个预期结果")
        
        context = self.context_manager.get_context(context_id)
        
        verification_results = []
        all_passed = True
        
        # 批量准备AI验证的任务
        ai_validation_tasks = []
        ai_validation_indices = []
        
        for i, expected in enumerate(expected_results):
            # 决策验证方式
            decision = await self.router.decide_async(
                {'type': 'verification', 'expected': expected},
                context
            )
            
            if decision['mode'] == 'rule':
                # 规则验证
                if expected.get('type') == 'adb_verify':
                    result = self._verify_adb_result(expected, context)
                elif expected.get('type') == 'canoe_verify':
                    result = self._verify_canoe_result(expected, context)
                elif expected.get('type') == 'state_verify':
                    result = self._verify_state(expected, context)
                else:
                    result = self._verify_assertion(expected, context)
                
                verification_results.append({
                    'expected': expected,
                    'result': result,
                    'passed': result.get('passed', False),
                    'decision_mode': 'rule'
                })
                
                if not result.get('passed', False):
                    all_passed = False
                    logger.warning(f"规则验证失败: {expected.get('description', '')}")
                    
            elif decision['mode'] in ['light_ai', 'heavy_ai'] and self.ai_model:
                # AI验证，收集任务
                ai_validation_tasks.append(
                    self.ai_model.validate_test_result(
                        step_description=expected.get('description', '结果验证'),
                        expected=expected.get('expect'),
                        actual=context.get('execution_result'),
                        device_state=context.get('device_state'),
                        vehicle_data=context.get('vehicle_data')
                    )
                )
                ai_validation_indices.append(i)
            else:
                # 无AI模型，跳过
                logger.warning(f"无AI模型，跳过AI验证: {expected.get('description', '')}")
                verification_results.append({
                    'expected': expected,
                    'result': {'passed': False, 'error': '无AI模型'},
                    'passed': False,
                    'decision_mode': 'skip'
                })
                all_passed = False
        
        # 批量执行AI验证
        if ai_validation_tasks:
            logger.debug(f"批量执行 {len(ai_validation_tasks)} 个AI验证")
            ai_results = await asyncio.gather(*ai_validation_tasks, return_exceptions=True)
            
            for idx, ai_result in zip(ai_validation_indices, ai_results):
                expected = expected_results[idx]
                
                if isinstance(ai_result, Exception):
                    # AI验证异常
                    result = {'passed': False, 'error': str(ai_result)}
                    logger.error(f"AI验证异常: {ai_result}")
                else:
                    result = ai_result
                
                verification_results.append({
                    'expected': expected,
                    'result': result,
                    'passed': result.get('passed', False),
                    'decision_mode': 'ai',
                    'ai_confidence': result.get('confidence', 0)
                })
                
                if not result.get('passed', False):
                    all_passed = False
                    logger.warning(f"AI验证失败: {expected.get('description', '')}, 置信度: {result.get('confidence', 0)}")
        
        # 使用result_analyzer进行增强分析
        analysis = {}
        if self.result_analyzer and not all_passed:
            try:
                analysis = self.result_analyzer.analyze_verification(
                    context_id,
                    verification_results
                )
            except Exception as e:
                logger.error(f"结果分析失败: {e}")
        
        return {
            'success': all_passed,
            'verifications': verification_results,
            'analysis': analysis,
            'ai_stats': self.ai_model.get_stats() if self.ai_model else None
        }
    
    def _verify_adb_result(self, expected: Dict, context: Dict) -> Dict:
        """通过ADB验证结果"""
        if not self.vehicle_controller:
            return {'passed': False, 'error': 'vehicle_controller未初始化'}
        
        command = expected.get('command')
        expected_value = expected.get('expect')
        operator = expected.get('operator', '==')
        
        try:
            # 执行ADB命令
            result = self.vehicle_controller.execute_adb(command)
            
            if not result.get('success'):
                return {'passed': False, 'error': result.get('error')}
            
            # 验证结果
            actual = result.get('output')
            
            if operator == '==':
                passed = actual == expected_value
            elif operator == '!=':
                passed = actual != expected_value
            elif operator == '>':
                passed = float(actual) > float(expected_value)
            elif operator == '<':
                passed = float(actual) < float(expected_value)
            elif operator == '>=':
                passed = float(actual) >= float(expected_value)
            elif operator == '<=':
                passed = float(actual) <= float(expected_value)
            elif operator == 'in':
                passed = actual in expected_value
            elif operator == 'contains':
                passed = expected_value in actual
            elif operator == 'regex':
                import re
                passed = bool(re.match(str(expected_value), str(actual)))
            else:
                passed = False
            
            return {
                'passed': passed,
                'actual': actual,
                'expected': expected_value,
                'operator': operator,
                'command': command
            }
            
        except Exception as e:
            logger.error(f"ADB验证失败: {e}")
            return {'passed': False, 'error': str(e)}
    
    def _verify_canoe_result(self, expected: Dict, context: Dict) -> Dict:
        """通过CANoe验证结果"""
        if not self.vehicle_controller:
            return {'passed': False, 'error': 'vehicle_controller未初始化'}
        
        signal_id = expected.get('signal_id')
        expected_value = expected.get('expect')
        operator = expected.get('operator', '==')
        
        try:
            # 读取CANoe信号
            result = self.vehicle_controller.read_canoe_signal(signal_id)
            
            if not result.get('success'):
                return {'passed': False, 'error': result.get('error')}
            
            # 验证结果
            actual = result.get('value')
            
            if operator == '==':
                passed = actual == expected_value
            elif operator == '!=':
                passed = actual != expected_value
            elif operator == '>':
                passed = actual > expected_value
            elif operator == '<':
                passed = actual < expected_value
            elif operator == 'between':
                passed = expected.get('min', 0) <= actual <= expected.get('max', 0)
            else:
                passed = False
            
            return {
                'passed': passed,
                'actual': actual,
                'expected': expected_value,
                'operator': operator,
                'signal_id': signal_id
            }
            
        except Exception as e:
            logger.error(f"CANoe验证失败: {e}")
            return {'passed': False, 'error': str(e)}
    
    def _verify_state(self, expected: Dict, context: Dict) -> Dict:
        """验证状态"""
        state_name = expected.get('state')
        expected_value = expected.get('expect')
        
        try:
            # 从上下文中获取状态
            if state_name in context.get('device_state', {}):
                actual = context['device_state'][state_name]
            elif state_name in context.get('vehicle_data', {}):
                actual = context['vehicle_data'][state_name]
            elif state_name in context.get('variables', {}):
                actual = context['variables'][state_name]
            else:
                return {'passed': False, 'error': f'状态不存在: {state_name}'}
            
            passed = actual == expected_value
            
            return {
                'passed': passed,
                'actual': actual,
                'expected': expected_value,
                'state': state_name
            }
            
        except Exception as e:
            return {'passed': False, 'error': str(e)}
    
    def _verify_assertion(self, expected: Dict, context: Dict) -> Dict:
        """简单断言验证"""
        target = expected.get('target')
        expected_value = expected.get('expect')
        
        # 从上下文中获取实际值
        if target in context:
            actual = context[target]
        elif target in context.get('variables', {}):
            actual = context['variables'][target]
        elif target == 'last_step_result':
            step_results = context.get('step_results', [])
            actual = step_results[-1] if step_results else None
        else:
            actual = None
        
        passed = actual == expected_value
        
        return {
            'passed': passed,
            'actual': actual,
            'expected': expected_value,
            'target': target
        }
    
    def _parse_test_case(self, test_case_json: str) -> TestCase:
        """解析JSON测试用例"""
        try:
            data = json.loads(test_case_json)
            
            # 验证必要字段
            required_fields = ['case_id', 'name', 'steps']
            for field in required_fields:
                if field not in data:
                    raise ValueError(f"测试用例缺少必要字段: {field}")
            
            return TestCase(
                case_id=data['case_id'],
                name=data['name'],
                priority=data.get('priority', 'medium'),
                preconditions=data.get('preconditions', []),
                steps=data['steps'],
                expected_results=data.get('expected_results', []),
                tags=data.get('tags', []),
                timeout=data.get('timeout', 300),
                retry_count=data.get('retry_count', 0)
            )
            
        except json.JSONDecodeError as e:
            raise json.JSONDecodeError(f"JSON解析失败: {e}", e.doc, e.pos)
        except Exception as e:
            raise ValueError(f"用例解析失败: {e}")
    
    async def _wait_for_resume(self, context_id: str) -> None:
        """等待恢复执行"""
        logger.info(f"等待执行恢复: {context_id}")
        while context_id in self.paused_executions and self.running:
            await asyncio.sleep(1)
        logger.info(f"执行恢复: {context_id}")
    
    async def _trigger_hooks(self, hook_name: str, *args, **kwargs) -> None:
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
    
    # 执行控制方法
    def pause_execution(self, context_id: str) -> bool:
        """暂停执行"""
        if context_id in self.active_executions:
            self.paused_executions.add(context_id)
            self.active_executions[context_id]['status'] = 'paused'
            logger.info(f"暂停执行: {context_id}")
            return True
        return False
    
    def resume_execution(self, context_id: str) -> bool:
        """恢复执行"""
        if context_id in self.paused_executions:
            self.paused_executions.discard(context_id)
            if context_id in self.active_executions:
                self.active_executions[context_id]['status'] = 'running'
            logger.info(f"恢复执行: {context_id}")
            return True
        return False
    
    def stop_execution(self, context_id: str) -> bool:
        """停止执行"""
        if context_id in self.active_executions:
            self.stopped_executions.add(context_id)
            self.paused_executions.discard(context_id)
            self.active_executions[context_id]['status'] = 'stopping'
            
            # 取消任务
            if context_id in self.execution_tasks:
                self.execution_tasks[context_id].cancel()
                del self.execution_tasks[context_id]
            
            logger.info(f"停止执行: {context_id}")
            return True
        return False
    
    def get_execution_status(self, context_id: str = None) -> Dict:
        """获取执行状态"""
        if context_id:
            context = self.context_manager.get_context(context_id)
            if not context:
                return {'error': '执行上下文不存在'}
            
            execution = self.active_executions.get(context_id, {})
            
            return {
                'execution_id': context_id,
                'case_id': context['case_id'],
                'status': context['status'],
                'current_step': context['current_step'],
                'total_steps': len(context.get('step_results', [])),
                'progress': f"{context['current_step']}/{len(context.get('step_results', []))}",
                'start_time': context['start_time'],
                'duration': (datetime.now() - datetime.fromisoformat(context['start_time'])).total_seconds() if context['start_time'] else 0,
                'paused': context_id in self.paused_executions,
                'execution_status': execution.get('status', 'unknown')
            }
        else:
            # 返回所有执行的状态
            return {
                'active_count': len(self.active_executions),
                'paused_count': len(self.paused_executions),
                'stopped_count': len(self.stopped_executions),
                'executions': [
                    self.get_execution_status(ctx_id) 
                    for ctx_id in self.active_executions.keys()
                ]
            }
    
    def get_execution_result(self, context_id: str) -> Optional[Dict]:
        """获取执行结果"""
        execution = self.active_executions.get(context_id)
        if execution:
            return execution.get('result')
        return None
    
    def get_ai_stats(self) -> Dict:
        """获取AI使用统计"""
        if self.ai_model:
            return self.ai_model.get_stats()
        return {'error': 'AI模型未初始化'}
    
    def get_controller_stats(self) -> Dict:
        """获取控制器统计信息"""
        stats = self.stats.copy()
        stats['current_status'] = self.status.value
        stats['uptime'] = (datetime.now() - self.stats['start_time']).total_seconds() if self.stats['start_time'] else 0
        stats['active_executions'] = len(self.active_executions)
        stats['paused_executions'] = len(self.paused_executions)
        
        if self.ai_model:
            stats['ai'] = self.ai_model.get_stats()
        
        return stats
    
    def clear_execution(self, context_id: str) -> bool:
        """清理执行上下文"""
        if context_id in self.active_executions:
            del self.active_executions[context_id]
        
        self.paused_executions.discard(context_id)
        self.stopped_executions.discard(context_id)
        
        return self.context_manager.clear_context(context_id)
    
    def shutdown(self) -> None:
        """关闭控制器"""
        logger.info("正在关闭混合控制器...")
        self.running = False
        self.status = ControllerStatus.STOPPING
        
        # 停止所有执行
        for context_id in list(self.active_executions.keys()):
            self.stop_execution(context_id)
        
        # 等待所有任务完成
        for context_id, task in list(self.execution_tasks.items()):
            if not task.done():
                task.cancel()
        
        # 清理资源
        self.execution_queue = None
        self.active_executions.clear()
        self.paused_executions.clear()
        self.stopped_executions.clear()
        self.execution_tasks.clear()
        
        # 清理AI模型缓存
        if self.ai_model:
            self.ai_model.clear_cache()
        
        self.status = ControllerStatus.READY
        logger.info("混合控制器已关闭")


# 导出
__all__ = ['HybridController', 'ControllerStatus']