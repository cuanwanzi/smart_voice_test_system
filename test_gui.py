"""
test_gui.py - 语音测试框架图形界面（修复版）

修复内容：
1. 修复 Excel 导入功能
2. 修复 results 为 None 时的迭代错误
3. 优化错误处理
4. 增强重试机制显示
"""

import sys
import os
import json
import asyncio
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional

sys.path.insert(0, str(Path(__file__).parent))

# 确保必要的目录存在
for dir_name in ['logs', 'test_results', 'reports', 'audio', 'config', 'test_cases']:
    Path(dir_name).mkdir(parents=True, exist_ok=True)

# 导入测试框架
try:
    from complete_integration import VoiceTestFramework, create_sample_test_cases, StepStatus
    FRAMEWORK_AVAILABLE = True
    print("✅ 成功导入测试框架")
except ImportError as e:
    print(f"警告: 无法导入complete_integration: {e}")
    FRAMEWORK_AVAILABLE = False

# 导入Excel转换器 - 修复导入逻辑
EXCEL_AVAILABLE = False
ExcelConverterClass = None

try:
    # 尝试直接导入当前目录的 excel_to_json_tester
    sys.path.insert(0, str(Path(__file__).parent))
    from excel_to_json_tester import OptimizedExcelConverter
    ExcelConverterClass = OptimizedExcelConverter
    EXCEL_AVAILABLE = True
    print("✅ 成功导入 Excel 转换器 (OptimizedExcelConverter)")
except ImportError as e1:
    print(f"导入 OptimizedExcelConverter 失败: {e1}")
    try:
        # 尝试从 data.test_cases 导入
        from data.test_cases.excel_to_json_tester import OptimizedExcelConverter
        ExcelConverterClass = OptimizedExcelConverter
        EXCEL_AVAILABLE = True
        print("✅ 从 data.test_cases 导入 Excel 转换器成功")
    except ImportError as e2:
        print(f"从 data.test_cases 导入失败: {e2}")
        try:
            # 尝试导入旧版转换器
            from data.test_cases.excel_to_json_tester import ExcelToJsonConverter
            ExcelConverterClass = ExcelToJsonConverter
            EXCEL_AVAILABLE = True
            print("✅ 导入旧版 Excel 转换器成功")
        except ImportError as e3:
            print(f"Excel转换器导入失败: {e3}")
            EXCEL_AVAILABLE = False

# 尝试读取阿里云配置
ALIYUN_CONFIGURED = False
try:
    from config.settings import SERVICE_CONFIG
    aliyun_config = SERVICE_CONFIG.get('aliyun', {})
    asr_config = aliyun_config.get('asr', {})
    tts_config = aliyun_config.get('tts', {})
    
    ALIYUN_CONFIGURED = bool(
        (asr_config.get('appkey') and asr_config.get('token')) or
        (tts_config.get('appkey') and tts_config.get('token')) or
        (os.environ.get('ALIYUN_ASR_APP_KEY') or os.environ.get('ALIYUN_TTS_APP_KEY'))
    )
except Exception as e:
    print(f"读取阿里云配置失败: {e}")


class AsyncHelper:
    """异步辅助类 - 在Tkinter中运行异步代码"""
    
    def __init__(self, loop=None):
        self.loop = loop or asyncio.new_event_loop()
        self.thread = None
        self.running = False
    
    def start(self):
        """启动异步事件循环线程"""
        if self.thread and self.thread.is_alive():
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()
    
    def _run_loop(self):
        """运行事件循环"""
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()
    
    def stop(self):
        """停止事件循环"""
        self.running = False
        self.loop.call_soon_threadsafe(self.loop.stop)
    
    def run_coro(self, coro, callback=None, error_callback=None):
        """在事件循环中运行协程"""
        if not self.running:
            self.start()
        
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        
        def done_callback(f):
            try:
                result = f.result() if not f.exception() else None
                if f.exception():
                    if error_callback:
                        error_callback(f.exception())
                    elif callback:
                        callback(None)
                elif callback:
                    callback(result)
            except Exception as e:
                if error_callback:
                    error_callback(e)
                elif callback:
                    callback(None)
        
        future.add_done_callback(done_callback)
        return future


