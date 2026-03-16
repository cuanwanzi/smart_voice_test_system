# core/decision_router.py
import datetime
from typing import Dict, List, Any, Optional, Callable
from enum import Enum
import math

class RoutingStrategy(Enum):
    SIMPLE = "simple"           # 简单规则匹配
    COMPLEXITY = "complexity"    # 基于复杂度
    HISTORY = "history"          # 基于历史执行数据
    HYBRID = "hybrid"            # 混合策略

class DecisionRouter:
    """决策路由 - 动态决定处理路径"""
    
    def __init__(self, rule_engine, ai_model):
        self.rule_engine = rule_engine
        self.ai_model = ai_model
        self.strategies = {}
        self.strategy_weights = {}
        self.routing_history = []
        
        # 注册默认策略
        self.register_strategy(RoutingStrategy.SIMPLE, self._simple_strategy)
        self.register_strategy(RoutingStrategy.COMPLEXITY, self._complexity_strategy)
        self.register_strategy(RoutingStrategy.HISTORY, self._history_strategy)
        self.register_strategy(RoutingStrategy.HYBRID, self._hybrid_strategy)
        
        # 默认权重
        self.strategy_weights = {
            RoutingStrategy.SIMPLE: 0.3,
            RoutingStrategy.COMPLEXITY: 0.3,
            RoutingStrategy.HISTORY: 0.2,
            RoutingStrategy.HYBRID: 0.2
        }
    
    def register_strategy(self, strategy_name: RoutingStrategy, strategy_func: Callable) -> None:
        """注册路由策略"""
        self.strategies[strategy_name] = strategy_func
    
    def set_strategy_weight(self, strategy_name: RoutingStrategy, weight: float) -> None:
        """设置策略权重"""
        self.strategy_weights[strategy_name] = weight
    
    def decide(self, step: Dict, context: Dict, preferred_strategy: RoutingStrategy = None) -> Dict:
        """决策处理方式"""
        if preferred_strategy and preferred_strategy in self.strategies:
            return self.strategies[preferred_strategy](step, context)
        
        # 使用混合策略
        return self._hybrid_strategy(step, context)
    
    def _simple_strategy(self, step: Dict, context: Dict) -> Dict:
        """简单规则匹配策略"""
        step_type = step.get('type', '')
        action = step.get('action', '')
        
        # 确定性操作使用规则
        deterministic_ops = ['click', 'input', 'wait', 'adb_command', 'canoe_command']
        ai_ops = ['understand', 'interpret', 'analyze', 'semantic_check']
        
        for op in deterministic_ops:
            if op in action or op in step_type:
                return {
                    'mode': 'rule',
                    'confidence': 1.0,
                    'reason': f'确定性操作: {action}',
                    'processor': self.rule_engine
                }
        
        for op in ai_ops:
            if op in action or op in step_type:
                return {
                    'mode': 'light_ai',
                    'confidence': 0.9,
                    'reason': f'需要AI理解: {action}',
                    'processor': self.ai_model
                }
        
        # 默认使用规则
        return {
            'mode': 'rule',
            'confidence': 0.7,
            'reason': '默认使用规则引擎',
            'processor': self.rule_engine
        }
    
    def _complexity_strategy(self, step: Dict, context: Dict) -> Dict:
        """基于复杂度策略"""
        complexity = self._calculate_complexity(step, context)
        
        if complexity < 0.3:
            return {
                'mode': 'rule',
                'confidence': 0.9,
                'reason': f'低复杂度({complexity:.2f})，使用规则引擎',
                'processor': self.rule_engine
            }
        elif complexity < 0.7:
            return {
                'mode': 'light_ai',
                'confidence': 0.8,
                'reason': f'中等复杂度({complexity:.2f})，使用轻量AI',
                'processor': self.ai_model
            }
        else:
            return {
                'mode': 'heavy_ai',
                'confidence': 0.7,
                'reason': f'高复杂度({complexity:.2f})，建议使用大模型',
                'processor': None  # 需要外部大模型
            }
    
    def _history_strategy(self, step: Dict, context: Dict) -> Dict:
        """基于历史执行数据策略"""
        step_key = f"{step.get('type')}_{step.get('action')}"
        
        # 查找历史记录
        relevant_history = [h for h in self.routing_history if h.get('step_key') == step_key]
        
        if not relevant_history:
            return self._simple_strategy(step, context)
        
        # 统计历史成功率
        success_count = sum(1 for h in relevant_history if h.get('success', False))
        total_count = len(relevant_history)
        success_rate = success_count / total_count if total_count > 0 else 0
        
        # 统计各模式的使用情况
        mode_stats = {}
        for h in relevant_history:
            mode = h.get('mode')
            if mode:
                mode_stats[mode] = mode_stats.get(mode, 0) + 1
        
        # 选择最常用的成功模式
        if mode_stats and success_rate > 0.7:
            best_mode = max(mode_stats.items(), key=lambda x: x[1])[0]
            return {
                'mode': best_mode,
                'confidence': success_rate,
                'reason': f'历史成功率{success_rate:.2f}，沿用常用模式',
                'processor': self._get_processor_by_mode(best_mode)
            }
        
        return self._simple_strategy(step, context)
    
    def _hybrid_strategy(self, step: Dict, context: Dict) -> Dict:
        """混合策略 - 综合多种因素"""
        # 获取各策略的结果
        simple_result = self._simple_strategy(step, context)
        complexity_result = self._complexity_strategy(step, context)
        history_result = self._history_strategy(step, context)
        
        # 加权投票
        mode_votes = {}
        
        # 简单策略投票
        mode = simple_result['mode']
        mode_votes[mode] = mode_votes.get(mode, 0) + self.strategy_weights[RoutingStrategy.SIMPLE]
        
        # 复杂度策略投票
        mode = complexity_result['mode']
        mode_votes[mode] = mode_votes.get(mode, 0) + self.strategy_weights[RoutingStrategy.COMPLEXITY]
        
        # 历史策略投票
        mode = history_result['mode']
        mode_votes[mode] = mode_votes.get(mode, 0) + self.strategy_weights[RoutingStrategy.HISTORY]
        
        # 选择得票最高的模式
        best_mode = max(mode_votes.items(), key=lambda x: x[1])[0]
        
        # 计算置信度
        confidence = mode_votes[best_mode] / sum(self.strategy_weights.values())
        
        return {
            'mode': best_mode,
            'confidence': confidence,
            'reason': f'混合决策选择{best_mode}，置信度{confidence:.2f}',
            'processor': self._get_processor_by_mode(best_mode),
            'alternative_modes': [m for m, v in mode_votes.items() if m != best_mode]
        }
    
    def _calculate_complexity(self, step: Dict, context: Dict) -> float:
        """计算步骤复杂度"""
        complexity = 0.0
        factors = []
        
        # 1. 参数数量
        params = step.get('params', {})
        param_count = len(params)
        complexity += min(param_count / 10, 0.3)
        factors.append(f'参数数量:{param_count}')
        
        # 2. 条件判断
        if 'conditions' in step:
            condition_count = len(step['conditions'])
            complexity += min(condition_count / 5, 0.2)
            factors.append(f'条件数量:{condition_count}')
        
        # 3. 依赖上下文
        if context and len(context) > 10:
            complexity += 0.1
            factors.append('上下文复杂')
        
        # 4. 步骤类型
        step_type = step.get('type', '')
        if 'voice' in step_type:
            complexity += 0.2
            factors.append('语音交互')
        elif 'semantic' in step_type:
            complexity += 0.3
            factors.append('语义理解')
        
        # 5. 历史执行失败率
        step_key = f"{step_type}_{step.get('action')}"
        failures = [h for h in self.routing_history if h.get('step_key') == step_key and not h.get('success')]
        if failures:
            failure_rate = len(failures) / max(len(self.routing_history), 1)
            complexity += failure_rate * 0.2
            factors.append(f'历史失败率:{failure_rate:.2f}')
        
        return min(complexity, 1.0)
    
    def _get_processor_by_mode(self, mode: str):
        """根据模式获取处理器"""
        if mode == 'rule':
            return self.rule_engine
        elif mode == 'light_ai':
            return self.ai_model
        return None
    
    def record_result(self, step: Dict, decision: Dict, success: bool) -> None:
        """记录决策结果"""
        self.routing_history.append({
            'step_key': f"{step.get('type')}_{step.get('action')}",
            'mode': decision.get('mode'),
            'confidence': decision.get('confidence'),
            'success': success,
            'timestamp': datetime.now()
        })