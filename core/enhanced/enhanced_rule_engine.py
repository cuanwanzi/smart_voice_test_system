"""
enhanced_rule_engine.py - 增强版规则引擎，支持人工审核
"""

import asyncio
import os
import re
import json
import sqlite3
import pandas as pd
import logging
from typing import Dict, List, Any, Optional, Union, Tuple, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import hashlib
import threading
import time
from enum import Enum

logger = logging.getLogger(__name__)


class RuleStatus(Enum):
    """规则状态"""
    PENDING = "pending"      # 待审核
    APPROVED = "approved"    # 已通过
    REJECTED = "rejected"    # 已拒绝
    DISABLED = "disabled"    # 已禁用


class RuleSource(Enum):
    """规则来源"""
    MANUAL = "manual"           # 手动创建
    AI_GENERATED = "ai_generated"  # AI生成
    CASE_OPTIMIZED = "case_optimized"  # 用例优化


@dataclass
class Rule:
    """规则定义 - 支持人工审核"""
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
    
    # 新增字段
    source: str = "manual"  # 来源: manual, ai_generated, case_optimized
    status: str = "approved"  # 状态: pending, approved, rejected, disabled
    usage_count: int = 0  # 使用次数
    success_count: int = 0  # 成功次数
    confidence: float = 1.0  # 置信度
    voice_command: str = ""  # 原始语音命令
    
    # 审核相关字段
    reviewer: str = ""  # 审核人
    review_time: str = ""  # 审核时间
    review_comment: str = ""  # 审核意见
    candidate_id: str = ""  # 关联的候选规则ID
    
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
            'status': self.status,
            'usage_count': self.usage_count,
            'success_count': self.success_count,
            'confidence': self.confidence,
            'voice_command': self.voice_command,
            'reviewer': self.reviewer,
            'review_time': self.review_time,
            'review_comment': self.review_comment,
            'candidate_id': self.candidate_id
        }
    
    def match(self, text: str) -> bool:
        """检查文本是否匹配关键字"""
        if not text or not self.keyword or self.status != "approved":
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


@dataclass
class RuleCandidate:
    """规则候选 - 待审核的规则"""
    candidate_id: str
    keyword: str
    execute_type: str
    command: str
    name: str = ""
    description: str = ""
    source: str = "ai_generated"
    voice_command: str = ""
    confidence: float = 0.0
    execution_result: Dict = field(default_factory=dict)
    created_time: str = ""
    status: str = "pending"  # pending, approved, rejected
    reviewer: str = ""
    review_time: str = ""
    review_comment: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'candidate_id': self.candidate_id,
            'keyword': self.keyword,
            'execute_type': self.execute_type,
            'command': self.command,
            'name': self.name,
            'description': self.description,
            'source': self.source,
            'voice_command': self.voice_command,
            'confidence': self.confidence,
            'execution_result': json.dumps(self.execution_result, ensure_ascii=False),
            'created_time': self.created_time,
            'status': self.status,
            'reviewer': self.reviewer,
            'review_time': self.review_time,
            'review_comment': self.review_comment
        }
    
    def to_display_dict(self) -> Dict[str, Any]:
        """转换为显示用的字典"""
        return {
            'candidate_id': self.candidate_id,
            'keyword': self.keyword,
            'execute_type': self.execute_type,
            'command': self.command,
            'name': self.name,
            'description': self.description,
            'source': self.source,
            'voice_command': self.voice_command,
            'confidence': f"{self.confidence:.2%}",
            'created_time': self.created_time,
            'execution_result': json.dumps(self.execution_result, indent=2, ensure_ascii=False)
        }