class TestGUI:
    """测试框架图形界面"""
    
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("语音测试框架 - 智能测试执行平台")
        self.root.geometry("1400x900")
        self.root.minsize(1200, 700)
        
        # 异步辅助
        self.async_helper = AsyncHelper()
        self.async_helper.start()
        
        # 测试框架
        self.framework = None
        self.is_running = False
        self.current_test_files = []
        self.test_cases_cache = []
        self.test_case_map = {}
        self.current_results = []
        
        # 配置存储
        self.config = self._load_saved_config()
        
        # 颜色主题
        self.colors = {
            'bg': '#2b2b2b',
            'fg': '#ffffff',
            'success': '#6b9c3e',
            'error': '#cc4b4b',
            'warning': '#f0a030',
            'info': '#4a90d9',
            'running': '#4a90d9',
            'pending': '#888888'
        }
        
        # 创建界面
        self._setup_styles()
        self._create_menu()
        self._create_main_layout()
        
        # 初始化框架
        self._init_framework()
        
        # 设置关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _load_saved_config(self) -> Dict:
        """加载保存的配置"""
        config_file = Path("config/gui_config.json")
        default_config = {
            'ai_enabled': False,
            'voice_enabled': False,
            'learning_enabled': True,
            'api_key': os.environ.get('DEEPSEEK_API_KEY', ''),
            'base_url': 'https://api.deepseek.com',
            'model': 'deepseek-chat',
            'asr_threshold': 0.7,
            'learn_from_ai': True,
            'learn_from_cases': True,
            'min_confidence': 0.8,
            'require_review': True,
            'max_retry': 3,
            'stop_on_failure': False,
            'timeout': 60,
            'max_concurrent': 1
        }
        
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    saved = json.load(f)
                    default_config.update(saved)
            except:
                pass
        
        return default_config
    
    def _save_config(self):
        """保存配置"""
        config_file = Path("config/gui_config.json")
        config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def _setup_styles(self):
        """设置界面样式"""
        self.root.configure(bg=self.colors['bg'])
        
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure('Treeview', 
                       background=self.colors['bg'],
                       foreground=self.colors['fg'],
                       fieldbackground=self.colors['bg'])
        
        style.map('Treeview',
                  background=[('selected', self.colors['info'])])
    
    def _create_menu(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # 文件菜单
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="打开测试用例目录", command=self._open_test_dir)
        file_menu.add_command(label="打开单个测试用例", command=self._open_test_file)
        file_menu.add_separator()
        
        # Excel导入子菜单
        import_menu = tk.Menu(file_menu, tearoff=0)
        file_menu.add_cascade(label="导入测试用例", menu=import_menu)
        import_menu.add_command(label="从Excel导入", command=self._import_from_excel)
        import_menu.add_command(label="批量导入Excel", command=self._batch_import_excel)
        file_menu.add_separator()
        
        file_menu.add_command(label="生成示例测试用例", command=self._generate_samples)
        file_menu.add_command(label="创建测试用例模板", command=self._create_test_case_template)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self._on_closing)
        
        # 测试菜单
        test_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="测试", menu=test_menu)
        test_menu.add_command(label="执行所有测试", command=self._run_all_tests)
        test_menu.add_command(label="执行选中测试", command=self._run_selected_tests)
        test_menu.add_command(label="停止测试", command=self._stop_tests)
        test_menu.add_separator()
        test_menu.add_command(label="显示详细统计", command=self._show_test_stats)
        test_menu.add_separator()
        test_menu.add_command(label="清空结果", command=self._clear_results)
        
        # 报告菜单
        report_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="报告", menu=report_menu)
        report_menu.add_command(label="生成测试报告", command=self._generate_report)
        report_menu.add_command(label="查看历史报告", command=self._view_reports)
        report_menu.add_command(label="导出JSON报告", command=self._export_report)
        
        # 设置菜单
        settings_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="设置", menu=settings_menu)
        settings_menu.add_command(label="AI和语音配置", command=self._show_full_config)
        settings_menu.add_separator()
        
        self.ai_var = tk.BooleanVar(value=self.config.get('ai_enabled', False))
        settings_menu.add_checkbutton(label="启用AI模型", variable=self.ai_var,
                                     command=self._toggle_ai)
        
        self.voice_var = tk.BooleanVar(value=self.config.get('voice_enabled', False))
        settings_menu.add_checkbutton(label="启用语音", variable=self.voice_var,
                                     command=self._toggle_voice)
        
        self.learning_var = tk.BooleanVar(value=self.config.get('learning_enabled', True))
        settings_menu.add_checkbutton(label="启用规则学习", variable=self.learning_var,
                                     command=self._toggle_learning)
        
        # 帮助菜单
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="使用说明", command=self._show_help)
        help_menu.add_command(label="关于", command=self._show_about)
    
    def _create_main_layout(self):
        """创建主布局"""
        main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧面板 - 测试用例列表
        left_frame = ttk.Frame(main_paned)
        main_paned.add(left_frame, weight=1)
        
        self._create_test_list_panel(left_frame)
        
        # 右侧面板
        right_paned = ttk.PanedWindow(main_paned, orient=tk.VERTICAL)
        main_paned.add(right_paned, weight=2)
        
        # 控制面板
        control_frame = tk.Frame(right_paned, bg=self.colors['bg'], height=100)
        right_paned.add(control_frame, weight=0)
        self._create_control_panel(control_frame)
        
        # 日志显示面板
        log_frame = tk.Frame(right_paned, bg=self.colors['bg'])
        right_paned.add(log_frame, weight=1)
        self._create_log_panel(log_frame)
        
        # 结果详情面板
        detail_frame = tk.Frame(right_paned, bg=self.colors['bg'])
        right_paned.add(detail_frame, weight=1)
        self._create_detail_panel(detail_frame)
        
        # 状态栏
        self.status_bar = tk.Label(self.root, text="就绪", 
                                   bd=1, relief=tk.SUNKEN, anchor=tk.W,
                                   bg='#3c3c3c', fg=self.colors['fg'])
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
    def _create_test_list_panel(self, parent):
        """创建测试列表面板"""
        list_title = tk.Label(parent, text="测试用例列表", 
                              font=("微软雅黑", 12, "bold"),
                              bg=self.colors['bg'], fg=self.colors['fg'])
        list_title.pack(fill=tk.X, padx=5, pady=5)
        
        # 工具栏
        toolbar = tk.Frame(parent, bg=self.colors['bg'])
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Button(toolbar, text="刷新", command=self._refresh_test_list,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="全选", command=self._select_all,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="取消全选", command=self._deselect_all,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        
        # 搜索框
        search_frame = tk.Frame(parent, bg=self.colors['bg'])
        search_frame.pack(fill=tk.X, padx=5, pady=5)
        tk.Label(search_frame, text="搜索:", bg=self.colors['bg'], fg=self.colors['fg']).pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace('w', lambda *args: self._filter_test_list())
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, bg='#3c3c3c', fg='white')
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # 测试用例树形列表
        tree_frame = tk.Frame(parent, bg=self.colors['bg'])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        tree_scroll_y = tk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        tree_scroll_x = tk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)
        
        self.test_tree = ttk.Treeview(tree_frame, 
                                      columns=('name', 'status', 'duration', 'retry', 'steps'),
                                      show='tree headings',
                                      yscrollcommand=tree_scroll_y.set,
                                      xscrollcommand=tree_scroll_x.set)
        
        tree_scroll_y.config(command=self.test_tree.yview)
        tree_scroll_x.config(command=self.test_tree.xview)
        
        self.test_tree.heading('#0', text='ID')
        self.test_tree.heading('name', text='用例名称')
        self.test_tree.heading('status', text='状态')
        self.test_tree.heading('duration', text='耗时(s)')
        self.test_tree.heading('retry', text='重试次数')
        self.test_tree.heading('steps', text='步骤')
        
        self.test_tree.column('#0', width=100)
        self.test_tree.column('name', width=300)
        self.test_tree.column('status', width=80)
        self.test_tree.column('duration', width=80)
        self.test_tree.column('retry', width=80)
        self.test_tree.column('steps', width=60)
        
        tree_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        tree_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.test_tree.pack(fill=tk.BOTH, expand=True)
        
        # 绑定选择事件
        self.test_tree.bind('<<TreeviewSelect>>', self._on_test_selected)
    
    def _create_control_panel(self, parent):
        """创建控制面板"""
        # 测试目录选择
        dir_frame = tk.Frame(parent, bg=self.colors['bg'])
        dir_frame.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Label(dir_frame, text="测试目录:", bg=self.colors['bg'], fg=self.colors['fg']).pack(side=tk.LEFT)
        self.test_dir_var = tk.StringVar(value="test_cases")
        dir_entry = tk.Entry(dir_frame, textvariable=self.test_dir_var, bg='#3c3c3c', fg='white')
        dir_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        tk.Button(dir_frame, text="浏览", command=self._browse_test_dir,
                 bg=self.colors['info'], fg='white').pack(side=tk.LEFT)
        
        # 配置显示行
        config_frame = tk.Frame(parent, bg=self.colors['bg'])
        config_frame.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Label(config_frame, text="⚙️ 重试次数:", bg=self.colors['bg'], fg=self.colors['fg'],
                font=("微软雅黑", 9)).pack(side=tk.LEFT)
        self.retry_label = tk.Label(config_frame, text=f"{self.config.get('max_retry', 3)}", 
                                    bg=self.colors['bg'], fg=self.colors['info'],
                                    font=("微软雅黑", 9, "bold"))
        self.retry_label.pack(side=tk.LEFT, padx=5)
        
        tk.Label(config_frame, text="| 失败策略:", bg=self.colors['bg'], fg=self.colors['fg'],
                font=("微软雅黑", 9)).pack(side=tk.LEFT, padx=10)
        stop_str = "停止" if self.config.get('stop_on_failure', False) else "继续"
        self.stop_label = tk.Label(config_frame, text=stop_str, 
                                   bg=self.colors['bg'], fg=self.colors['warning'] if self.config.get('stop_on_failure') else self.colors['success'],
                                   font=("微软雅黑", 9, "bold"))
        self.stop_label.pack(side=tk.LEFT, padx=5)
        
        tk.Label(config_frame, text="| 🎤 语音:", bg=self.colors['bg'], fg=self.colors['fg'],
                font=("微软雅黑", 9)).pack(side=tk.LEFT, padx=10)
        voice_status = "已启用" if self.config.get('voice_enabled') else "已禁用"
        voice_color = self.colors['success'] if self.config.get('voice_enabled') else self.colors['error']
        self.voice_status_label = tk.Label(config_frame, text=voice_status,
                                           bg=self.colors['bg'], fg=voice_color,
                                           font=("微软雅黑", 9, "bold"))
        self.voice_status_label.pack(side=tk.LEFT, padx=5)
        
        # 阿里云状态
        aliyun_status = "✅ 阿里云: 已配置" if ALIYUN_CONFIGURED else "❌ 阿里云: 未配置"
        aliyun_color = self.colors['success'] if ALIYUN_CONFIGURED else self.colors['error']
        self.aliyun_label = tk.Label(config_frame, text=aliyun_status,
                                     bg=self.colors['bg'], fg=aliyun_color,
                                     font=("微软雅黑", 9))
        self.aliyun_label.pack(side=tk.LEFT, padx=10)
        
        # 执行按钮
        btn_frame = tk.Frame(parent, bg=self.colors['bg'])
        btn_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.run_all_btn = tk.Button(btn_frame, text="▶ 执行所有测试", 
                                     command=self._run_all_tests,
                                     bg=self.colors['success'], fg='white',
                                     font=("微软雅黑", 10, "bold"), padx=20)
        self.run_all_btn.pack(side=tk.LEFT, padx=5)
        
        self.run_selected_btn = tk.Button(btn_frame, text="▶ 执行选中测试",
                                          command=self._run_selected_tests,
                                          bg=self.colors['info'], fg='white',
                                          font=("微软雅黑", 10, "bold"), padx=20)
        self.run_selected_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = tk.Button(btn_frame, text="⏹ 停止测试",
                                  command=self._stop_tests,
                                  bg=self.colors['error'], fg='white',
                                  font=("微软雅黑", 10, "bold"), padx=20,
                                  state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)
        
        self.clear_btn = tk.Button(btn_frame, text="🗑 清空结果",
                                   command=self._clear_results,
                                   bg=self.colors['warning'], fg='white',
                                   font=("微软雅黑", 10, "bold"), padx=20)
        self.clear_btn.pack(side=tk.LEFT, padx=5)
        
        # Excel导入按钮
        self.excel_btn = tk.Button(btn_frame, text="📊 从Excel导入",
                                   command=self._import_from_excel,
                                   bg='#9b59b6', fg='white',
                                   font=("微软雅黑", 10, "bold"), padx=20)
        self.excel_btn.pack(side=tk.LEFT, padx=5)
        
        # 配置按钮
        self.config_btn = tk.Button(btn_frame, text="⚙️ 配置",
                                    command=self._show_full_config,
                                    bg=self.colors['info'], fg='white',
                                    font=("微软雅黑", 10, "bold"), padx=20)
        self.config_btn.pack(side=tk.LEFT, padx=5)
        
        # 进度条
        progress_frame = tk.Frame(parent, bg=self.colors['bg'])
        progress_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var,
                                            maximum=100, length=300)
        self.progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.progress_label = tk.Label(progress_frame, text="0/0", 
                                       bg=self.colors['bg'], fg=self.colors['fg'])
        self.progress_label.pack(side=tk.LEFT, padx=10)
    
    def _create_log_panel(self, parent):
        """创建日志面板"""
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        log_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(log_frame, text="执行日志")
        
        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD,
                                                   bg='#1e1e1e', fg='#d4d4d4',
                                                   font=("Consolas", 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        self.log_text.tag_config('INFO', foreground='#4a90d9')
        self.log_text.tag_config('SUCCESS', foreground='#6b9c3e')
        self.log_text.tag_config('ERROR', foreground='#cc4b4b')
        self.log_text.tag_config('WARNING', foreground='#f0a030')
        self.log_text.tag_config('STEP', foreground='#e67e22')
        self.log_text.tag_config('VALIDATION', foreground='#1abc9c')
        
        log_btn_frame = tk.Frame(log_frame, bg=self.colors['bg'])
        log_btn_frame.pack(fill=tk.X, pady=5)
        tk.Button(log_btn_frame, text="清空日志", command=self._clear_log,
                 bg=self.colors['info'], fg='white').pack(side=tk.RIGHT, padx=5)
        
        voice_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(voice_frame, text="语音日志")
        
        self.voice_text = scrolledtext.ScrolledText(voice_frame, wrap=tk.WORD,
                                                     bg='#1e1e1e', fg='#d4d4d4',
                                                     font=("Consolas", 9))
        self.voice_text.pack(fill=tk.BOTH, expand=True)
    
    def _create_detail_panel(self, parent):
        """创建详情面板"""
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        result_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(result_frame, text="测试结果详情")
        
        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD,
                                                      bg='#1e1e1e', fg='#d4d4d4',
                                                      font=("Consolas", 9))
        self.result_text.pack(fill=tk.BOTH, expand=True)
        
        stats_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(stats_frame, text="统计信息")
        
        self.stats_text = scrolledtext.ScrolledText(stats_frame, wrap=tk.WORD,
                                                     bg='#1e1e1e', fg='#d4d4d4',
                                                     font=("Consolas", 9))
        self.stats_text.pack(fill=tk.BOTH, expand=True)
        
        # 步骤验证详情
        step_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(step_frame, text="步骤验证详情")
        
        step_tree_frame = tk.Frame(step_frame, bg=self.colors['bg'])
        step_tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        step_scroll_y = tk.Scrollbar(step_tree_frame, orient=tk.VERTICAL)
        
        self.step_tree = ttk.Treeview(step_tree_frame,
                                      columns=('step_name', 'step_type', 'step_status', 'validation_status', 'detail'),
                                      show='tree headings',
                                      yscrollcommand=step_scroll_y.set)
        
        step_scroll_y.config(command=self.step_tree.yview)
        
        self.step_tree.heading('#0', text='#')
        self.step_tree.heading('step_name', text='步骤名称')
        self.step_tree.heading('step_type', text='类型')
        self.step_tree.heading('step_status', text='步骤状态')
        self.step_tree.heading('validation_status', text='验证状态')
        self.step_tree.heading('detail', text='详情')
        
        self.step_tree.column('#0', width=40)
        self.step_tree.column('step_name', width=200)
        self.step_tree.column('step_type', width=100)
        self.step_tree.column('step_status', width=80)
        self.step_tree.column('validation_status', width=80)
        self.step_tree.column('detail', width=350)
        
        step_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        self.step_tree.pack(fill=tk.BOTH, expand=True)
    
    def _init_framework(self):
        """初始化测试框架"""
        if not FRAMEWORK_AVAILABLE:
            self.log("测试框架模块不可用", "ERROR")
            return
        
        def on_init_complete(result):
            if result:
                self.log("测试框架初始化完成", "SUCCESS")
                self._update_status_display()
                self.status_bar.config(text="就绪 - 测试框架已初始化")
            else:
                self.log("测试框架初始化失败", "ERROR")
                self.status_bar.config(text="错误 - 测试框架初始化失败")
        
        async def init():
            self.framework = VoiceTestFramework(max_retry=self.config.get('max_retry', 3))
            await self.framework.initialize(
                enable_voice=self.config.get('voice_enabled', False),
                enable_ai=self.config.get('ai_enabled', False)
            )
            if self.framework and self.framework.executor:
                self.framework.executor.configure(
                    enable_learning=self.config.get('learning_enabled', True),
                    asr_confidence_threshold=self.config.get('asr_threshold', 0.7)
                )
                self.framework.batch_config['stop_on_failure'] = self.config.get('stop_on_failure', False)
            return True
        
        self.async_helper.run_coro(init(), on_init_complete)
    
    def _update_status_display(self):
        """更新状态显示"""
        pass
    
    def _toggle_ai(self):
        """切换AI功能"""
        self.config['ai_enabled'] = self.ai_var.get()
        self._save_config()
        self._init_framework()
    
    def _toggle_voice(self):
        """切换语音功能"""
        self.config['voice_enabled'] = self.voice_var.get()
        self._save_config()
        self._init_framework()
    
    def _toggle_learning(self):
        """切换学习功能"""
        self.config['learning_enabled'] = self.learning_var.get()
        self._save_config()
        
        if self.framework and self.framework.executor:
            self.framework.executor.configure(enable_learning=self.config['learning_enabled'])
        
        self.log(f"规则学习已{'启用' if self.config['learning_enabled'] else '禁用'}", "INFO")
    
    def log(self, message, level="INFO"):
        """添加日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_line = f"[{timestamp}] [{level}] {message}\n"
        
        self.log_text.insert(tk.END, log_line, level)
        self.log_text.see(tk.END)
        
        if "语音" in message or "ASR" in message or "TTS" in message or "🎤" in message or "🔊" in message:
            self.voice_text.insert(tk.END, log_line, level)
            self.voice_text.see(tk.END)
        
        self.root.update_idletasks()
    
    def _refresh_test_list(self):
        """刷新测试用例列表"""
        for item in self.test_tree.get_children():
            self.test_tree.delete(item)
        
        test_dir = self.test_dir_var.get()
        if not os.path.exists(test_dir):
            self.log(f"测试目录不存在: {test_dir}", "WARNING")
            return
        
        self.test_cases_cache = []
        self.test_case_map = {}
        
        for root, dirs, files in os.walk(test_dir):
            for file in files:
                if file.endswith('.json') and not file.startswith('_'):
                    file_path = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path, test_dir)
                    
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            cases = data if isinstance(data, list) else [data]
                            
                            for index, case in enumerate(cases):
                                case['_file'] = rel_path
                                case['_file_path'] = file_path
                                item_id = f"case_{rel_path.replace(os.sep, '_')}_{index}"
                                case['_item_id'] = item_id
                                self.test_cases_cache.append(case)
                                self.test_case_map[item_id] = case
                                
                                if 'step_validation_pairs' in case:
                                    steps_count = len(case.get('step_validation_pairs', []))
                                else:
                                    steps_count = len(case.get('steps', []))
                                
                                self.test_tree.insert("", "end", item_id, 
                                                     text=case.get('case_id', ''),
                                                     values=(
                                                         case.get('name', '')[:50],
                                                         "待执行",
                                                         "",
                                                         "",
                                                         steps_count
                                                     ))
                    except Exception as e:
                        self.log(f"加载失败 {file}: {e}", "ERROR")
        
        self.log(f"刷新完成，共 {len(self.test_cases_cache)} 个测试用例", "INFO")
        self.status_bar.config(text=f"找到 {len(self.test_cases_cache)} 个测试用例")
    
    def _filter_test_list(self):
        """过滤测试列表"""
        search_text = self.search_var.get().lower()
        
        for item in self.test_tree.get_children():
            values = self.test_tree.item(item, 'values')
            name = values[0].lower() if values else ""
            if search_text in name:
                parent = self.test_tree.parent(item)
                self.test_tree.attach(item, parent)
            else:
                self.test_tree.detach(item)
    
    def _select_all(self):
        """全选"""
        for item in self.test_tree.get_children():
            self.test_tree.selection_add(item)
    
    def _deselect_all(self):
        """取消全选"""
        self.test_tree.selection_remove(*self.test_tree.selection())
    
    def _on_test_selected(self, event):
        """测试用例选中事件"""
        selection = self.test_tree.selection()
        if not selection:
            return
        
        for item in self.step_tree.get_children():
            self.step_tree.delete(item)
        
        item_id = selection[0]
        case = self.test_case_map.get(item_id)
        if case:
            self._display_case_steps(case)
    
    def _display_case_steps(self, case: Dict):
        """显示用例步骤"""
        for item in self.step_tree.get_children():
            self.step_tree.delete(item)
        
        if 'step_validation_pairs' in case:
            pairs = case.get('step_validation_pairs', [])
            for i, pair in enumerate(pairs):
                step = pair.get('step', {})
                validation = pair.get('validation', {})
                
                step_name = step.get('name', f'步骤{i+1}')
                step_type = step.get('type', 'unknown')
                
                expected = step.get('expected_text', '')
                if expected:
                    detail = f"期望: '{expected}'"
                else:
                    detail = validation.get('description', '')[:50] if validation else ""
                
                self.step_tree.insert("", "end", values=(
                    f"{i+1}",
                    step_name,
                    step_type,
                    "待执行",
                    "待验证",
                    detail
                ))
        else:
            steps = case.get('steps', [])
            expected = case.get('expected_results', [])
            
            for i, step in enumerate(steps):
                step_name = step.get('name', f'步骤{i+1}')
                step_type = step.get('type', 'unknown')
                exp = expected[i] if i < len(expected) else {}
                detail = exp.get('description', '')[:50] if exp else ""
                
                self.step_tree.insert("", "end", values=(
                    f"{i+1}",
                    step_name,
                    step_type,
                    "待执行",
                    "待验证",
                    detail
                ))
    
    def _run_all_tests(self):
        """执行所有测试"""
        if self.is_running:
            messagebox.showwarning("提示", "测试正在执行中，请稍后")
            return
        
        if not self.framework:
            messagebox.showerror("错误", "测试框架未初始化")
            return
        
        if not self.test_cases_cache:
            messagebox.showwarning("提示", "没有测试用例")
            return
        
        self.is_running = True
        self._set_running_state(True)
        
        retry_count = self.config.get('max_retry', 3)
        
        self.log("=" * 60, "INFO")
        self.log(f"开始执行所有测试用例", "INFO")
        self.log(f"最大重试次数: {retry_count}", "INFO")
        self.log(f"失败策略: {'停止后续用例' if self.config.get('stop_on_failure', False) else '继续执行'}", "INFO")
        self.log(f"AI状态: {'已启用' if self.config.get('ai_enabled') else '禁用'}", "INFO")
        self.log(f"语音状态: {'已启用' if self.config.get('voice_enabled') else '禁用'}", "INFO")
        self.log("=" * 60, "INFO")
        
        def on_complete(results):
            self.is_running = False
            self._set_running_state(False)
            self.progress_var.set(0)
            
            if results is None:
                self.log("测试执行失败，未返回结果", "ERROR")
                self.status_bar.config(text="测试执行失败")
                return
            
            if not isinstance(results, (list, tuple)):
                results = [results] if results else []
            
            passed = sum(1 for r in results if r and hasattr(r, 'is_success') and r.is_success())
            failed = len(results) - passed
            
            total_retries = sum(getattr(r, 'retry_count', 0) for r in results if r)
            
            self.log(f"测试执行完成: 通过={passed}, 失败={failed}, 总重试次数={total_retries}", "SUCCESS")
            self.status_bar.config(text=f"测试完成 - 通过:{passed} 失败:{failed} 重试:{total_retries}")
            
            self._update_tree_with_results(results)
            self._update_stats_display(results)
        
        def on_error(error):
            self.is_running = False
            self._set_running_state(False)
            self.log(f"测试执行异常: {error}", "ERROR")
            self.status_bar.config(text="测试执行异常")
        
        async def run():
            self.framework.max_retry = self.config.get('max_retry', 3)
            self.framework.batch_config['stop_on_failure'] = self.config.get('stop_on_failure', False)
            
            test_dir = self.test_dir_var.get()
            results = await self.framework.run_test_directory(test_dir, max_concurrent=1)
            
            self.current_results = results
            return results
        
        self.async_helper.run_coro(run(), on_complete, on_error)
        self._update_progress()
    
    def _run_selected_tests(self):
        """执行选中的测试"""
        selected = self.test_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要执行的测试用例")
            return
        
        if not self.framework:
            messagebox.showerror("错误", "测试框架未初始化")
            return
        
        selected_cases = []
        for item in selected:
            case = self.test_case_map.get(item)
            if case:
                selected_cases.append(case)
        
        if not selected_cases:
            messagebox.showwarning("提示", "未找到选中的测试文件")
            return
        
        self.is_running = True
        self._set_running_state(True)
        
        self.log(f"开始执行 {len(selected_cases)} 个选中的测试用例", "INFO")
        
        def on_error(error):
            self.is_running = False
            self._set_running_state(False)
            self.log(f"测试执行异常: {error}", "ERROR")
        
        async def run():
            results = []
            for case in selected_cases:
                file_path = case.get('_file_path')
                if file_path:
                    result = await self.framework.run_single_file(file_path, case_id=case.get('case_id'))
                    results.append((case.get('_item_id'), result))
            return results
        
        def on_complete(results):
            self.is_running = False
            self._set_running_state(False)
            
            if results is None:
                self.log("测试执行失败", "ERROR")
                return
            
            if not isinstance(results, (list, tuple)):
                results = [results] if results else []
            
            selected_items = [item_id for item_id, _ in results]
            result_objects = [result for _, result in results]
            passed = sum(1 for r in result_objects if r and hasattr(r, 'is_success') and r.is_success())
            self.log(f"选中测试执行完成: 通过={passed}/{len(result_objects)}", "SUCCESS")
            self._update_tree_with_results(result_objects, selected_items=selected_items)
        
        self.async_helper.run_coro(run(), on_complete, on_error)
    
    def _update_tree_with_results(self, results, selected_items=None):
        """更新树形列表中的结果"""
        if not results:
            return
        
        if selected_items:
            item_ids = selected_items
        else:
            item_ids = list(self.test_tree.get_children())
        
        if not item_ids:
            return
        
        for i, result in enumerate(results):
            if result is None:
                continue
            if i >= len(item_ids):
                break
            item = item_ids[i]
            if hasattr(result, 'status'):
                if hasattr(result.status, 'value'):
                    if result.status.value in ['success', 'SUCCESS']:
                        status = "✅ 通过"
                    elif result.status.value in ['failed', 'FAILED']:
                        status = "❌ 失败"
                    else:
                        status = result.status.value
                else:
                    status = "✅ 通过" if result.is_success() else "❌ 失败"
            else:
                status = "✅ 通过" if result.is_success() else "❌ 失败"
            
            duration = f"{result.duration:.2f}" if hasattr(result, 'duration') else ""
            retry = str(getattr(result, 'retry_count', 0))
            
            self.test_tree.set(item, 'status', status)
            self.test_tree.set(item, 'duration', duration)
            self.test_tree.set(item, 'retry', retry)
            
            self._update_step_details(result)
    
    def _update_step_details(self, result):
        """更新步骤详情"""
        for item in self.step_tree.get_children():
            self.step_tree.delete(item)
        
        if hasattr(result, 'step_results') and result.step_results:
            for step_result in result.step_results:
                if hasattr(step_result, 'status'):
                    if hasattr(step_result.status, 'value'):
                        status_val = step_result.status.value
                        if status_val in ['success', 'SUCCESS']:
                            step_status = "✅ 成功"
                        elif status_val in ['failed', 'FAILED']:
                            step_status = "❌ 失败"
                        elif status_val in ['error', 'ERROR']:
                            step_status = "⚠️ 错误"
                        else:
                            step_status = "⏳ 待执行"
                    else:
                        step_status = "✅ 成功" if step_result.status == StepStatus.SUCCESS else "❌ 失败"
                else:
                    step_status = "未知"
                
                validation_status = "待验证"
                if hasattr(step_result, 'assertion_results') and step_result.assertion_results:
                    all_passed = all(a.get('passed', False) for a in step_result.assertion_results)
                    validation_status = "✅ 通过" if all_passed else "❌ 失败"
                elif hasattr(step_result, 'status'):
                    if hasattr(step_result.status, 'value'):
                        if step_result.status.value in ['success', 'SUCCESS']:
                            validation_status = "✅ 通过"
                        elif step_result.status.value in ['failed', 'FAILED', 'error', 'ERROR']:
                            validation_status = "❌ 失败"
                
                detail = ""
                if hasattr(step_result, 'error_message') and step_result.error_message:
                    detail = step_result.error_message[:50]
                elif hasattr(step_result, 'output_data') and step_result.output_data:
                    output = step_result.output_data
                    if 'recognized_text' in output:
                        detail = f"识别: '{output.get('recognized_text', '')}'"
                    elif 'text' in output:
                        detail = f"播报: '{output.get('text', '')}'"
                    elif output.get('success') is False:
                        detail = output.get('error', '执行失败')[:50]
                
                step_name = getattr(step_result, 'step_name', f'步骤{step_result.step_id + 1}')
                step_type = getattr(step_result, 'step_type', 'unknown')
                
                self.step_tree.insert("", "end", values=(
                    step_result.step_id + 1,
                    step_name,
                    step_type,
                    step_status,
                    validation_status,
                    detail[:50] if detail else ""
                ))
    
    def _update_stats_display(self, results):
        """更新统计显示"""
        if not results:
            return
        
        total = len(results)
        passed = sum(1 for r in results if r and r.is_success())
        
        retry_cases = sum(1 for r in results if r and hasattr(r, 'retry_count') and r.retry_count > 0)
        total_retries = sum(getattr(r, 'retry_count', 0) for r in results if r)
        
        total_steps = sum(getattr(r, 'total_steps', 0) for r in results if r)
        passed_steps = sum(getattr(r, 'success_steps', 0) for r in results if r)
        
        voice_total = 0
        voice_success = 0
        for r in results:
            if r and hasattr(r, 'voice_stats') and r.voice_stats:
                voice_total += r.voice_stats.get('total', 0)
                voice_success += r.voice_stats.get('success', 0)
        
        self.stats_text.delete(1.0, tk.END)
        stats_info = f"""
