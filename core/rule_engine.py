"""
rule_engine.py - 规则引擎模块
使用Excel作为数据源，支持数据库缓存和动态更新
"""

import os
import re
import json
import sqlite3
import pandas as pd
import logging
from typing import Dict, List, Any, Optional, Union, Tuple
from dataclasses import dataclass, field, asdict, fields
from datetime import datetime
from pathlib import Path
import hashlib
from openpyxl import load_workbook
import threading
import time

# 尝试导入结巴分词，如果不可用则使用简单分词
try:
    import jieba
    JIEBA_AVAILABLE = True
except ImportError:
    JIEBA_AVAILABLE = False
    logging.warning("结巴分词未安装，将使用简单分词模式。安装命令: pip install jieba")

logger = logging.getLogger(__name__)


@dataclass
class Rule:
    """规则定义 - 匹配Excel中的数据结构"""
    rule_id: str
    keyword: str  # 匹配关键字
    execute_type: str  # 执行类型：adb, canoe, uds, doip, script等
    command: str  # 执行的命令
    name: str = ""  # 规则名称
    description: str = ""  # 规则描述
    enabled: bool = True  # 是否启用
    priority: int = 100  # 优先级（数字越小优先级越高）
    case_sensitive: bool = False  # 是否区分大小写
    match_mode: str = "contains"  # 匹配模式: exact, contains, startswith, endswith, regex, fuzzy, keyword, multi_keyword
    similarity_threshold: float = 0.8  # 模糊匹配相似度阈值
    category: str = "general"  # 分类
    tags: str = ""  # 标签，用逗号分隔
    created_time: str = ""  # 创建时间
    updated_time: str = ""  # 更新时间
    
    # 以下字段只用于数据库，不参与Rule对象的初始化
    _excel_file: str = field(default="", repr=False, compare=False)
    _excel_sheet: str = field(default="", repr=False, compare=False)
    _excel_row: int = field(default=0, repr=False, compare=False)
    _last_sync_time: str = field(default="", repr=False, compare=False)
    
    def __post_init__(self):
        """初始化后处理"""
        if not self.name and self.keyword:
            self.name = f"规则_{self.keyword}"
        # 编译正则表达式（如果是正则模式）
        if self.match_mode == "regex":
            try:
                flags = 0 if self.case_sensitive else re.IGNORECASE
                self._regex_pattern = re.compile(self.keyword, flags)
            except re.error:
                logger.warning(f"正则表达式编译失败: {self.keyword}")
                self._regex_pattern = None
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（只包含核心字段）"""
        result = {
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
            'updated_time': self.updated_time
        }
        return result
    
    def to_db_dict(self) -> Dict[str, Any]:
        """转换为数据库字典（包含所有字段）"""
        result = self.to_dict()
        result.update({
            'excel_file': self._excel_file,
            'excel_sheet': self._excel_sheet,
            'excel_row': self._excel_row,
            'last_sync_time': self._last_sync_time
        })
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Rule':
        """从字典创建规则（只使用核心字段）"""
        # 只提取Rule类定义的字段
        field_names = [f.name for f in fields(cls) if not f.name.startswith('_')]
        filtered_data = {k: v for k, v in data.items() if k in field_names}
        return cls(**filtered_data)
    
    @classmethod
    def from_db_dict(cls, data: Dict[str, Any]) -> 'Rule':
        """从数据库字典创建规则（包含数据库字段）"""
        # 先创建规则对象
        field_names = [f.name for f in fields(cls) if not f.name.startswith('_')]
        rule_data = {k: v for k, v in data.items() if k in field_names}
        rule = cls(**rule_data)
        
        # 设置数据库字段
        rule._excel_file = data.get('excel_file', '')
        rule._excel_sheet = data.get('excel_sheet', '')
        rule._excel_row = data.get('excel_row', 0)
        rule._last_sync_time = data.get('last_sync_time', '')
        
        return rule
    
    @classmethod
    def from_excel_row(cls, row: pd.Series, row_index: int, excel_info: Dict[str, Any] = None) -> Optional['Rule']:
        """从Excel行数据创建规则"""
        try:
            # 处理标签字段
            tags = row.get('tags', '')
            if pd.isna(tags):
                tags = ""
            else:
                tags = str(tags)
            
            # 处理启用状态
            enabled = row.get('enabled', True)
            if isinstance(enabled, str):
                enabled = enabled.lower() in ['true', 'yes', '1', '是', '启用']
            
            # 处理区分大小写
            case_sensitive = row.get('case_sensitive', False)
            if isinstance(case_sensitive, str):
                case_sensitive = case_sensitive.lower() in ['true', 'yes', '1', '是']
            
            # 处理匹配模式
            match_mode = row.get('match_mode', 'contains')
            if pd.isna(match_mode):
                match_mode = 'contains'
            else:
                match_mode = str(match_mode).lower()
            
            # 处理相似度阈值
            similarity_threshold = row.get('similarity_threshold', 0.8)
            if pd.isna(similarity_threshold):
                similarity_threshold = 0.8
            else:
                try:
                    similarity_threshold = float(similarity_threshold)
                except (ValueError, TypeError):
                    similarity_threshold = 0.8
            
            # 获取关键字和执行类型
            keyword = str(row.get('keyword', '')).strip()
            execute_type = str(row.get('execute_type', '')).strip()
            command = str(row.get('command', '')).strip()
            
            if not keyword or not execute_type or not command:
                logger.warning(f"第 {row_index} 行数据不完整: keyword='{keyword}', execute_type='{execute_type}', command='{command}'")
                return None
            
            # 生成规则ID
            rule_id = cls._generate_rule_id(keyword, execute_type)
            
            # 创建规则
            rule = cls(
                rule_id=rule_id,
                keyword=keyword,
                execute_type=execute_type,
                command=command,
                name=str(row.get('name', '')).strip(),
                description=str(row.get('description', '')).strip(),
                enabled=enabled,
                priority=int(row.get('priority', 100)),
                case_sensitive=case_sensitive,
                match_mode=match_mode,
                similarity_threshold=similarity_threshold,
                category=str(row.get('category', 'general')).strip(),
                tags=tags,
                created_time=str(row.get('created_time', datetime.now().isoformat())),
                updated_time=str(row.get('updated_time', datetime.now().isoformat()))
            )
            
            # 设置Excel相关信息
            if excel_info:
                rule._excel_file = excel_info.get('file_path', '')
                rule._excel_sheet = excel_info.get('sheet_name', '')
                rule._excel_row = row_index
            
            return rule
            
        except Exception as e:
            logger.error(f"从Excel行创建规则失败: {e}")
            return None
    
    @staticmethod
    def _generate_rule_id(keyword: str, execute_type: str) -> str:
        """生成规则ID"""
        timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
        key_hash = hashlib.md5(f"{keyword}_{execute_type}".encode()).hexdigest()[:8]
        return f"rule_{timestamp}_{key_hash}"
    
    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """计算两个字符串的相似度（使用编辑距离）"""
        if not text1 or not text2:
            return 0.0
        
        # 使用编辑距离计算相似度
        def levenshtein_distance(s1, s2):
            if len(s1) < len(s2):
                return levenshtein_distance(s2, s1)
            if len(s2) == 0:
                return len(s1)
            
            previous_row = range(len(s2) + 1)
            for i, c1 in enumerate(s1):
                current_row = [i + 1]
                for j, c2 in enumerate(s2):
                    insertions = previous_row[j + 1] + 1
                    deletions = current_row[j] + 1
                    substitutions = previous_row[j] + (c1 != c2)
                    current_row.append(min(insertions, deletions, substitutions))
                previous_row = current_row
            
            distance = previous_row[-1]
            max_len = max(len(s1), len(s2))
            return 1.0 - (distance / max_len) if max_len > 0 else 0.0
        
        return levenshtein_distance(text1, text2)
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取文本中的关键词"""
        if JIEBA_AVAILABLE:
            try:
                # 使用结巴分词提取关键词
                words = jieba.lcut(text)
                # 过滤掉单字和无意义的词
                keywords = [w for w in words if len(w) > 1 and not w.isspace()]
                return keywords
            except:
                pass
        
        # 简单分词：按空格分割并过滤
        return [w for w in text.split() if len(w) > 1]
    
    def match(self, text: str) -> bool:
        """
        检查文本是否匹配关键字（支持多种匹配模式）
        
        Args:
            text: 输入文本
            
        Returns:
            是否匹配
        """
        if not text or not self.keyword:
            return False
        
        text = str(text)
        keyword = str(self.keyword)
        
        # 根据匹配模式进行匹配
        if self.match_mode == "exact":
            # 精确匹配
            if self.case_sensitive:
                return text == keyword
            return text.lower() == keyword.lower()
        
        elif self.match_mode == "contains":
            # 包含匹配
            if self.case_sensitive:
                return keyword in text
            return keyword.lower() in text.lower()
        
        elif self.match_mode == "startswith":
            # 开头匹配
            if self.case_sensitive:
                return text.startswith(keyword)
            return text.lower().startswith(keyword.lower())
        
        elif self.match_mode == "endswith":
            # 结尾匹配
            if self.case_sensitive:
                return text.endswith(keyword)
            return text.lower().endswith(keyword.lower())
        
        elif self.match_mode == "regex":
            # 正则表达式匹配
            if hasattr(self, '_regex_pattern') and self._regex_pattern:
                return bool(self._regex_pattern.search(text))
            return False
        
        elif self.match_mode == "fuzzy":
            # 模糊匹配（适用于语音识别有误差的情况）
            similarity = self._calculate_similarity(text, keyword)
            return similarity >= self.similarity_threshold
        
        elif self.match_mode == "keyword":
            # 关键词匹配（提取文本中的关键词，看是否包含关键字）
            keywords = self._extract_keywords(text)
            keyword_lower = keyword.lower() if not self.case_sensitive else keyword
            
            for kw in keywords:
                if self.case_sensitive:
                    if kw == keyword or kw in keyword or keyword in kw:
                        return True
                else:
                    kw_lower = kw.lower()
                    if kw_lower == keyword_lower or kw_lower in keyword_lower or keyword_lower in kw_lower:
                        return True
            return False
        
        elif self.match_mode == "multi_keyword":
            # 多关键词匹配（支持用逗号分隔多个关键词，任一匹配即可）
            keywords = [k.strip() for k in keyword.split(',') if k.strip()]
            text_lower = text.lower() if not self.case_sensitive else text
            
            for kw in keywords:
                if not kw:
                    continue
                if self.case_sensitive:
                    if kw in text:
                        return True
                else:
                    if kw.lower() in text_lower:
                        return True
            return False
        
        else:
            # 默认使用包含匹配
            logger.warning(f"未知的匹配模式: {self.match_mode}，使用包含匹配")
            if self.case_sensitive:
                return keyword in text
            return keyword.lower() in text.lower()


