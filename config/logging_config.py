import logging
import logging.handlers
import sys
from pathlib import Path
from config.settings import DIR_CONFIG

def setup_logging(level=logging.INFO):
    """配置日志系统"""
    
    # 创建日志目录
    log_dir = DIR_CONFIG['logs']
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # 配置根日志记录器
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # 清除现有处理器
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # 日志格式
    detailed_format = '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s'
    simple_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    
    formatter = logging.Formatter(detailed_format)
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(logging.Formatter(simple_format))
    root_logger.addHandler(console_handler)
    
    # 文件处理器 - 执行日志
    execution_log = log_dir / 'execution' / 'execution.log'
    execution_log.parent.mkdir(parents=True, exist_ok=True)
    execution_handler = logging.handlers.RotatingFileHandler(
        execution_log,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    execution_handler.setLevel(logging.INFO)
    execution_handler.setFormatter(formatter)
    root_logger.addHandler(execution_handler)
    
    # 文件处理器 - 错误日志
    error_log = log_dir / 'error' / 'error.log'
    error_log.parent.mkdir(parents=True, exist_ok=True)
    error_handler = logging.handlers.RotatingFileHandler(
        error_log,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(formatter)
    root_logger.addHandler(error_handler)
    
    # 文件处理器 - 调试日志（仅在开发环境）
    if level == logging.DEBUG:
        debug_log = log_dir / 'debug' / 'debug.log'
        debug_log.parent.mkdir(parents=True, exist_ok=True)
        debug_handler = logging.handlers.RotatingFileHandler(
            debug_log,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )
        debug_handler.setLevel(logging.DEBUG)
        debug_handler.setFormatter(formatter)
        root_logger.addHandler(debug_handler)
    
    logging.info(f"日志系统已初始化，日志目录: {log_dir}")
    
    return root_logger

def get_logger(name):
    """获取日志记录器"""
    return logging.getLogger(name)