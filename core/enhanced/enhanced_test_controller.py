#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
enhanced_test_controller.py - 增强版测试控制器，支持人工审核
"""

import json
import asyncio
import logging
from typing import Dict, List, Any, Optional, Callable
from datetime import datetime
from enum import Enum
import traceback

from .enhanced_rule_engine import RuleLearningEngine, RuleDatabase, Rule, RuleCandidate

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
    增强版混合控制器 - 支持人工审核的规则学习
    """
    
    def __init__(self, review_callback: Callable = None):
        # 核心组件
        self.rule_db = RuleDatabase()
        self.rule_learner = RuleLearningEngine(self.rule_db, review_callback)
        
        # 外部模块引用
        self.speech_controller = None
        self.vehicle_controller = None
        
        # 执行控制
        self.active_executions = {}
        self.status = ControllerStatus.INITIALIZING
        self.config = {}
        self.running = False
        
        # 统计信息
        self.stats = {
            'total_cases': 0,
            'success_cases': 0,
            'failed_cases': 0,
            'proposed_rules': 0,
            'approved_rules': 0,
            'rejected_rules': 0,
            'start_time': None
        }
        
        # 学习配置
        self.learning_config = {
            'enabled': True,
            'propose_from_ai': True,
            'propose_from_passed_cases': True,
            'min_confidence': 0.8,
            'require_review': True
        }
        
        # 钩子函数
        self.hooks = {
            'on_rule_proposed': [],
            'on_rule_reviewed': []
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
            
            # 配置规则学习器
            self.rule_learner.learning_enabled = self.learning_config['enabled']
            self.rule_learner.auto_optimize = self.learning_config['propose_from_passed_cases']
            
            self.status = ControllerStatus.READY
            self.running = True
            logger.info("增强版控制器初始化完成")
            
        except Exception as e:
            self.status = ControllerStatus.ERROR
            logger.error(f"控制器初始化失败: {e}")
            raise
    
    def inject_modules(self, speech_controller=None, vehicle_controller=None):
        """注入依赖模块"""
        if speech_controller:
            self.speech_controller = speech_controller
            logger.info("注入语音控制器")
        
        if vehicle_controller:
            self.vehicle_controller = vehicle_controller
            logger.info("注入车辆控制器")
    
    async def execute_case(self, test_case_json: str) -> Dict:
        """
        执行测试用例，并提议新规则（需审核）
        """
        context_id = None
        test_case = None
        passed = False
        
        try:
            # 解析用例
            logger.info("解析测试用例...")
            test_case = self._parse_test_case(test_case_json)
            
            # 记录开始
            context_id = f"exec_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            self.active_executions[context_id] = {
                'case': test_case,
                'start_time': datetime.now(),
                'status': 'running'
            }
            self.stats['total_cases'] += 1
            
            # 执行用例（模拟）
            result = await self._execute_test_case(test_case)
            
            # 判断是否通过
            passed = result.get('status') == 'completed'
            
            # 记录结果
            self.active_executions[context_id]['end_time'] = datetime.now()
            self.active_executions[context_id]['result'] = result
            
            # 更新统计
            if passed:
                self.stats['success_cases'] += 1
            else:
                self.stats['failed_cases'] += 1
            
            # === 从通过的用例提议新规则（需审核） ===
            if (passed and self.learning_config['propose_from_passed_cases'] and 
                self.learning_config['enabled']):
                await self._propose_rules_from_case(test_case, result)
            
            logger.info(f"用例执行完成: {test_case.get('case_id')}, 状态: {result.get('status')}")
            return result
            
        except Exception as e:
            error_msg = f"用例执行异常: {e}"
            logger.error(error_msg)
            return {
                'status': 'error',
                'error': error_msg,
                'execution_id': context_id
            }
        finally:
            # 清理
            if context_id and context_id in self.active_executions:
                del self.active_executions[context_id]
    
    async def _execute_test_case(self, test_case: Dict) -> Dict:
        """模拟执行测试用例"""
        steps = test_case.get('steps', [])
        step_results = []
        
        for i, step in enumerate(steps):
            # 模拟步骤执行
            step_result = {
                'step_id': i + 1,
                'step_type': step.get('type', 'unknown'),
                'action': step.get('action', 'unknown'),
                'status': 'success',
                'output_data': {'success': True}
            }
            step_results.append(step_result)
            
            # 如果是语音步骤，尝试提议规则
            if (step.get('type') == 'voice_action' and 
                self.learning_config['propose_from_ai'] and
                self.learning_config['enabled']):
                
                voice_command = step.get('description', '') or step.get('input', '')
                if voice_command:
                    # 模拟AI结果
                    ai_result = {
                        'command': step.get('params', {}).get('command', 'unknown_command'),
                        'intent': 'unknown',
                        'reason': 'AI理解'
                    }
                    
                    execution_result = {
                        'success': True,
                        'confidence': 0.85
                    }
                    
                    candidate = await self.rule_learner.propose_rule_from_ai(
                        voice_command,
                        ai_result,
                        execution_result
                    )
                    
                    if candidate:
                        self.stats['proposed_rules'] += 1
                        await self._trigger_hooks('on_rule_proposed', candidate)
        
        return {
            'status': 'completed',
            'case_id': test_case.get('case_id'),
            'case_name': test_case.get('name'),
            'step_count': len(steps),
            'step_results': step_results,
            'duration': 1.5
        }
    
    async def _propose_rules_from_case(self, test_case: Dict, result: Dict):
        """从通过的用例提议新规则（需审核）"""
        try:
            proposed = await self.rule_learner.propose_rule_from_case(
                test_case,
                result,
                passed=True
            )
            
            if proposed:
                count = len(proposed)
                self.stats['proposed_rules'] += count
                for candidate in proposed:
                    logger.info(f"从通过用例提议规则（待审核）: {candidate.keyword}")
                    await self._trigger_hooks('on_rule_proposed', candidate)
                    
        except Exception as e:
            logger.error(f"从通过用例提议规则失败: {e}")
    
    async def review_rule(self, 
                          candidate_id: str, 
                          approved: bool, 
                          reviewer: str = "admin",
                          comment: str = "") -> Dict:
        """
        审核规则
        """
        try:
            # 执行审核
            rule = await self.rule_learner.review_candidate(
                candidate_id, 
                approved, 
                reviewer, 
                comment
            )
            
            # 更新统计
            if approved:
                self.stats['approved_rules'] += 1
            else:
                self.stats['rejected_rules'] += 1
            
            # 获取候选信息
            candidate = self.rule_learner.get_candidate(candidate_id)
            
            # 触发钩子
            await self._trigger_hooks('on_rule_reviewed', {
                'candidate_id': candidate_id,
                'approved': approved,
                'rule': rule,
                'candidate': candidate
            })
            
            return {
                'success': True,
                'approved': approved,
                'rule_id': rule.rule_id if rule else None,
                'candidate_id': candidate_id,
                'keyword': candidate.keyword if candidate else None
            }
            
        except Exception as e:
            logger.error(f"审核规则失败: {e}")
            return {
                'success': False,
                'error': str(e),
                'candidate_id': candidate_id
            }
    
    def get_pending_reviews(self) -> List[Dict]:
        """获取待审核规则列表"""
        candidates = self.rule_learner.get_pending_candidates()
        return [c.to_display_dict() for c in candidates]
    
    def get_candidate_for_display(self, candidate_id: str) -> Optional[Dict]:
        """获取用于显示的候选规则"""
        candidate = self.rule_learner.get_candidate(candidate_id)
        return candidate.to_display_dict() if candidate else None
    
    async def batch_review(self, 
                           reviews: List[Dict], 
                           reviewer: str = "admin") -> List[Dict]:
        """
        批量审核规则
        """
        results = []
        for review in reviews:
            result = await self.review_rule(
                review['candidate_id'],
                review.get('approved', False),
                reviewer,
                review.get('comment', '')
            )
            results.append(result)
        return results
    
    def get_learning_stats(self) -> Dict:
        """获取学习统计信息"""
        db_stats = self.rule_db.get_statistics()
        return {
            'pending_reviews': db_stats['pending'],
            'approved_rules': db_stats['approved'],
            'rejected_rules': db_stats['rejected'],
            'proposed_rules': db_stats['total'],
            'learning_enabled': self.rule_learner.learning_enabled,
            'require_review': self.learning_config['require_review']
        }
    
    def _parse_test_case(self, test_case_json: str) -> Dict:
        """解析JSON测试用例"""
        try:
            return json.loads(test_case_json)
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
    
    def get_controller_stats(self) -> Dict:
        """获取控制器统计信息"""
        stats = self.stats.copy()
        stats['learning'] = self.get_learning_stats()
        stats['current_status'] = self.status.value
        return stats
    
    def shutdown(self):
        """关闭控制器"""
        logger.info("正在关闭增强版控制器...")
        self.running = False
        self.status = ControllerStatus.READY
        logger.info("增强版控制器已关闭")