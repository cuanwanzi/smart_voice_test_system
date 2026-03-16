"""支持自学习和用例优化"""
import os
import re
import json
import sqlite3
import pandas as pd
import logging
from typing import Dict, List, Any, Optional, Union, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
import hashlib
import threading
import time
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)


@dataclass
class Rule:
    """规则定义 - 支持自学习"""
    rule_id: str
    keyword: str  # 匹配关键字
    execute_type: str  # 执行类型：adb, canoe, voice, script等
    command: str  # 执行的命令
    name: str = ""  # 规则名称
    description: str = ""  # 规则描述
    enabled: bool = True  # 是否启用
    priority: int = 100  # 优先级（数字越小优先级越高）
    case_sensitive: bool = False  # 是否区分大小写
    match_mode: str = "contains"  # 匹配模式
    similarity_threshold: float = 0.8  # 模糊匹配相似度阈值
    category: str = "general"  # 分类
    tags: str = ""  # 标签，用逗号分隔
    created_time: str = ""  # 创建时间
    updated_time: str = ""  # 更新时间
    source: str = "manual"  # 来源: manual, ai_generated, case_optimized
    usage_count: int = 0  # 使用次数
    success_count: int = 0  # 成功次数
    confidence: float = 1.0  # 置信度
    voice_command: str = ""  # 原始语音命令
    
    # 数据库字段
    _excel_file: str = field(default="", repr=False, compare=False)
    _excel_sheet: str = field(default="", repr=False, compare=False)
    _excel_row: int = field(default=0, repr=False, compare=False)
    _last_sync_time: str = field(default="", repr=False, compare=False)
    
    def __post_init__(self):
        """初始化后处理"""
        if not self.name and self.keyword:
            self.name = f"规则_{self.keyword}"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'rule_id': self.rule_id,
            'keyword': self.keyword,
            'execute_type': self.execute_type,
            'command': self.command,
            'name': self.name,
            'description': self.description,
            'enabled': self.enabled,
            'priority': self.priority,
            'case_sensitive': self.case_sensitive,
            'match_mode': self.match_mode,
            'similarity_threshold': self.similarity_threshold,
            'category': self.category,
            'tags': self.tags,
            'created_time': self.created_time,
            'updated_time': self.updated_time,
            'source': self.source,
            'usage_count': self.usage_count,
            'success_count': self.success_count,
            'confidence': self.confidence,
            'voice_command': self.voice_command
        }
    
    def match(self, text: str) -> bool:
        """检查文本是否匹配关键字"""
        if not text or not self.keyword:
            return False
        
        text = str(text)
        keyword = str(self.keyword)
        
        # 包含匹配（默认模式）
        if self.case_sensitive:
            return keyword in text
        return keyword.lower() in text.lower()
    
    def update_stats(self, success: bool):
        """更新使用统计"""
        self.usage_count += 1
        if success:
            self.success_count += 1
        self.confidence = self.success_count / self.usage_count if self.usage_count > 0 else 0


