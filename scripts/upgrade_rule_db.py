"""
升级规则数据库，添加学习相关字段
"""

import sqlite3
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def upgrade_rule_database(db_path: str = None):
    """
    升级规则数据库，添加学习相关字段
    
    Args:
        db_path: 数据库文件路径
    """
    if not db_path:
        current_file = Path(__file__).resolve()
        project_root = current_file.parent.parent
        db_path = project_root / "data" / "rule" / "rule_cache.db"
    
    logger.info(f"升级数据库: {db_path}")
    
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    try:
        # 获取现有列
        cursor.execute("PRAGMA table_info(rules)")
        existing_columns = [column[1] for column in cursor.fetchall()]
        
        # 添加新列
        new_columns = [
            ('source', "TEXT DEFAULT 'manual'"),
            ('usage_count', "INTEGER DEFAULT 0"),
            ('success_count', "INTEGER DEFAULT 0"),
            ('confidence', "REAL DEFAULT 1.0"),
            ('voice_command', "TEXT DEFAULT ''")
        ]
        
        for column_name, column_def in new_columns:
            if column_name not in existing_columns:
                cursor.execute(f"ALTER TABLE rules ADD COLUMN {column_name} {column_def}")
                logger.info(f"添加列: {column_name}")
        
        conn.commit()
        logger.info("数据库升级完成")
        
    except Exception as e:
        logger.error(f"数据库升级失败: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    upgrade_rule_database()