========== 测试统计 ==========

总用例数: {total}
通过: {passed}
失败: {total - passed}
通过率: {passed/total*100:.1f}% if total > 0 else 0%

========== 步骤统计 ==========

总步骤数: {total_steps}
通过步骤: {passed_steps}
失败步骤: {total_steps - passed_steps}
步骤通过率: {passed_steps/total_steps*100:.1f}% if total_steps > 0 else 0%

========== 重试统计 ==========

重试配置: {self.config.get('max_retry', 3)} 次
重试用例数: {retry_cases}
总重试次数: {total_retries}
平均重试次数: {total_retries/retry_cases:.1f}次 if retry_cases > 0 else 0次

========== 语音统计 ==========

语音步骤: {voice_total}
语音成功: {voice_success}
语音成功率: {voice_success/voice_total*100:.1f}% if voice_total > 0 else 0%

========== 配置信息 ==========

失败策略: {'失败后停止' if self.config.get('stop_on_failure') else '失败后继续'}
语音功能: {'已启用' if self.config.get('voice_enabled') else '已禁用'}
ASR阈值: {self.config.get('asr_threshold', 0.7)}
        """
        self.stats_text.insert(tk.END, stats_info)
    
    def _update_progress(self):
        """更新进度"""
        if not self.is_running:
            return
        
        current = self.progress_var.get()
        if current < 95:
            self.progress_var.set(current + 5)
            self.progress_label.config(text=f"{int(current)}%")
            self.root.after(500, self._update_progress)
        else:
            self.progress_var.set(100)
            self.progress_label.config(text="100%")
    
    def _set_running_state(self, running: bool):
        """设置运行状态"""
        state = tk.DISABLED if running else tk.NORMAL
        self.run_all_btn.config(state=state)
        self.run_selected_btn.config(state=state)
        self.stop_btn.config(state=tk.NORMAL if running else tk.DISABLED)
        self.excel_btn.config(state=state)
        self.config_btn.config(state=state)
        self.clear_btn.config(state=state)
    
    def _stop_tests(self):
        """停止测试"""
        self.is_running = False
        self.log("正在停止测试...", "WARNING")
        self.status_bar.config(text="正在停止测试...")
        
        if self.framework and self.framework.executor:
            # 使用正确的停止方法
            try:
                # 方法1: 如果有 stop_execution 方法
                if hasattr(self.framework.executor, 'stop_execution'):
                    for exec_id in list(self.framework.executor.active_executions.keys()):
                        self.framework.executor.stop_execution(exec_id)
                # 方法2: 使用 shutdown 方法
                elif hasattr(self.framework.executor, 'shutdown'):
                    self.framework.executor.shutdown()
                # 方法3: 直接清空 active_executions
                else:
                    self.framework.executor.active_executions.clear()
                    self.framework.executor.stopped_executions = set()
            except Exception as e:
                self.log(f"停止测试时出错: {e}", "ERROR")
    
    def _clear_results(self):
        """清空结果"""
        for item in self.test_tree.get_children():
            self.test_tree.set(item, 'status', "待执行")
            self.test_tree.set(item, 'duration', "")
            self.test_tree.set(item, 'retry', "")
        
        self.result_text.delete(1.0, tk.END)
        self.stats_text.delete(1.0, tk.END)
        self.step_tree.delete(*self.step_tree.get_children())
        self.log("测试结果已清空", "INFO")
    
    def _clear_log(self):
        """清空日志"""
        self.log_text.delete(1.0, tk.END)
        self.voice_text.delete(1.0, tk.END)
        self.log("日志已清空", "INFO")
    
    def _browse_test_dir(self):
        """浏览测试目录"""
        directory = filedialog.askdirectory(title="选择测试用例目录")
        if directory:
            self.test_dir_var.set(directory)
            self._refresh_test_list()
    
    def _open_test_dir(self):
        """打开测试目录"""
        directory = filedialog.askdirectory(title="选择测试用例目录")
        if directory:
            self.test_dir_var.set(directory)
            self._refresh_test_list()
    
    def _open_test_file(self):
        """打开单个测试文件"""
        file_path = filedialog.askopenfilename(
            title="选择测试用例文件",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        if file_path:
            self.test_dir_var.set(os.path.dirname(file_path))
            self._refresh_test_list()
            
            if messagebox.askyesno("确认", "是否立即执行此测试用例？"):
                if self.framework:
                    self.framework.max_retry = self.config.get('max_retry', 3)
                    
                    def on_complete(result):
                        if result:
                            status = "通过" if result.is_success() else "失败"
                            retry_info = f" (重试{result.retry_count}次)" if hasattr(result, 'retry_count') and result.retry_count > 0 else ""
                            self.log(f"测试完成: {status}{retry_info}", "SUCCESS" if result.is_success() else "ERROR")
                            self._update_tree_with_results([result])
                    
                    self.async_helper.run_coro(
                        self.framework.run_single_file(file_path),
                        on_complete
                    )
    
    def _import_from_excel(self):
        """从Excel导入测试用例"""
        if not EXCEL_AVAILABLE:
            messagebox.showerror("错误", 
                "Excel导入功能不可用。\n\n"
                "请确保:\n"
                "1. excel_to_json_tester.py 文件存在于当前目录\n"
                "2. 已安装 openpyxl 库\n\n"
                "请运行: pip install openpyxl pandas")
            return
        
        file_path = filedialog.askopenfilename(
            title="选择Excel测试用例文件",
            filetypes=[("Excel文件", "*.xlsx *.xls"), ("所有文件", "*.*")]
        )
        
        if not file_path:
            return
        
        self.log(f"开始导入Excel: {os.path.basename(file_path)}", "INFO")
        
        try:
            output_dir = Path("test_cases")
            output_dir.mkdir(parents=True, exist_ok=True)
            
            if ExcelConverterClass is None:
                raise Exception("Excel转换器类未加载")
            
            if ExcelConverterClass.__name__ == 'OptimizedExcelConverter':
                converter = ExcelConverterClass(file_path)
                if converter.load_excel():
                    json_file = converter.save_to_json(str(output_dir))
                    self.log(f"导入成功（优化版）: {json_file}", "SUCCESS")
                else:
                    raise Exception("加载Excel文件失败")
            else:
                converter = ExcelConverterClass(file_path)
                if not converter.load_excel():
                    raise Exception("加载Excel失败")
                
                test_cases = converter.convert()
                
                if not test_cases:
                    raise Exception("没有有效的测试用例")
                
                output_file = output_dir / f"{Path(file_path).stem}.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(test_cases, f, ensure_ascii=False, indent=2)
                
                self.log(f"导入成功: {len(test_cases)}个用例", "SUCCESS")
            
            self._refresh_test_list()
            messagebox.showinfo("导入成功", f"测试用例已导入到 {output_dir}/ 目录")
            
        except Exception as e:
            self.log(f"导入失败: {e}", "ERROR")
            import traceback
            traceback.print_exc()
            messagebox.showerror("导入失败", str(e))
    
    def _batch_import_excel(self):
        """批量导入Excel文件"""
        if not EXCEL_AVAILABLE:
            messagebox.showerror("错误", 
                "Excel导入功能不可用。\n\n"
                "请确保:\n"
                "1. excel_to_json_tester.py 文件存在于当前目录\n"
                "2. 已安装 openpyxl 库\n\n"
                "请运行: pip install openpyxl pandas")
            return
        
        files = filedialog.askopenfilenames(
            title="选择多个Excel测试用例文件",
            filetypes=[("Excel文件", "*.xlsx *.xls"), ("所有文件", "*.*")]
        )
        
        if not files:
            return
        
        output_dir = Path("test_cases")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        success_count = 0
        fail_count = 0
        
        for file_path in files:
            try:
                self.log(f"处理: {Path(file_path).name}", "INFO")
                
                if ExcelConverterClass is None:
                    raise Exception("Excel转换器类未加载")
                
                if ExcelConverterClass.__name__ == 'OptimizedExcelConverter':
                    converter = ExcelConverterClass(file_path)
                    if converter.load_excel():
                        converter.save_to_json(str(output_dir))
                        success_count += 1
                        self.log(f"  ✅ 导入成功: {Path(file_path).name}", "SUCCESS")
                    else:
                        raise Exception("加载Excel文件失败")
                else:
                    converter = ExcelConverterClass(file_path)
                    if converter.load_excel():
                        test_cases = converter.convert()
                        if test_cases:
                            output_file = output_dir / f"{Path(file_path).stem}.json"
                            with open(output_file, 'w', encoding='utf-8') as f:
                                json.dump(test_cases, f, ensure_ascii=False, indent=2)
                            success_count += 1
                            self.log(f"  ✅ 导入成功: {Path(file_path).name} ({len(test_cases)}个用例)", "SUCCESS")
                        else:
                            raise Exception("没有有效的测试用例")
                    else:
                        raise Exception("加载Excel失败")
                        
            except Exception as e:
                fail_count += 1
                self.log(f"  ❌ 导入失败 {Path(file_path).name}: {e}", "ERROR")
        
        self._refresh_test_list()
        
        messagebox.showinfo("批量导入完成", 
            f"导入完成！\n\n"
            f"成功: {success_count} 个文件\n"
            f"失败: {fail_count} 个文件\n\n"
            f"输出目录: {output_dir}")
    
    def _generate_samples(self):
        """生成示例测试用例"""
        if create_sample_test_cases:
            if messagebox.askyesno("确认", "将在当前目录创建示例测试用例，是否继续？"):
                create_sample_test_cases("test_cases")
                self.log("示例测试用例已创建到 test_cases/ 目录", "SUCCESS")
                self._refresh_test_list()
        else:
            sample_cases = [
                {
                    "case_id": "SAMPLE_001",
                    "name": "[P0] 示例测试用例 - 等待测试",
                    "priority": "P0",
                    "category": "示例",
                    "steps": [
                        {"name": "等待1秒", "type": "wait", "time": 1},
                        {"name": "等待2秒", "type": "wait", "time": 2}
                    ],
                    "expected_results": [
                        {"type": "state", "description": "等待完成", "expect": True}
                    ]
                },
                {
                    "case_id": "SAMPLE_002",
                    "name": "[P1] 示例测试用例 - 语音测试",
                    "priority": "P1",
                    "category": "示例",
                    "steps": [
                        {
                            "name": "语音输入",
                            "type": "voice_input",
                            "description": "语音输入'你好风行'",
                            "duration": 5,
                            "expected_text": "你好风行"
                        }
                    ],
                    "expected_results": [
                        {"type": "voice_verify", "description": "语音识别成功", "expect": True}
                    ]
                }
            ]
            
            output_dir = Path("test_cases")
            output_dir.mkdir(parents=True, exist_ok=True)
            output_file = output_dir / "sample_cases.json"
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(sample_cases, f, ensure_ascii=False, indent=2)
            
            self.log(f"示例测试用例已创建: {output_file}", "SUCCESS")
            self._refresh_test_list()
    
    def _create_test_case_template(self):
        """创建测试用例模板"""
        template = {
            "case_id": "TEMPLATE_001",
            "name": "[P1] 测试用例模板",
            "description": "这是一个测试用例模板，用于参考编写测试用例",
            "category": "示例",
            "priority": "P1",
            "preconditions": [
                {"name": "系统已启动", "type": "check", "condition": "系统正常"}
            ],
            "step_validation_pairs": [
                {
                    "step": {
                        "name": "唤醒语音助手",
                        "type": "voice_input",
                        "description": "语音输入'你好风行'",
                        "duration": 3,
                        "expected_text": "你好风行",
                        "confidence_threshold": 0.7
                    },
                    "validation": {
                        "type": "state",
                        "description": "语音助手被唤醒",
                        "expect": True
                    }
                },
                {
                    "step": {
                        "name": "等待响应",
                        "type": "wait",
                        "time": 2
                    },
                    "validation": {
                        "type": "state",
                        "description": "系统响应正常",
                        "expect": True
                    }
                }
            ],
            "timeout": 60,
            "retry_count": 1,
            "tags": ["示例", "P1", "voice_test"]
        }
        
        template_file = Path("test_cases") / "_template.json"
        template_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(template_file, 'w', encoding='utf-8') as f:
            json.dump(template, f, ensure_ascii=False, indent=2)
        
        self.log(f"测试用例模板已创建: {template_file}", "SUCCESS")
        self._refresh_test_list()
        
        messagebox.showinfo("模板已创建", 
            f"测试用例模板已保存到:\n{template_file}\n\n"
            "您可以复制此文件并根据需要修改。")
    
    def _show_test_stats(self):
        """显示详细的测试统计"""
        if not self.current_results:
            messagebox.showinfo("提示", "没有测试结果，请先执行测试")
            return
        
        self._update_stats_display(self.current_results)
    
    def _generate_report(self):
        """生成报告"""
        if not self.framework or not self.framework.test_results:
            messagebox.showwarning("提示", "没有测试结果，请先执行测试")
            return
        
        file_path = filedialog.asksaveasfilename(
            title="保存报告",
            defaultextension=".json",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        
        if file_path:
            report = self.framework.generate_report(output_file=file_path)
            self.log(f"报告已生成: {file_path}", "SUCCESS")
            messagebox.showinfo("报告已生成", f"报告已保存到:\n{file_path}")
    
    def _view_reports(self):
        """查看历史报告"""
        reports_dir = Path("reports")
        if not reports_dir.exists():
            messagebox.showinfo("提示", "没有历史报告")
            return
        
        import subprocess
        import platform
        
        if platform.system() == "Windows":
            os.startfile(reports_dir)
        elif platform.system() == "Darwin":
            subprocess.run(["open", reports_dir])
        else:
            subprocess.run(["xdg-open", reports_dir])
    
    def _export_report(self):
        """导出JSON报告"""
        self._generate_report()
    
    def _show_full_config(self):
        """显示完整配置对话框"""
        dialog = tk.Toplevel(self.root)
        dialog.title("配置 - AI模型和语音控制")
        dialog.geometry("700x600")
        dialog.configure(bg='#2b2b2b')
        dialog.transient(self.root)
        dialog.grab_set()
        
        notebook = ttk.Notebook(dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # AI配置页
        ai_frame = tk.Frame(notebook, bg='#2b2b2b')
        notebook.add(ai_frame, text="AI模型配置")
        
        self.ai_enabled = tk.BooleanVar(value=self.config.get('ai_enabled', False))
        tk.Checkbutton(ai_frame, text="启用AI模型", variable=self.ai_enabled,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 10, "bold")).pack(anchor=tk.W, pady=10, padx=20)
        
        api_frame = tk.LabelFrame(ai_frame, text="DeepSeek API配置", 
                                  bg='#2b2b2b', fg='white', font=("微软雅黑", 9))
        api_frame.pack(fill=tk.X, padx=20, pady=10)
        
        tk.Label(api_frame, text="API Key:", bg='#2b2b2b', fg='white').grid(row=0, column=0, sticky=tk.W, padx=10, pady=5)
        self.api_key_var = tk.StringVar(value=self.config.get('api_key', ''))
        tk.Entry(api_frame, textvariable=self.api_key_var, width=40, show='*', bg='#3c3c3c', fg='white').grid(row=0, column=1, padx=10, pady=5)
        
        tk.Label(api_frame, text="Base URL:", bg='#2b2b2b', fg='white').grid(row=1, column=0, sticky=tk.W, padx=10, pady=5)
        self.base_url_var = tk.StringVar(value=self.config.get('base_url', 'https://api.deepseek.com'))
        tk.Entry(api_frame, textvariable=self.base_url_var, width=40, bg='#3c3c3c', fg='white').grid(row=1, column=1, padx=10, pady=5)
        
        tk.Label(api_frame, text="模型:", bg='#2b2b2b', fg='white').grid(row=2, column=0, sticky=tk.W, padx=10, pady=5)
        self.model_var = tk.StringVar(value=self.config.get('model', 'deepseek-chat'))
        ttk.Combobox(api_frame, textvariable=self.model_var, 
                    values=['deepseek-chat', 'deepseek-coder'], width=37).grid(row=2, column=1, padx=10, pady=5)
        
        # 测试执行配置页
        test_config_frame = tk.Frame(notebook, bg='#2b2b2b')
        notebook.add(test_config_frame, text="测试执行配置")
        
        retry_frame = tk.LabelFrame(test_config_frame, text="重试配置", 
                                    bg='#2b2b2b', fg='white', font=("微软雅黑", 10, "bold"))
        retry_frame.pack(fill=tk.X, padx=20, pady=10)
        
        tk.Label(retry_frame, text="最大重试次数:", bg='#2b2b2b', fg='white', 
                font=("微软雅黑", 9)).pack(anchor=tk.W, padx=10, pady=5)
        
        retry_value_frame = tk.Frame(retry_frame, bg='#2b2b2b')
        retry_value_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.retry_count_var = tk.IntVar(value=self.config.get('max_retry', 3))
        tk.Spinbox(retry_value_frame, from_=0, to=10, 
                  textvariable=self.retry_count_var,
                  width=5, font=("微软雅黑", 10),
                  bg='#3c3c3c', fg='white').pack(side=tk.LEFT, padx=5)
        
        tk.Label(retry_value_frame, text="次 (0表示不重试，推荐3-5次)", 
                bg='#2b2b2b', fg='#aaaaaa', font=("微软雅黑", 9)).pack(side=tk.LEFT, padx=5)
        
        stop_frame = tk.LabelFrame(test_config_frame, text="执行策略", 
                                   bg='#2b2b2b', fg='white', font=("微软雅黑", 10, "bold"))
        stop_frame.pack(fill=tk.X, padx=20, pady=10)
        
        self.stop_on_failure_var = tk.BooleanVar(value=self.config.get('stop_on_failure', False))
        tk.Checkbutton(stop_frame, text="失败后停止执行后续用例", 
                      variable=self.stop_on_failure_var,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 9)).pack(anchor=tk.W, padx=10, pady=5)
        
        voice_frame = tk.LabelFrame(test_config_frame, text="语音配置", 
                                    bg='#2b2b2b', fg='white', font=("微软雅黑", 10, "bold"))
        voice_frame.pack(fill=tk.X, padx=20, pady=10)
        
        self.voice_enabled_var = tk.BooleanVar(value=self.config.get('voice_enabled', False))
        tk.Checkbutton(voice_frame, text="启用语音功能", variable=self.voice_enabled_var,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 9)).pack(anchor=tk.W, padx=10, pady=5)
        
        tk.Label(voice_frame, text="ASR置信度阈值:", bg='#2b2b2b', fg='white').pack(anchor=tk.W, padx=10, pady=5)
        self.asr_threshold_var = tk.DoubleVar(value=self.config.get('asr_threshold', 0.7))
        tk.Scale(voice_frame, from_=0, to=1, resolution=0.05, 
                orient=tk.HORIZONTAL, variable=self.asr_threshold_var,
                bg='#2b2b2b', fg='white', length=300).pack(fill=tk.X, padx=10, pady=5)
        
        btn_frame = tk.Frame(dialog, bg='#2b2b2b')
        btn_frame.pack(fill=tk.X, padx=20, pady=20)
        
        def on_save():
            self.config['ai_enabled'] = self.ai_enabled.get()
            self.config['api_key'] = self.api_key_var.get()
            self.config['base_url'] = self.base_url_var.get()
            self.config['model'] = self.model_var.get()
            self.config['max_retry'] = self.retry_count_var.get()
            self.config['stop_on_failure'] = self.stop_on_failure_var.get()
            self.config['voice_enabled'] = self.voice_enabled_var.get()
            self.config['asr_threshold'] = self.asr_threshold_var.get()
            self._save_config()
            
            self.retry_label.config(text=f"{self.config.get('max_retry', 3)}")
            stop_str = "停止" if self.config.get('stop_on_failure', False) else "继续"
            self.stop_label.config(text=stop_str)
            voice_status = "已启用" if self.config.get('voice_enabled') else "已禁用"
            voice_color = self.colors['success'] if self.config.get('voice_enabled') else self.colors['error']
            self.voice_status_label.config(text=voice_status, fg=voice_color)
            
            self._init_framework()
            
            dialog.destroy()
            self.log("配置已保存", "SUCCESS")
        
        tk.Button(btn_frame, text="保存", command=on_save,
                 bg='#6b9c3e', fg='white', padx=20, font=("微软雅黑", 10)).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="取消", command=dialog.destroy,
                 bg='#cc4b4b', fg='white', padx=20, font=("微软雅黑", 10)).pack(side=tk.LEFT, padx=10)
    
    def _show_help(self):
        """显示帮助"""
        help_text = """