class RuleDatabase:
    """规则数据库管理器"""
    
    def __init__(self, db_path: Optional[str] = None):
        """初始化数据库"""
        if db_path:
            self.db_path = Path(db_path)
        else:
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent  # 从core目录向上两级到项目根目录
            self.db_path = project_root / "data" / "rule" / "rule_cache.db"
        
        # 确保目录存在
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 创建规则表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS rules (
                rule_id TEXT PRIMARY KEY,
                keyword TEXT NOT NULL,
                execute_type TEXT NOT NULL,
                command TEXT NOT NULL,
                name TEXT,
                description TEXT,
                enabled INTEGER DEFAULT 1,
                priority INTEGER DEFAULT 100,
                case_sensitive INTEGER DEFAULT 0,
                match_mode TEXT DEFAULT 'contains',
                similarity_threshold REAL DEFAULT 0.8,
                category TEXT DEFAULT 'general',
                tags TEXT,
                created_time TEXT,
                updated_time TEXT,
                source TEXT DEFAULT 'manual',
                status TEXT DEFAULT 'approved',
                usage_count INTEGER DEFAULT 0,
                success_count INTEGER DEFAULT 0,
                confidence REAL DEFAULT 1.0,
                voice_command TEXT,
                reviewer TEXT,
                review_time TEXT,
                review_comment TEXT,
                candidate_id TEXT,
                excel_file TEXT,
                excel_sheet TEXT,
                excel_row INTEGER,
                last_sync_time TEXT
            )
        ''')
        
        # 创建候选规则表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS rule_candidates (
                candidate_id TEXT PRIMARY KEY,
                keyword TEXT NOT NULL,
                execute_type TEXT NOT NULL,
                command TEXT NOT NULL,
                name TEXT,
                description TEXT,
                source TEXT,
                voice_command TEXT,
                confidence REAL,
                execution_result TEXT,
                created_time TEXT,
                status TEXT DEFAULT 'pending',
                reviewer TEXT,
                review_time TEXT,
                review_comment TEXT
            )
        ''')
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_rule_status ON rules(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_candidate_status ON rule_candidates(status)')
        
        conn.commit()
        conn.close()
        logger.info(f"数据库初始化完成: {self.db_path}")
    
    def save_rules(self, rules: List[Rule]):
        """保存规则"""
        if not rules:
            return
        
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            for rule in rules:
                rule_dict = rule.to_dict()
                cursor.execute('''
                    INSERT OR REPLACE INTO rules (
                        rule_id, keyword, execute_type, command, name, description,
                        enabled, priority, case_sensitive, match_mode, similarity_threshold,
                        category, tags, created_time, updated_time, source, status,
                        usage_count, success_count, confidence, voice_command,
                        reviewer, review_time, review_comment, candidate_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    rule_dict['rule_id'], rule_dict['keyword'], rule_dict['execute_type'],
                    rule_dict['command'], rule_dict['name'], rule_dict['description'],
                    1 if rule_dict['enabled'] else 0, rule_dict['priority'],
                    1 if rule_dict['case_sensitive'] else 0, rule_dict['match_mode'],
                    rule_dict['similarity_threshold'], rule_dict['category'], rule_dict['tags'],
                    rule_dict['created_time'], rule_dict['updated_time'], rule_dict['source'],
                    rule_dict['status'], rule_dict['usage_count'], rule_dict['success_count'],
                    rule_dict['confidence'], rule_dict['voice_command'], rule_dict['reviewer'],
                    rule_dict['review_time'], rule_dict['review_comment'], rule_dict['candidate_id']
                ))
            
            conn.commit()
            logger.info(f"已保存 {len(rules)} 条规则")
            
        except Exception as e:
            logger.error(f"保存规则失败: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def load_rules(self, status: str = "approved") -> List[Rule]:
        """加载规则"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM rules WHERE status = ? ORDER BY priority', (status,))
            rows = cursor.fetchall()
            
            rules = []
            for row in rows:
                rule_dict = dict(row)
                rule_dict['enabled'] = bool(rule_dict['enabled'])
                rule_dict['case_sensitive'] = bool(rule_dict['case_sensitive'])
                
                rule = Rule(
                    rule_id=rule_dict['rule_id'],
                    keyword=rule_dict['keyword'],
                    execute_type=rule_dict['execute_type'],
                    command=rule_dict['command'],
                    name=rule_dict['name'],
                    description=rule_dict['description'],
                    enabled=rule_dict['enabled'],
                    priority=rule_dict['priority'],
                    case_sensitive=rule_dict['case_sensitive'],
                    match_mode=rule_dict['match_mode'],
                    similarity_threshold=rule_dict['similarity_threshold'],
                    category=rule_dict['category'],
                    tags=rule_dict['tags'],
                    created_time=rule_dict['created_time'],
                    updated_time=rule_dict['updated_time'],
                    source=rule_dict['source'],
                    status=rule_dict['status'],
                    usage_count=rule_dict['usage_count'],
                    success_count=rule_dict['success_count'],
                    confidence=rule_dict['confidence'],
                    voice_command=rule_dict['voice_command'],
                    reviewer=rule_dict['reviewer'],
                    review_time=rule_dict['review_time'],
                    review_comment=rule_dict['review_comment'],
                    candidate_id=rule_dict['candidate_id']
                )
                rules.append(rule)
            
            return rules
            
        finally:
            conn.close()
    
    def save_candidate(self, candidate: RuleCandidate):
        """保存候选规则"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO rule_candidates 
                (candidate_id, keyword, execute_type, command, name, description, 
                 source, voice_command, confidence, execution_result, created_time, 
                 status, reviewer, review_time, review_comment)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                candidate.candidate_id,
                candidate.keyword,
                candidate.execute_type,
                candidate.command,
                candidate.name,
                candidate.description,
                candidate.source,
                candidate.voice_command,
                candidate.confidence,
                json.dumps(candidate.execution_result, ensure_ascii=False),
                candidate.created_time,
                candidate.status,
                candidate.reviewer,
                candidate.review_time,
                candidate.review_comment
            ))
            
            conn.commit()
            
        except Exception as e:
            logger.error(f"保存候选规则失败: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def load_candidates(self, status: str = "pending") -> List[RuleCandidate]:
        """加载候选规则"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM rule_candidates WHERE status = ? ORDER BY created_time DESC', (status,))
            rows = cursor.fetchall()
            
            candidates = []
            for row in rows:
                candidate = RuleCandidate(
                    candidate_id=row['candidate_id'],
                    keyword=row['keyword'],
                    execute_type=row['execute_type'],
                    command=row['command'],
                    name=row['name'],
                    description=row['description'],
                    source=row['source'],
                    voice_command=row['voice_command'],
                    confidence=row['confidence'],
                    execution_result=json.loads(row['execution_result']),
                    created_time=row['created_time'],
                    status=row['status'],
                    reviewer=row['reviewer'],
                    review_time=row['review_time'],
                    review_comment=row['review_comment']
                )
                candidates.append(candidate)
            
            return candidates
            
        finally:
            conn.close()
    
    def update_candidate_status(self, candidate: RuleCandidate):
        """更新候选规则状态"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                UPDATE rule_candidates 
                SET status = ?, reviewer = ?, review_time = ?, review_comment = ?
                WHERE candidate_id = ?
            ''', (
                candidate.status,
                candidate.reviewer,
                candidate.review_time,
                candidate.review_comment,
                candidate.candidate_id
            ))
            
            conn.commit()
            
        except Exception as e:
            logger.error(f"更新候选规则状态失败: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def get_candidate(self, candidate_id: str) -> Optional[RuleCandidate]:
        """获取候选规则"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM rule_candidates WHERE candidate_id = ?', (candidate_id,))
            row = cursor.fetchone()
            
            if row:
                return RuleCandidate(
                    candidate_id=row['candidate_id'],
                    keyword=row['keyword'],
                    execute_type=row['execute_type'],
                    command=row['command'],
                    name=row['name'],
                    description=row['description'],
                    source=row['source'],
                    voice_command=row['voice_command'],
                    confidence=row['confidence'],
                    execution_result=json.loads(row['execution_result']),
                    created_time=row['created_time'],
                    status=row['status'],
                    reviewer=row['reviewer'],
                    review_time=row['review_time'],
                    review_comment=row['review_comment']
                )
            return None
            
        finally:
            conn.close()
    
    def get_statistics(self) -> Dict[str, int]:
        """获取统计信息"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            # 待审核数量
            cursor.execute("SELECT COUNT(*) FROM rule_candidates WHERE status = 'pending'")
            pending = cursor.fetchone()[0]
            
            # 已通过数量
            cursor.execute("SELECT COUNT(*) FROM rules WHERE status = 'approved'")
            approved = cursor.fetchone()[0]
            
            # 已拒绝数量
            cursor.execute("SELECT COUNT(*) FROM rule_candidates WHERE status = 'rejected'")
            rejected = cursor.fetchone()[0]
            
            # 总提议数量
            cursor.execute("SELECT COUNT(*) FROM rule_candidates")
            total = cursor.fetchone()[0]
            
            return {
                'pending': pending,
                'approved': approved,
                'rejected': rejected,
                'total': total
            }
            
        finally:
            conn.close()


class RuleLearningEngine:
    """规则学习引擎 - 支持人工审核"""
    
    def __init__(self, db: RuleDatabase, review_callback: Callable = None):
        self.db = db
        self.learning_enabled = True
        self.auto_optimize = True
        self.review_callback = review_callback
        self.candidates_cache = {}  # candidate_id -> RuleCandidate
    
    async def propose_rule_from_ai(self, 
                                     voice_command: str,
                                     ai_result: Dict,
                                     execution_result: Dict) -> Optional[RuleCandidate]:
        """
        从AI生成结果提议新规则（需要人工审核）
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
                logger.debug(f"AI生成的命令执行失败，不提议: {command}")
                return None
            
            # 生成候选ID
            candidate_id = self._generate_candidate_id(voice_command, execute_type)
            
            # 创建规则候选
            candidate = RuleCandidate(
                candidate_id=candidate_id,
                keyword=voice_command,
                execute_type=execute_type,
                command=command,
                name=f"AI提议_{voice_command[:20]}",
                description=f"从AI生成提议: {ai_result.get('reason', '')}",
                source="ai_generated",
                voice_command=voice_command,
                confidence=execution_result.get('confidence', 0.8),
                execution_result=execution_result,
                created_time=datetime.now().isoformat(),
                status="pending"
            )
            
            # 保存到数据库
            self.db.save_candidate(candidate)
            
            # 添加到缓存
            self.candidates_cache[candidate_id] = candidate
            
            logger.info(f"创建规则候选（待审核）: {voice_command} -> {command}")
            
            # 触发审核回调
            if self.review_callback:
                await self._trigger_review(candidate)
            
            return candidate
            
        except Exception as e:
            logger.error(f"从AI生成提议规则失败: {e}")
            return None
    
    async def propose_rule_from_case(self, 
                                       test_case: Dict,
                                       execution_result: Dict,
                                       passed: bool) -> Optional[List[RuleCandidate]]:
        """
        从测试用例执行提议新规则（需要人工审核）
        """
        if not self.learning_enabled or not passed or not self.auto_optimize:
            return None
            
        try:
            proposed_candidates = []
            
            # 提取用例中的语音控制步骤
            steps = test_case.get('steps', [])
            for step in steps:
                if step.get('type') == 'voice_action' or 'voice' in step.get('action', ''):
                    voice_command = step.get('description', '') or step.get('input', '')
                    if not voice_command:
                        continue
                    
                    # 从步骤中提取命令
                    execute_type = self._extract_execute_type_from_step(step)
                    command = self._extract_command_from_step(step)
                    
                    if not execute_type or not command:
                        continue
                    
                    # 生成候选ID
                    candidate_id = self._generate_candidate_id(voice_command, execute_type)
                    
                    # 创建规则候选
                    candidate = RuleCandidate(
                        candidate_id=candidate_id,
                        keyword=voice_command,
                        execute_type=execute_type,
                        command=command,
                        name=f"用例优化_{test_case.get('case_id', '')}",
                        description=f"从通过用例提议: {test_case.get('name', '')}",
                        source="case_optimized",
                        voice_command=voice_command,
                        confidence=1.0,
                        execution_result={'passed': True},
                        created_time=datetime.now().isoformat(),
                        status="pending"
                    )
                    
                    # 保存到数据库
                    self.db.save_candidate(candidate)
                    
                    # 添加到缓存
                    self.candidates_cache[candidate_id] = candidate
                    
                    proposed_candidates.append(candidate)
                    logger.info(f"从通过用例创建规则候选: {voice_command}")
                    
                    # 触发审核回调
                    if self.review_callback:
                        await self._trigger_review(candidate)
            
            return proposed_candidates if proposed_candidates else None
            
        except Exception as e:
            logger.error(f"从用例执行提议规则失败: {e}")
            return None
    
    async def review_candidate(self, 
                                candidate_id: str, 
                                approved: bool, 
                                reviewer: str = "system",
                                comment: str = "") -> Optional[Rule]:
        """
        审核规则候选
        """
        # 获取候选规则
        candidate = self.db.get_candidate(candidate_id)
        if not candidate:
            logger.error(f"候选规则不存在: {candidate_id}")
            return None
        
        # 更新审核信息
        candidate.status = "approved" if approved else "rejected"
        candidate.reviewer = reviewer
        candidate.review_time = datetime.now().isoformat()
        candidate.review_comment = comment
        
        # 更新数据库
        self.db.update_candidate_status(candidate)
        
        if approved:
            # 创建正式规则
            new_rule = Rule(
                rule_id=self._generate_rule_id(candidate.keyword, candidate.execute_type),
                keyword=candidate.keyword,
                execute_type=candidate.execute_type,
                command=candidate.command,
                name=candidate.name,
                description=candidate.description,
                enabled=True,
                priority=50 if candidate.source == "ai_generated" else 30,
                match_mode="contains",
                category=self._extract_category(candidate.keyword),
                tags=f"{candidate.source},reviewed",
                created_time=datetime.now().isoformat(),
                updated_time=datetime.now().isoformat(),
                source=candidate.source,
                status="approved",
                usage_count=1,
                success_count=1,
                confidence=candidate.confidence,
                voice_command=candidate.voice_command,
                reviewer=reviewer,
                review_time=candidate.review_time,
                review_comment=comment,
                candidate_id=candidate_id
            )
            
            # 保存到数据库
            self.db.save_rules([new_rule])
            
            logger.info(f"规则审核通过并添加: {candidate.keyword}")
            return new_rule
        else:
            logger.info(f"规则审核拒绝: {candidate.keyword}, 原因: {comment}")
            return None
    
    def get_pending_candidates(self) -> List[RuleCandidate]:
        """获取所有待审核的候选规则"""
        return self.db.load_candidates(status="pending")
    
    def get_candidate(self, candidate_id: str) -> Optional[RuleCandidate]:
        """获取候选规则"""
        return self.db.get_candidate(candidate_id)
    
    def _generate_candidate_id(self, keyword: str, execute_type: str) -> str:
        """生成候选规则ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        key_hash = hashlib.md5(f"{keyword}_{execute_type}".encode()).hexdigest()[:8]
        return f"cand_{timestamp}_{key_hash}"
    
    def _generate_rule_id(self, keyword: str, execute_type: str) -> str:
        """生成规则ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        key_hash = hashlib.md5(f"{keyword}_{execute_type}".encode()).hexdigest()[:8]
        return f"rule_{timestamp}_{key_hash}"
    
    def _extract_execute_type(self, ai_result: Dict) -> str:
        """从AI结果中提取执行类型"""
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
    
    def _extract_category(self, keyword: str) -> str:
        """从关键词中提取分类"""
        if '天气' in keyword or '温度' in keyword:
            return 'weather'
        elif '音乐' in keyword or '歌曲' in keyword:
            return 'music'
        elif '空调' in keyword or '温度' in keyword:
            return 'climate'
        elif '车门' in keyword or '车窗' in keyword:
            return 'vehicle'
        else:
            return 'general'
    
    async def _trigger_review(self, candidate: RuleCandidate):
        """触发审核回调"""
        if self.review_callback:
            try:
                if asyncio.iscoroutinefunction(self.review_callback):
                    await self.review_callback(candidate)
                else:
                    self.review_callback(candidate)
            except Exception as e:
                logger.error(f"审核回调执行失败: {e}")