class RuleDatabase:
    """规则数据库管理器 - 使用SQLite作为缓存数据库"""
    
    def __init__(self, db_path: Optional[str] = None):
        """
        初始化数据库
        
        Args:
            db_path: 数据库文件路径
        """
        if db_path:
            self.db_path = Path(db_path)
        else:
            # 获取项目根目录
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent  # 从core目录向上两级到项目根目录
            # 默认路径：项目根目录/data/rule/rule_cache.db
            self.db_path = project_root / "data" / "rule" / "rule_cache.db"
        
        # 确保目录存在
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 初始化数据库
        self._init_database()
        
        logger.info(f"规则数据库初始化完成: {self.db_path}")
    
    def _init_database(self):
        """初始化数据库表结构"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 创建规则表（包含所有字段）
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
                excel_file TEXT,
                excel_sheet TEXT,
                excel_row INTEGER,
                last_sync_time TEXT
            )
        ''')
        
        # 检查并添加缺失的列
        self._add_missing_columns(cursor)
        
        # 创建索引
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_keyword ON rules(keyword)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_execute_type ON rules(execute_type)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_enabled ON rules(enabled)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_category ON rules(category)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_match_mode ON rules(match_mode)')
        
        # 创建Excel文件跟踪表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS excel_files (
                file_path TEXT PRIMARY KEY,
                file_hash TEXT,
                last_modified TEXT,
                last_sync_time TEXT,
                row_count INTEGER
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def _add_missing_columns(self, cursor):
        """检查并添加缺失的列"""
        # 获取现有列
        cursor.execute("PRAGMA table_info(rules)")
        existing_columns = [column[1] for column in cursor.fetchall()]
        
        # 定义需要添加的列
        columns_to_add = {
            'match_mode': "TEXT DEFAULT 'contains'",
            'similarity_threshold': "REAL DEFAULT 0.8"
        }
        
        # 添加缺失的列
        for column_name, column_def in columns_to_add.items():
            if column_name not in existing_columns:
                try:
                    cursor.execute(f"ALTER TABLE rules ADD COLUMN {column_name} {column_def}")
                    logger.info(f"添加缺失的列: {column_name}")
                except Exception as e:
                    logger.warning(f"添加列 {column_name} 失败: {e}")
    
    def save_rules(self, rules: List[Rule], excel_info: Dict[str, Any] = None):
        """
        保存规则到数据库
        
        Args:
            rules: 规则列表
            excel_info: Excel文件信息
        """
        if not rules:
            logger.warning("没有规则需要保存")
            return
            
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        # 开始事务
        cursor.execute('BEGIN TRANSACTION')
        
        try:
            # 如果指定了Excel信息，先删除该Excel文件导入的旧规则
            if excel_info and 'file_path' in excel_info:
                cursor.execute('DELETE FROM rules WHERE excel_file = ?', 
                             (excel_info['file_path'],))
                logger.info(f"已删除Excel文件 {excel_info['file_path']} 的旧规则")
            
            # 插入新规则
            for rule in rules:
                rule_dict = rule.to_db_dict()
                cursor.execute('''
                    INSERT OR REPLACE INTO rules (
                        rule_id, keyword, execute_type, command, name, description,
                        enabled, priority, case_sensitive, match_mode, similarity_threshold,
                        category, tags, created_time, updated_time, excel_file, excel_sheet, excel_row,
                        last_sync_time
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    rule.rule_id, rule.keyword, rule.execute_type, rule.command,
                    rule.name, rule.description, 1 if rule.enabled else 0,
                    rule.priority, 1 if rule.case_sensitive else 0,
                    rule.match_mode, rule.similarity_threshold,
                    rule.category, rule.tags, rule.created_time, rule.updated_time,
                    rule._excel_file, rule._excel_sheet, rule._excel_row,
                    datetime.now().isoformat()
                ))
            
            # 更新Excel文件信息
            if excel_info and 'file_path' in excel_info:
                cursor.execute('''
                    INSERT OR REPLACE INTO excel_files (
                        file_path, file_hash, last_modified, last_sync_time, row_count
                    ) VALUES (?, ?, ?, ?, ?)
                ''', (
                    excel_info['file_path'],
                    excel_info.get('file_hash', ''),
                    excel_info.get('last_modified', ''),
                    datetime.now().isoformat(),
                    len(rules)
                ))
            
            conn.commit()
            logger.info(f"已保存 {len(rules)} 条规则到数据库")
            
        except Exception as e:
            conn.rollback()
            logger.error(f"保存规则到数据库失败: {e}")
            raise
        finally:
            conn.close()
    
    def load_rules(self, enabled_only: bool = True) -> List[Rule]:
        """
        从数据库加载规则
        
        Args:
            enabled_only: 只加载启用的规则
            
        Returns:
            规则列表
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            if enabled_only:
                cursor.execute('SELECT * FROM rules WHERE enabled = 1 ORDER BY priority')
            else:
                cursor.execute('SELECT * FROM rules ORDER BY priority')
            
            rows = cursor.fetchall()
            rules = []
            
            for row in rows:
                rule_dict = dict(row)
                # 转换整数标志为布尔值
                rule_dict['enabled'] = bool(rule_dict['enabled'])
                rule_dict['case_sensitive'] = bool(rule_dict['case_sensitive'])
                
                # 使用from_db_dict方法创建规则
                rule = Rule.from_db_dict(rule_dict)
                rules.append(rule)
            
            logger.info(f"从数据库加载 {len(rules)} 条规则")
            return rules
            
        except Exception as e:
            logger.error(f"从数据库加载规则失败: {e}")
            return []
        finally:
            conn.close()
    
    def get_rule_by_id(self, rule_id: str) -> Optional[Rule]:
        """根据ID获取规则"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT * FROM rules WHERE rule_id = ?', (rule_id,))
            row = cursor.fetchone()
            
            if row:
                rule_dict = dict(row)
                rule_dict['enabled'] = bool(rule_dict['enabled'])
                rule_dict['case_sensitive'] = bool(rule_dict['case_sensitive'])
                return Rule.from_db_dict(rule_dict)
            return None
            
        finally:
            conn.close()
    
    def search_rules(self, keyword: str = None, execute_type: str = None, 
                     category: str = None, match_mode: str = None) -> List[Rule]:
        """
        搜索规则
        
        Args:
            keyword: 关键字
            execute_type: 执行类型
            category: 分类
            match_mode: 匹配模式
            
        Returns:
            规则列表
        """
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            query = "SELECT * FROM rules WHERE enabled = 1"
            params = []
            
            if keyword:
                query += " AND keyword LIKE ?"
                params.append(f"%{keyword}%")
            
            if execute_type:
                query += " AND execute_type = ?"
                params.append(execute_type)
            
            if category:
                query += " AND category = ?"
                params.append(category)
            
            if match_mode:
                query += " AND match_mode = ?"
                params.append(match_mode)
            
            query += " ORDER BY priority"
            
            cursor.execute(query, params)
            rows = cursor.fetchall()
            
            rules = []
            for row in rows:
                rule_dict = dict(row)
                rule_dict['enabled'] = bool(rule_dict['enabled'])
                rule_dict['case_sensitive'] = bool(rule_dict['case_sensitive'])
                rules.append(Rule.from_db_dict(rule_dict))
            
            return rules
            
        finally:
            conn.close()
    
    def get_file_info(self, file_path: str) -> Optional[Dict[str, Any]]:
        """获取Excel文件信息"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                SELECT file_hash, last_modified, last_sync_time, row_count 
                FROM excel_files WHERE file_path = ?
            ''', (file_path,))
            
            row = cursor.fetchone()
            if row:
                return {
                    'file_hash': row[0],
                    'last_modified': row[1],
                    'last_sync_time': row[2],
                    'row_count': row[3]
                }
            return None
            
        finally:
            conn.close()
    
    def delete_rules_by_file(self, file_path: str):
        """删除指定Excel文件导入的所有规则"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('DELETE FROM rules WHERE excel_file = ?', (file_path,))
            cursor.execute('DELETE FROM excel_files WHERE file_path = ?', (file_path,))
            conn.commit()
            logger.info(f"已删除Excel文件 {file_path} 导入的规则")
            
        finally:
            conn.close()
    
    def upgrade_database(self):
        """升级数据库结构（添加新列等）"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            self._add_missing_columns(cursor)
            conn.commit()
            logger.info("数据库升级完成")
        except Exception as e:
            logger.error(f"数据库升级失败: {e}")
        finally:
            conn.close()
    
    def get_all_rules_count(self) -> int:
        """获取数据库中所有规则的数量"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('SELECT COUNT(*) FROM rules')
            count = cursor.fetchone()[0]
            return count
        except Exception as e:
            logger.error(f"获取规则数量失败: {e}")
            return 0
        finally:
            conn.close()
    
    def clear_database(self):
        """清空数据库（用于调试）"""
        conn = sqlite3.connect(str(self.db_path))
        cursor = conn.cursor()
        
        try:
            cursor.execute('DELETE FROM rules')
            cursor.execute('DELETE FROM excel_files')
            conn.commit()
            logger.info("数据库已清空")
        except Exception as e:
            logger.error(f"清空数据库失败: {e}")
        finally:
            conn.close()


class RuleEngine:
    """规则引擎 - 使用Excel作为数据源，数据库作为缓存"""
    
    def __init__(self, excel_path: Optional[str] = None, sheet_name: str = "rules"):
        """
        初始化规则引擎
        
        Args:
            excel_path: Excel文件路径，默认为data/rule/rules.xlsx
            sheet_name: Excel工作表名称
        """
        # 获取项目根目录
        current_file = Path(__file__).resolve()
        self.project_root = current_file.parent.parent  # 从core目录向上两级到项目根目录
        
        # 设置Excel文件路径
        if excel_path:
            self.excel_path = Path(excel_path)
        else:
            # 默认路径：项目根目录/data/rule/rules.xlsx
            self.excel_path = self.project_root / "data" / "rule" / "rules.xlsx"
        
        self.sheet_name = sheet_name
        
        # 确保Excel文件所在目录存在
        self.excel_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 初始化数据库
        self.db = RuleDatabase()
        
        # 升级数据库结构（如果需要）
        self.db.upgrade_database()
        
        # 初始化规则缓存
        self.rules_cache: List[Rule] = []
        self.keyword_index: Dict[str, List[Rule]] = {}
        self.type_index: Dict[str, List[Rule]] = {}
        
        # 初始化时加载规则
        self._load_rules()
        
        # 启动监控线程（可选）
        self._stop_monitor = False
        self._monitor_thread = None
        
        logger.info(f"规则引擎初始化完成，Excel文件: {self.excel_path}")
    
    def _load_rules(self):
        """加载规则 - 从数据库加载到缓存"""
        self.rules_cache = self.db.load_rules(enabled_only=True)
        self._build_indexes()
        logger.info(f"已加载 {len(self.rules_cache)} 条规则到缓存")
        
        # 调试：打印所有规则的关键字
        if self.rules_cache:
            keywords = [f"'{r.keyword}'" for r in self.rules_cache]
            logger.info(f"缓存中的关键字: {', '.join(keywords)}")
        else:
            logger.warning("缓存中没有规则！")
    
    def _build_indexes(self):
        """建立索引"""
        self.keyword_index.clear()
        self.type_index.clear()
        
        for rule in self.rules_cache:
            # 关键字首字符索引
            if rule.keyword:
                first_char = rule.keyword[0] if rule.keyword else ""
                if first_char:
                    if first_char not in self.keyword_index:
                        self.keyword_index[first_char] = []
                    self.keyword_index[first_char].append(rule)
            
            # 执行类型索引
            if rule.execute_type:
                if rule.execute_type not in self.type_index:
                    self.type_index[rule.execute_type] = []
                self.type_index[rule.execute_type].append(rule)
    
    def _read_excel_file(self) -> Tuple[List[Rule], Dict[str, Any]]:
        """
        读取Excel文件中的规则
        
        Returns:
            (规则列表, Excel文件信息)
        """
        if not self.excel_path.exists():
            logger.warning(f"Excel文件不存在: {self.excel_path}")
            return [], {}
        
        try:
            # 读取Excel文件
            logger.info(f"正在读取Excel文件: {self.excel_path}")
            df = pd.read_excel(self.excel_path, sheet_name=self.sheet_name)
            
            # 打印Excel文件的列名和数据
            logger.info(f"Excel文件的列: {list(df.columns)}")
            logger.info(f"Excel文件的行数: {len(df)}")
            
            if len(df) > 0:
                logger.info(f"第一行数据: {df.iloc[0].to_dict()}")
            
            # 获取文件信息
            file_stat = self.excel_path.stat()
            with open(self.excel_path, 'rb') as f:
                file_hash = hashlib.md5(f.read()).hexdigest()
            
            file_info = {
                'file_path': str(self.excel_path),
                'file_hash': file_hash,
                'last_modified': datetime.fromtimestamp(file_stat.st_mtime).isoformat(),
                'sheet_name': self.sheet_name
            }
            
            # 验证必要的列
            required_columns = ['keyword', 'execute_type', 'command']
            missing_columns = [col for col in required_columns if col not in df.columns]
            if missing_columns:
                logger.error(f"Excel文件缺少必要列: {missing_columns}")
                return [], file_info
            
            # 转换每一行数据
            rules = []
            for index, row in df.iterrows():
                # 检查是否为空行
                if pd.isna(row.get('keyword')) or pd.isna(row.get('execute_type')):
                    logger.debug(f"第 {index + 2} 行为空行，跳过")
                    continue
                
                try:
                    rule = Rule.from_excel_row(row, index + 2, file_info)
                    if rule:
                        rules.append(rule)
                        logger.debug(f"第 {index + 2} 行: keyword='{rule.keyword}', type='{rule.execute_type}'")
                    
                except Exception as e:
                    logger.error(f"解析第 {index + 2} 行数据失败: {e}")
                    continue
            
            logger.info(f"从Excel读取到 {len(rules)} 条有效规则")
            return rules, file_info
            
        except Exception as e:
            logger.error(f"读取Excel文件失败: {e}")
            return [], {}
    
    def sync_from_excel(self, force: bool = False) -> int:
        """
        从Excel同步规则到数据库
        
        Args:
            force: 是否强制同步（忽略文件修改时间）
            
        Returns:
            同步的规则数量
        """
        # 检查文件是否存在
        if not self.excel_path.exists():
            logger.warning(f"Excel文件不存在: {self.excel_path}")
            return 0
        
        # 获取文件信息
        file_stat = self.excel_path.stat()
        with open(self.excel_path, 'rb') as f:
            current_hash = hashlib.md5(f.read()).hexdigest()
        current_mtime = datetime.fromtimestamp(file_stat.st_mtime).isoformat()
        
        # 检查是否需要同步
        if not force:
            file_info = self.db.get_file_info(str(self.excel_path))
            if file_info:
                if (file_info['file_hash'] == current_hash and 
                    file_info['last_modified'] == current_mtime):
                    logger.info("Excel文件未发生变化，跳过同步")
                    db_count = self.db.get_all_rules_count()
                    logger.info(f"数据库中有 {db_count} 条规则")
                    return 0
        
        # 读取Excel文件
        rules, file_info = self._read_excel_file()
        
        if rules:
            # 保存到数据库
            self.db.save_rules(rules, file_info)
            
            # 更新缓存
            self._load_rules()
            
            logger.info(f"同步完成，新增/更新 {len(rules)} 条规则")
        else:
            logger.warning("Excel文件中没有有效的规则数据")
            # 如果没有规则，也保存空列表以更新文件信息
            self.db.save_rules([], file_info)
        
        return len(rules)
    
    def add_rule_to_excel(self, rule_data: Dict[str, Any]) -> bool:
        """
        向Excel文件添加规则
        
        Args:
            rule_data: 规则数据，必须包含keyword, execute_type, command
            
        Returns:
            是否添加成功
        """
        # 验证必要字段
        required_fields = ['keyword', 'execute_type', 'command']
        for field in required_fields:
            if field not in rule_data:
                logger.error(f"缺少必要字段: {field}")
                return False
        
        try:
            # 检查Excel文件是否存在
            if self.excel_path.exists():
                # 读取现有数据
                df = pd.read_excel(self.excel_path, sheet_name=self.sheet_name)
                logger.info(f"现有Excel文件有 {len(df)} 行数据")
            else:
                # 创建新的DataFrame
                df = pd.DataFrame(columns=[
                    'name', 'keyword', 'execute_type', 'command', 'description',
                    'enabled', 'priority', 'case_sensitive', 'match_mode', 
                    'similarity_threshold', 'category', 'tags',
                    'created_time', 'updated_time'
                ])
                logger.info("创建新的Excel文件")
            
            # 添加新行
            new_row = {
                'name': rule_data.get('name', ''),
                'keyword': rule_data['keyword'],
                'execute_type': rule_data['execute_type'],
                'command': rule_data['command'],
                'description': rule_data.get('description', ''),
                'enabled': rule_data.get('enabled', True),
                'priority': rule_data.get('priority', 100),
                'case_sensitive': rule_data.get('case_sensitive', False),
                'match_mode': rule_data.get('match_mode', 'contains'),
                'similarity_threshold': rule_data.get('similarity_threshold', 0.8),
                'category': rule_data.get('category', 'general'),
                'tags': rule_data.get('tags', ''),
                'created_time': datetime.now().isoformat(),
                'updated_time': datetime.now().isoformat()
            }
            
            # 使用concat代替append
            new_df = pd.DataFrame([new_row])
            df = pd.concat([df, new_df], ignore_index=True)
            
            # 保存到Excel
            df.to_excel(self.excel_path, sheet_name=self.sheet_name, index=False)
            
            logger.info(f"成功添加规则到Excel: {rule_data['keyword']}, 现在共有 {len(df)} 行数据")
            
            # 自动同步到数据库
            self.sync_from_excel(force=True)
            
            return True
            
        except Exception as e:
            logger.error(f"添加规则到Excel失败: {e}")
            return False
    
    def batch_add_rules_to_excel(self, rules_data: List[Dict[str, Any]]) -> int:
        """
        批量向Excel添加规则
        
        Args:
            rules_data: 规则数据列表
            
        Returns:
            成功添加的数量
        """
        success_count = 0
        
        for rule_data in rules_data:
            if self.add_rule_to_excel(rule_data):
                success_count += 1
        
        logger.info(f"批量添加完成，成功: {success_count}, 失败: {len(rules_data) - success_count}")
        return success_count
    
    def match_rules(self, text: str, min_priority: Optional[int] = None, 
                   execute_type: Optional[str] = None) -> List[Rule]:
        """
        匹配文本对应的规则（使用缓存）
        
        Args:
            text: 输入文本
            min_priority: 最低优先级
            execute_type: 指定执行类型
            
        Returns:
            匹配的规则列表
        """
        if not text:
            return []
        
        if not self.rules_cache:
            logger.warning("规则缓存为空，无法匹配")
            return []
        
        matched_rules = []
        
        # 确定候选规则
        if execute_type and execute_type in self.type_index:
            candidate_rules = self.type_index[execute_type]
            logger.debug(f"使用类型索引，候选规则数: {len(candidate_rules)}")
        else:
            # 使用关键字首字符索引
            first_char = text[0] if text else ""
            candidate_rules = self.keyword_index.get(first_char, self.rules_cache)
            logger.debug(f"使用首字符 '{first_char}' 索引，候选规则数: {len(candidate_rules)}")
        
        # 匹配规则
        for rule in candidate_rules:
            if min_priority and rule.priority > min_priority:
                continue
            
            if rule.match(text):
                logger.debug(f"规则匹配成功: '{rule.keyword}' 匹配 '{text}'")
                matched_rules.append(rule)
        
        # 按优先级排序
        matched_rules.sort(key=lambda r: r.priority)
        
        logger.info(f"文本 '{text}' 匹配到 {len(matched_rules)} 条规则")
        return matched_rules
    
    def match_rules_from_db(self, text: str) -> List[Rule]:
        """
        直接从数据库匹配文本对应的规则（不使用缓存）
        
        Args:
            text: 输入文本
            
        Returns:
            匹配的规则列表
        """
        if not text:
            return []
        
        # 从数据库搜索相关规则
        potential_rules = self.db.search_rules(keyword=text[:10])  # 使用前10个字符搜索
        
        matched_rules = []
        for rule in potential_rules:
            if rule.match(text):
                matched_rules.append(rule)
        
        # 按优先级排序
        matched_rules.sort(key=lambda r: r.priority)
        
        return matched_rules
    
    def get_execution_plan(self, text: str, execute_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取执行计划
        
        Args:
            text: 输入文本
            execute_type: 指定执行类型
            
        Returns:
            执行计划列表
        """
        matched_rules = self.match_rules(text, execute_type=execute_type)
        
        execution_plan = []
        for rule in matched_rules:
            plan_item = {
                "rule_id": rule.rule_id,
                "keyword": rule.keyword,
                "execute_type": rule.execute_type,
                "command": rule.command,
                "priority": rule.priority,
                "name": rule.name,
                "match_mode": rule.match_mode,
                "timestamp": datetime.now().isoformat()
            }
            execution_plan.append(plan_item)
        
        return execution_plan
    
    def start_monitoring(self, interval: int = 60):
        """
        启动Excel文件监控
        
        Args:
            interval: 监控间隔（秒）
        """
        if self._monitor_thread and self._monitor_thread.is_alive():
            logger.warning("监控线程已运行")
            return
        
        self._stop_monitor = False
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(interval,),
            daemon=True
        )
        self._monitor_thread.start()
        logger.info(f"启动Excel文件监控，间隔: {interval}秒")
    
    def stop_monitoring(self):
        """停止监控"""
        self._stop_monitor = True
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
            logger.info("停止Excel文件监控")
    
    def _monitor_loop(self, interval: int):
        """监控循环"""
        while not self._stop_monitor:
            try:
                self.sync_from_excel()
            except Exception as e:
                logger.error(f"监控同步失败: {e}")
            
            # 等待指定间隔
            for _ in range(interval):
                if self._stop_monitor:
                    break
                time.sleep(1)
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = len(self.rules_cache)
        
        # 按类型统计
        type_stats = {}
        # 按分类统计
        category_stats = {}
        # 按匹配模式统计
        mode_stats = {}
        
        for rule in self.rules_cache:
            type_stats[rule.execute_type] = type_stats.get(rule.execute_type, 0) + 1
            category_stats[rule.category] = category_stats.get(rule.category, 0) + 1
            mode_stats[rule.match_mode] = mode_stats.get(rule.match_mode, 0) + 1
        
        return {
            "total_rules": total,
            "execute_types": type_stats,
            "categories": category_stats,
            "match_modes": mode_stats,
            "excel_file": str(self.excel_path),
            "excel_exists": self.excel_path.exists(),
            "cache_size": len(self.rules_cache),
            "last_sync": datetime.now().isoformat()
        }
    
    def refresh_cache(self):
        """刷新缓存"""
        self._load_rules()
        logger.info("规则缓存已刷新")
    
    def debug_rules(self):
        """调试：打印所有规则的关键字和匹配模式"""
        print("\n=== 当前缓存中的规则 ===")
        if not self.rules_cache:
            print("  缓存中没有规则！")
            return
        
        for rule in self.rules_cache:
            print(f"  - [{rule.priority}] {rule.name}: {rule.keyword} (模式: {rule.match_mode})")


# 创建默认的Excel模板
def create_excel_template(file_path: Optional[str] = None):
    """
    创建Excel模板文件
    
    Args:
        file_path: 模板文件路径
    """
    if not file_path:
        # 获取项目根目录
        current_file = Path(__file__).resolve()
        project_root = current_file.parent.parent  # 从core目录向上两级到项目根目录
        file_path = project_root / "data" / "rule" / "rules.xlsx"
    else:
        file_path = Path(file_path)
    
    # 确保目录存在
    file_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 定义模板数据
    template_data = [
        {
            'name': '打开车门',
            'keyword': '打开车门',
            'execute_type': 'adb',
            'command': 'adb shell am start -a android.intent.action.VIEW -d "door://open/driver"',
            'description': '打开驾驶座车门',
            'enabled': True,
            'priority': 10,
            'case_sensitive': False,
            'match_mode': 'contains',
            'similarity_threshold': 0.8,
            'category': 'vehicle',
            'tags': '车门,ADB',
            'created_time': datetime.now().isoformat(),
            'updated_time': datetime.now().isoformat()
        },
        {
            'name': '关闭空调',
            'keyword': '关闭空调',
            'execute_type': 'canoe',
            'command': 'CANOE:AC_OFF',
            'description': '关闭汽车空调',
            'enabled': True,
            'priority': 20,
            'case_sensitive': False,
            'match_mode': 'contains',
            'similarity_threshold': 0.8,
            'category': 'climate',
            'tags': '空调,CANoe',
            'created_time': datetime.now().isoformat(),
            'updated_time': datetime.now().isoformat()
        },
        {
            'name': '播放音乐',
            'keyword': '播放音乐',
            'execute_type': 'script',
            'command': '/scripts/play_music.sh',
            'description': '播放音乐',
            'enabled': True,
            'priority': 30,
            'case_sensitive': False,
            'match_mode': 'contains',
            'similarity_threshold': 0.8,
            'category': 'media',
            'tags': '音乐,脚本',
            'created_time': datetime.now().isoformat(),
            'updated_time': datetime.now().isoformat()
        },
        {
            'name': '打开车窗（多关键词）',
            'keyword': '打开车窗,摇下车窗',
            'execute_type': 'uds',
            'command': 'UDS:WINDOW_OPEN',
            'description': '打开车窗',
            'enabled': True,
            'priority': 15,
            'case_sensitive': False,
            'match_mode': 'multi_keyword',
            'similarity_threshold': 0.8,
            'category': 'vehicle',
            'tags': '车窗,UDS',
            'created_time': datetime.now().isoformat(),
            'updated_time': datetime.now().isoformat()
        }
    ]
    
    df = pd.DataFrame(template_data)
    df.to_excel(file_path, sheet_name='rules', index=False)
    
    logger.info(f"Excel模板已创建: {file_path}")
    logger.info(f"模板包含 {len(df)} 条规则")
    return file_path


# 使用示例
# if __name__ == "__main__":
#     # 配置日志
#     logging.basicConfig(level=logging.DEBUG,  # 改为DEBUG级别以查看更多信息
#                        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
#     # 获取项目根目录
#     current_file = Path(__file__).resolve()
#     project_root = current_file.parent.parent
    
#     # 创建Excel模板（如果不存在）
#     template_path = project_root / "data" / "rule" / "rules.xlsx"
#     if not template_path.exists():
#         logger.info(f"创建Excel模板文件: {template_path}")
#         create_excel_template(template_path)
#     else:
#         logger.info(f"Excel模板文件已存在: {template_path}")
#         # 显示文件信息
#         file_size = template_path.stat().st_size
#         logger.info(f"文件大小: {file_size} 字节")
        
#         # 尝试读取Excel文件查看内容
#         try:
#             df = pd.read_excel(template_path)
#             logger.info(f"Excel文件行数: {len(df)}")
#             if len(df) > 0:
#                 logger.info(f"第一行数据: {df.iloc[0].to_dict()}")
#         except Exception as e:
#             logger.error(f"读取Excel文件失败: {e}")
    
#     # 初始化规则引擎
#     engine = RuleEngine(str(template_path))
    
#     # 强制同步Excel到数据库
#     logger.info("开始同步Excel到数据库...")
#     count = engine.sync_from_excel(force=True)  # 强制同步
#     logger.info(f"同步完成，同步了 {count} 条规则")
    
#     # 检查数据库中的规则数量
#     db_count = engine.db.get_all_rules_count()
#     logger.info(f"数据库中共有 {db_count} 条规则")
    
#     # 调试：查看当前规则
#     engine.debug_rules()
    
#     # 匹配规则测试
#     print("\n=== 规则匹配测试 ===")
#     test_texts = [
#         "请帮我打开车门",
#         "把空调关掉",
#         "我想播放音乐",
#         "打开车窗",
#         "摇下车窗"
#     ]
    
#     for text in test_texts:
#         print(f"\n输入文本: '{text}'")
        
#         # 使用缓存匹配
#         matched = engine.match_rules(text)
#         if matched:
#             print(f"匹配到 {len(matched)} 条规则:")
#             for rule in matched:
#                 print(f"  - [{rule.priority}] {rule.name}: {rule.keyword}")
#                 print(f"    类型: {rule.execute_type}, 命令: {rule.command}")
#                 print(f"    匹配模式: {rule.match_mode}")
#         else:
#             print("  没有匹配的规则")