class RuleLearningEngine:
    """规则学习引擎 - 负责从AI生成和用例执行中学习新规则"""
    
    def __init__(self, rule_engine):
        self.rule_engine = rule_engine
        self.learning_enabled = True
        self.auto_optimize = True
        self.min_confidence = 0.8  # 最小置信度要求
        self.min_usage_count = 3   # 最小使用次数要求
        
    async def learn_from_ai_generation(self, 
                                        voice_command: str,
                                        ai_result: Dict,
                                        execution_result: Dict) -> Optional[Rule]:
        """
        从AI生成结果中学习规则
        
        Args:
            voice_command: 原始语音命令
            ai_result: AI生成的结果
            execution_result: 执行结果
            
        Returns:
            生成的规则，如果成功则返回Rule对象
        """
        if not self.learning_enabled:
            return None
            
        try:
            # 检查AI是否生成了可执行的命令
            if not ai_result or not execution_result:
                return None
                
            # 提取命令信息
            execute_type = self._extract_execute_type(ai_result)
            command = self._extract_command(ai_result)
            
            if not execute_type or not command:
                return None
                
            # 检查命令是否可执行
            if not execution_result.get('success', False):
                logger.debug(f"AI生成的命令执行失败，不学习: {command}")
                return None
                
            # 检查是否已存在相似规则
            existing_rules = self.rule_engine.match_rules(voice_command)
            if existing_rules:
                # 更新现有规则的统计信息
                for rule in existing_rules[:1]:  # 只更新最高优先级的
                    rule.update_stats(True)
                    self.rule_engine.update_rule(rule)
                    logger.info(f"更新现有规则统计: {rule.keyword}, 使用次数: {rule.usage_count}")
                return existing_rules[0]
            
            # 生成新规则ID
            rule_id = self._generate_rule_id(voice_command, execute_type)
            
            # 创建新规则
            new_rule = Rule(
                rule_id=rule_id,
                keyword=voice_command,
                execute_type=execute_type,
                command=command,
                name=f"AI生成_{voice_command[:20]}",
                description=f"从AI生成学习: {ai_result.get('reason', '')}",
                enabled=True,
                priority=50,  # AI生成的规则给予中等优先级
                match_mode="contains",
                category=self._extract_category(ai_result),
                tags="ai_generated,auto_learned",
                created_time=datetime.now().isoformat(),
                updated_time=datetime.now().isoformat(),
                source="ai_generated",
                usage_count=1,
                success_count=1 if execution_result.get('success') else 0,
                confidence=execution_result.get('confidence', 0.8),
                voice_command=voice_command
            )
            
            # 添加到规则库
            success = self.rule_engine.add_rule(new_rule)
            if success:
                logger.info(f"从AI生成学习到新规则: {voice_command} -> {command}")
                return new_rule
            else:
                logger.warning(f"添加AI生成规则失败: {voice_command}")
                return None
                
        except Exception as e:
            logger.error(f"从AI生成学习规则失败: {e}")
            return None
    
    async def learn_from_case_execution(self, 
                                         test_case: Dict,
                                         execution_result: Dict,
                                         passed: bool) -> Optional[List[Rule]]:
        """
        从测试用例执行中学习规则
        
        Args:
            test_case: 测试用例
            execution_result: 执行结果
            passed: 是否通过
            
        Returns:
            生成的规则列表
        """
        if not self.learning_enabled or not passed or not self.auto_optimize:
            return None
            
        try:
            learned_rules = []
            
            # 提取用例中的语音控制步骤
            steps = test_case.get('steps', [])
            for step in steps:
                if step.get('type') == 'voice_action' or 'voice' in step.get('action', ''):
                    voice_command = step.get('description', '') or step.get('input', '')
                    if not voice_command:
                        continue
                    
                    # 检查是否已存在规则
                    existing = self.rule_engine.match_rules(voice_command)
                    if existing:
                        # 更新现有规则
                        for rule in existing:
                            rule.update_stats(True)
                            rule.priority = max(1, rule.priority - 5)  # 提高优先级
                            self.rule_engine.update_rule(rule)
                        continue
                    
                    # 从步骤中提取命令
                    execute_type = self._extract_execute_type_from_step(step)
                    command = self._extract_command_from_step(step)
                    
                    if not execute_type or not command:
                        continue
                    
                    # 创建新规则
                    new_rule = Rule(
                        rule_id=self._generate_rule_id(voice_command, execute_type),
                        keyword=voice_command,
                        execute_type=execute_type,
                        command=command,
                        name=f"用例优化_{test_case.get('case_id', '')}",
                        description=f"从通过用例优化: {test_case.get('name', '')}",
                        enabled=True,
                        priority=30,  # 用例优化的规则给予较高优先级
                        match_mode="contains",
                        category=self._extract_category_from_step(step),
                        tags=f"case_optimized,{test_case.get('case_id', '')}",
                        created_time=datetime.now().isoformat(),
                        updated_time=datetime.now().isoformat(),
                        source="case_optimized",
                        usage_count=1,
                        success_count=1,
                        confidence=1.0,
                        voice_command=voice_command
                    )
                    
                    if self.rule_engine.add_rule(new_rule):
                        learned_rules.append(new_rule)
                        logger.info(f"从通过用例学习到新规则: {voice_command}")
            
            return learned_rules if learned_rules else None
            
        except Exception as e:
            logger.error(f"从用例执行学习规则失败: {e}")
            return None
    
    def _extract_execute_type(self, ai_result: Dict) -> str:
        """从AI结果中提取执行类型"""
        # 从命令中推断类型
        command = ai_result.get('command', '')
        if 'adb' in command.lower():
            return 'adb'
        elif 'canoe' in command.lower():
            return 'canoe'
        elif 'voice' in command.lower() or 'speak' in command.lower():
            return 'voice'
        elif 'script' in command.lower() or '.sh' in command or '.py' in command:
            return 'script'
        else:
            return 'general'
    
    def _extract_command(self, ai_result: Dict) -> str:
        """从AI结果中提取命令"""
        # 尝试从不同字段获取命令
        return (ai_result.get('command') or 
                ai_result.get('action') or 
                ai_result.get('response') or 
                '')
    
    def _extract_execute_type_from_step(self, step: Dict) -> str:
        """从步骤中提取执行类型"""
        step_type = step.get('type', '')
        action = step.get('action', '')
        
        if 'adb' in step_type or 'adb' in action:
            return 'adb'
        elif 'canoe' in step_type or 'canoe' in action:
            return 'canoe'
        elif 'voice' in step_type or 'voice' in action:
            return 'voice'
        else:
            return 'general'
    
    def _extract_command_from_step(self, step: Dict) -> str:
        """从步骤中提取命令"""
        return (step.get('command') or 
                step.get('action') or 
                step.get('params', {}).get('command') or 
                '')
    
    def _extract_category(self, ai_result: Dict) -> str:
        """从AI结果中提取分类"""
        intent = ai_result.get('intent', '')
        if intent:
            return intent
        return 'general'
    
    def _extract_category_from_step(self, step: Dict) -> str:
        """从步骤中提取分类"""
        return step.get('category', 'general')
    
    def _generate_rule_id(self, keyword: str, execute_type: str) -> str:
        """生成规则ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        key_hash = hashlib.md5(f"{keyword}_{execute_type}".encode()).hexdigest()[:8]
        return f"auto_{timestamp}_{key_hash}"