语音测试框架使用说明

1. 配置阿里云语音服务
   - 编辑 config/settings.py 中的 SERVICE_CONFIG
   - 或设置环境变量:
     ALIYUN_ACCESS_KEY_ID
     ALIYUN_ACCESS_KEY_SECRET  
     ALIYUN_ASR_APP_KEY
     ALIYUN_TTS_APP_KEY

2. 配置AI模型
   - 点击【设置 -> AI和语音配置】输入DeepSeek API Key
   - 或设置环境变量 DEEPSEEK_API_KEY

3. 重试次数设置
   - 点击【设置 -> AI和语音配置】进入"测试执行配置"页面
   - 设置"最大重试次数"（0表示不重试，推荐3-5次）
   - 设置"失败后停止执行后续用例"策略

4. Excel导入功能
   - 点击工具栏的"📊 从Excel导入"按钮
   - 选择Excel文件
   - 系统自动解析并生成JSON文件到 test_cases/ 目录

5. 测试用例管理
   - 点击"刷新"加载测试目录下的所有JSON文件
   - 支持目录结构，自动识别子目录
   - 支持搜索过滤测试用例

6. 执行测试
   - "执行所有测试": 运行目录下所有测试用例（支持重试）
   - "执行选中测试": 仅运行选中的测试用例

