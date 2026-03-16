#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
gui_config.py - GUI配置文件
"""

# 主题颜色
THEME_COLORS = {
    'bg': '#f5f5f5',
    'header_bg': '#2c3e50',
    'header_fg': 'white',
    'success': '#27ae60',
    'warning': '#f39c12',
    'danger': '#e74c3c',
    'info': '#3498db',
    'border': '#bdc3c7',
    'ai_source': '#9b59b6',
    'case_source': '#e67e22'
}

# 窗口大小
WINDOW_SIZE = {
    'main': (1300, 750),
    'review': (500, 350),
    'detail': (800, 700),
    'launch': (500, 400)
}

# 刷新间隔（毫秒）
REFRESH_INTERVAL = 30000  # 30秒

# 日志配置
LOG_CONFIG = {
    'file': 'rule_review.log',
    'level': 'INFO',
    'encoding': 'utf-8',
    'format': '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
}