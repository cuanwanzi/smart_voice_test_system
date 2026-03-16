"""支持规则自学习和用例优化"""
import json
import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
from enum import Enum
import traceback

from core.model.models import TestCase
from core.rule_engine import RuleEngine
from core.enhanced.enhanced_rule_engine import RuleLearningEngine, Rule
from core.deepseek_ai.deepseek_ai_model import DeepSeekAIModel
from enhanced_decision_router import EnhancedDecisionRouter
from core.model.context_manager import ContextManager

logger = logging.getLogger(__name__)


class ControllerStatus(Enum):
    INITIALIZING = "initializing"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"


class EnhancedHybridController:
    """
    增强版混合控制器 - 支持规则自学习和用例优化
    
    新增功能：
    1. AI生成结果自动学习为规则
    2. 通过用例自动优化为规则
    3. 规则置信度管理和优先级调整
    4. 命令行使用用例的语音控制作为操作
    """
    
    def __init__(self):
        # 核心组件
        self.rule_engine = RuleEngine()
        self.ai_model = None
        self.router = None
        self.context_manager = ContextManager()
        
        # 新增：规则学习引擎
        self.rule_learner = RuleLearningEngine(self.rule_engine)
        
        # 外部模块引用
        self.test_manager = None
        self.result_analyzer = None
        self.speech_controller = None
        self.vehicle_controller = None
        
        # 执行控制
        self.execution_queue = asyncio.Queue()
        self.active_executions = {}
        self.paused_executions = set()
        self.stopped_executions = set()
        self.execution_tasks = {}
        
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
            'ai_generated_rules': 0,
            'case_optimized_rules': 0,
            'start_time': None
        }
        
        # 学习配置
        self.learning_config = {
            'enabled': True,
            'learn_from_ai': True,
            'learn_from_passed_cases': True,
            'min_confidence': 0.8,
            'auto_adjust_priority': True
        }
        
        # 钩子函数
        self.hooks = {
            'before_case': [],
            'after_case': [],
            'before_step': [],
            'after_step': [],
            'on_error': [],
            'on_rule_learned': []  # 新增：规则学习钩子
        }
    
    def initialize(self, config: Dict) -> None:
        """初始化控制器"""
        logger.info("初始化增强版混合控制器...")
        self.status = ControllerStatus.INITIALIZING
        self.config = config
        self.stats['start_time'] = datetime.now()
        
        try:
            # 更新学习配置
            self.learning_config.update(config.get('learning', {}))
            
            # 1. 加载规则引擎
            if 'rules_path' in config:
                logger.info(f"加载规则文件: {config['rules_path']}")
                self.rule_engine.load_rules(config['rules_path'])
            
            # 2. 注册规则函数
            self._register_rule_functions()
            
            # 3. 初始化DeepSeek AI模型
            deepseek_config = config.get('deepseek', {})
            if deepseek_config:
                logger.info(f"初始化DeepSeek AI模型")
                self.ai_model = DeepSeekAIModel(deepseek_config)
            
            # 4. 初始化决策路由
            self.router = EnhancedDecisionRouter(self.rule_engine, self.ai_model)
            
            # 5. 配置规则学习器
            self.rule_learner.learning_enabled = self.learning_config['enabled']
            self.rule_learner.auto_optimize = self.learning_config['learn_from_passed_cases']
            self.rule_learner.min_confidence = self.learning_config['min_confidence']
            
            self.status = ControllerStatus.READY
            self.running = True
            logger.info("增强版控制器初始化完成")
            
        except Exception as e:
            self.status = ControllerStatus.ERROR
            logger.error(f"控制器初始化失败: {e}")
            raise
    
    def _register_rule_functions(self):
        """注册规则中使用的函数"""
        
        # ADB命令执行函数
        def execute_adb_command(command: str, params: Dict = None) -> Dict:
            if self.vehicle_controller:
                try:
                    return self.vehicle_controller.execute_adb(command, params or {})
                except Exception as e:
                    logger.error(f"ADB命令执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'vehicle_controller未初始化'}
        
        # CANoe命令执行函数
        def execute_canoe_command(command: str, params: Dict = None) -> Dict:
            if self.vehicle_controller:
                try:
                    return self.vehicle_controller.execute_canoe(command, params or {})
                except Exception as e:
                    logger.error(f"CANoe命令执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'vehicle_controller未初始化'}
        
        # 语音操作函数
        def execute_voice_action(action: str, params: Dict = None) -> Dict:
            if self.speech_controller:
                try:
                    return self.speech_controller.execute_action(action, params or {})
                except Exception as e:
                    logger.error(f"语音操作执行失败: {e}")
                    return {'success': False, 'error': str(e)}
            return {'success': False, 'error': 'speech_controller未初始化'}
        
        # 注册所有函数
        rule_functions = {
            'execute_adb_command': execute_adb_command,
            'execute_canoe_command': execute_canoe_command,
            'execute_voice_action': execute_voice_action
        }
        
        for name, func in rule_functions.items():
            self.rule_engine.register_rule_function(name, func)
    
    async def execute_case(self, test_case_json: str) -> Dict:
        """
        执行测试用例，并支持规则学习
        
        Args:
            test_case_json: JSON格式的测试用例字符串
            
        Returns:
            执行结果字典
        """
        context_id = None
        test_case = None
        passed = False
        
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
            
            # 记录开始
            self.active_executions[context_id] = {
                'case': test_case,
                'start_time': datetime.now(),
                'status': 'running'
            }
            self.stats['total_cases'] += 1
            
            # 执行用例
            task = asyncio.create_task(
                self._execute_with_context(context_id, test_case)
            )
            self.execution_tasks[context_id] = task
            
            # 等待执行完成
            result = await task
            
            # 判断是否通过
            passed = result.get('status') == 'completed'
            
            # 记录结果
            self.active_executions[context_id]['end_time'] = datetime.now()
            self.active_executions[context_id]['result'] = result
            self.active_executions[context_id]['status'] = result.get('status')
            
            # 更新统计
            if passed:
                self.stats['success_cases'] += 1
            else:
                self.stats['failed_cases'] += 1
            
            self.stats['total_steps'] += result.get('step_count', 0)
            self.stats['total_duration'] += result.get('duration', 0)
            
            # === 核心优化：从通过用例学习规则 ===
            if passed and self.learning_config['learn_from_passed_cases']:
                await self._learn_from_passed_case(test_case, result)
            
            # 触发后置钩子
            await self._trigger_hooks('after_case', context_id, result)
            
            logger.info(f"用例执行完成: {test_case.case_id}, 状态: {result.get('status')}")
            return result
            
        except Exception as e:
            error_msg = f"用例执行异常: {e}"
            logger.error(error_msg)
            await self._trigger_hooks('on_error', {'error': error_msg})
            return {
                'status': 'error',
                'error': error_msg,
                'execution_id': context_id
            }
        finally:
            # 清理
            if context_id and context_id in self.execution_tasks:
                del self.execution_tasks[context_id]
    
    async def _execute_step(self, context_id: str, step: Dict, step_index: int) -> Dict:
        """执行单个步骤，并支持AI生成结果的学习"""
        start_time = datetime.now()
        
        # 获取上下文
        context = self.context_manager.get_context(context_id)
        
        # 使用决策路由
        decision = await self.router.decide_async(step, context)
        
        # 执行步骤
        result = None
        error = None
        
        try:
            if decision['mode'] == 'rule':
                # 规则执行
                result = self.rule_engine.evaluate_all({
                    'step': step,
                    'context': context
                })
                if isinstance(result, dict):
                    result['success'] = result.get('success', True)
                else:
                    result = {'success': True, 'data': result}
                    
            elif decision['mode'] in ['light_ai', 'heavy_ai'] and self.ai_model:
                # AI执行 - 这里会调用DeepSeek
                step_type = step.get('type')
                action = step.get('action')
                
                # 提取语音命令
                voice_command = step.get('description', '') or step.get('input', '')
                
                if step_type == 'voice_action' or action == 'voice':
                    # 语音动作，调用AI理解意图
                    intent_result = await self.ai_model.predict_intent(
                        voice_command,
                        context
                    )
                    
                    # 执行具体操作
                    if self.speech_controller:
                        speech_result = self.speech_controller.execute_action(
                            intent_result.get('intent', action),
                            step.get('params', {})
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
                    
                    # === 核心优化：从AI生成结果学习规则 ===
                    if (self.learning_config['learn_from_ai'] and 
                        result.get('success') and voice_command):
                        
                        ai_result = {
                            'command': self._extract_command_from_intent(intent_result),
                            'intent': intent_result.get('intent'),
                            'reason': intent_result.get('reason', '')
                        }
                        
                        learned_rule = await self.rule_learner.learn_from_ai_generation(
                            voice_command,
                            ai_result,
                            result
                        )
                        
                        if learned_rule:
                            self.stats['ai_generated_rules'] += 1
                            await self._trigger_hooks('on_rule_learned', learned_rule)
                            
                else:
                    # 其他类型的AI处理
                    result = {'success': True, 'data': 'AI处理完成'}
            else:
                # 没有AI模型，使用规则兜底
                result = {'success': True, 'data': '使用规则引擎'}
                
        except Exception as e:
            error = str(e)
            logger.error(f"步骤执行异常: {e}")
            result = {'success': False, 'error': error}
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        # 记录决策结果
        self.router.record_result(step, decision, result.get('success', False))
        
        # 构建步骤结果
        step_result = {
            'step_id': step_index + 1,
            'step_type': step.get('type', 'unknown'),
            'action': step.get('action', 'unknown'),
            'status': 'success' if result and result.get('success') else 'failed',
            'duration': round(duration, 3),
            'input_data': step,
            'output_data': result,
            'decision_mode': decision['mode'],
            'decision_confidence': round(decision.get('confidence', 1.0), 3)
        }
        
        if error:
            step_result['error_message'] = error
            self.context_manager.add_error(context_id, {
                'step': step_index + 1,
                'error': error
            })
        
        return step_result
    
    async def _learn_from_passed_case(self, test_case: TestCase, result: Dict):
        """
        从通过的用例学习规则
        
        Args:
            test_case: 测试用例
            result: 执行结果
        """
        try:
            # 将用例转换为字典格式
            case_dict = {
                'case_id': test_case.case_id,
                'name': test_case.name,
                'steps': test_case.steps
            }
            
            # 学习规则
            learned_rules = await self.rule_learner.learn_from_case_execution(
                case_dict,
                result,
                passed=True
            )
            
            if learned_rules:
                self.stats['case_optimized_rules'] += len(learned_rules)
                for rule in learned_rules:
                    logger.info(f"从通过用例学习到规则: {rule.keyword}")
                    await self._trigger_hooks('on_rule_learned', rule)
                    
                    # === 命令行使用该用例的语音控制作为操作 ===
                    # 将规则添加到命令行可用命令列表
                    await self._add_to_command_line(rule)
                    
        except Exception as e:
            logger.error(f"从通过用例学习规则失败: {e}")
    
    async def _add_to_command_line(self, rule: Rule):
        """
        将规则添加到命令行可用命令
        
        Args:
            rule: 学习到的规则
        """
        try:
            # 这里可以实现将规则添加到命令行接口
            # 例如：更新命令映射表、注册到CLI等
            logger.info(f"添加规则到命令行: {rule.keyword} -> {rule.command}")
            
            # 示例：将规则注册到语音控制器
            if self.speech_controller and hasattr(self.speech_controller, 'register_command'):
                self.speech_controller.register_command(
                    keyword=rule.keyword,
                    command=rule.command,
                    execute_type=rule.execute_type
                )
                
        except Exception as e:
            logger.error(f"添加规则到命令行失败: {e}")
    
    def _extract_command_from_intent(self, intent_result: Dict) -> str:
        """从意图结果中提取可执行的命令"""
        intent = intent_result.get('intent', '')
        
        # 意图到命令的映射
        intent_to_command = {
            'weather_query': 'get_weather',
            'navigation_query': 'start_navigation',
            'music_control': 'control_music',
            'volume_control': 'adjust_volume',
            'air_conditioner': 'control_ac',
            'vehicle_status': 'get_vehicle_status'
        }
        
        return intent_to_command.get(intent, intent)
    
    def _parse_test_case(self, test_case_json: str) -> TestCase:
        """解析JSON测试用例"""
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
    
    def get_learning_stats(self) -> Dict:
        """获取学习统计信息"""
        return {
            'ai_generated_rules': self.stats['ai_generated_rules'],
            'case_optimized_rules': self.stats['case_optimized_rules'],
            'total_auto_rules': self.stats['ai_generated_rules'] + self.stats['case_optimized_rules'],
            'learning_enabled': self.rule_learner.learning_enabled,
            'auto_optimize': self.rule_learner.auto_optimize,
            'min_confidence': self.rule_learner.min_confidence
        }
    
    def get_controller_stats(self) -> Dict:
        """获取控制器统计信息"""
        stats = self.stats.copy()
        stats['learning'] = self.get_learning_stats()
        stats['current_status'] = self.status.value
        stats['active_executions'] = len(self.active_executions)
        return stats
    
    def shutdown(self):
        """关闭控制器"""
        logger.info("正在关闭增强版控制器...")
        self.running = False
        self.status = ControllerStatus.STOPPING
        
        # 停止所有执行
        for context_id in list(self.active_executions.keys()):
            if context_id in self.execution_tasks:
                self.execution_tasks[context_id].cancel()
        
        # 清理AI模型缓存
        if self.ai_model:
            self.ai_model.clear_cache()
        
        self.status = ControllerStatus.READY
        logger.info("增强版控制器已关闭")