7. 测试用例格式
   - 支持 step_validation_pairs 格式（步骤-验证绑定）
   - 也兼容旧版 steps + expected_results 格式
   - 可通过"创建模板"生成模板

8. 规则学习
   - 测试通过后自动学习规则（需启用学习功能）
   - 新规则需要人工审核

9. 报告生成
   - 支持导出JSON格式报告
   - 包含详细的测试统计、重试记录和结果
        """
        messagebox.showinfo("帮助", help_text)
    
    def _show_about(self):
        """显示关于"""
        about_text = """
语音测试框架 v3.0

智能测试执行平台

功能特性:
- 统一测试执行器
- 语音识别与合成 (阿里云)
- AI辅助决策 (DeepSeek)
- 规则自动学习
- 图形化操作界面
- Excel测试用例导入
- 测试用例自动重试机制
- 步骤-验证绑定执行

重试功能:
- 支持配置最大重试次数（0-10次）
- 任何一次重试成功即视为通过
- 记录所有重试尝试
- 失败后可选择停止或继续

配置方式:
- 阿里云: config/settings.py 或环境变量
- DeepSeek: GUI配置或环境变量
- 重试次数: GUI配置

© 2024 智能测试团队
        """
        messagebox.showinfo("关于", about_text)
    
    def _on_closing(self):
        """关闭窗口"""
        if self.is_running:
            if not messagebox.askyesno("确认", "测试正在执行中，确定要退出吗？"):
                return
        
        self.async_helper.stop()
        if self.framework:
            async def shutdown():
                await self.framework.shutdown()
            self.async_helper.run_coro(shutdown())
        
        self._save_config()
        self.root.destroy()
    
    def run(self):
        """运行GUI"""
        self._refresh_test_list()
        self.root.mainloop()


def main():
    """主函数"""
    app = TestGUI()
    app.run()


if __name__ == "__main__":
    main()