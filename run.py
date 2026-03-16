#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
启动脚本 - 放在项目根目录
"""

import sys
import os
from pathlib import Path

# 添加项目根目录到系统路径
project_root = Path(__file__).parent.absolute()
sys.path.insert(0, str(project_root))

# 导入并运行主程序
from main_gui import ReviewSystemApp

if __name__ == "__main__":
    app = ReviewSystemApp()
    app.run()