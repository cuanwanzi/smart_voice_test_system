"""
规则审核系统主程序 - 修复线程问题
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import asyncio
import logging
import sys
import os
from pathlib import Path
import queue

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from core.enhanced.enhanced_test_controller import EnhancedHybridController
from gui.rule_review_gui import RuleReviewGUI

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('rule_review.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


class ReviewSystemApp:
    """规则审核系统主应用"""
    
    def __init__(self):
        self.controller = None
        self.gui = None
        self.running = False
        self.task_queue = queue.Queue()  # 用于线程间通信
        
        # 创建主窗口 - 允许调整大小
        self.window = tk.Tk()
        self.window.title("规则审核系统 - 启动")
        self.window.geometry("600x500")
        self.window.minsize(500, 400)
        self.window.resizable(True, True)
        
        # 设置图标（如果有）
        try:
            self.window.iconbitmap(default='icon.ico')
        except:
            pass
        
        # 设置UI
        self._setup_ui()
        
        # 启动任务处理循环
        self._process_task_queue()
        
        # 居中显示
        self.center_window(self.window)
    
    def center_window(self, window):
        """使窗口居中"""
        window.update_idletasks()
        width = window.winfo_width()
        height = window.winfo_height()
        x = (window.winfo_screenwidth() - width) // 2
        y = (window.winfo_screenheight() - height) // 2
        window.geometry(f'{width}x{height}+{x}+{y}')
    
    def _process_task_queue(self):
        """处理任务队列（在主线程中执行）"""
        try:
            while True:
                task = self.task_queue.get_nowait()
                task()
        except queue.Empty:
            pass
        finally:
            # 每100ms检查一次队列
            self.window.after(100, self._process_task_queue)
    
    def _setup_ui(self):
        """设置启动界面"""
        # 使用网格布局
        self.window.grid_rowconfigure(0, weight=1)
        self.window.grid_columnconfigure(0, weight=1)
        
        # 主容器
        main_frame = tk.Frame(self.window, bg='white')
        main_frame.grid(row=0, column=0, sticky='nsew', padx=20, pady=20)
        main_frame.grid_rowconfigure(2, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)
        
        # 标题
        title_frame = tk.Frame(main_frame, bg='#2c3e50', height=100)
        title_frame.grid(row=0, column=0, sticky='ew', pady=(0, 20))
        title_frame.grid_propagate(False)
        title_frame.grid_columnconfigure(0, weight=1)
        
        title_label = tk.Label(
            title_frame,
            text="🤖 规则审核系统",
            font=('Microsoft YaHei', 24, 'bold'),
            bg='#2c3e50',
            fg='white'
        )
        title_label.grid(row=0, column=0, pady=(20, 5))
        
        subtitle_label = tk.Label(
            title_frame,
            text="AI语音HMI自动化测试",
            font=('Microsoft YaHei', 12),
            bg='#2c3e50',
            fg='#ecf0f1'
        )
        subtitle_label.grid(row=1, column=0, pady=(0, 20))
        
        # 配置框架
        config_frame = tk.LabelFrame(
            main_frame, 
            text="系统配置", 
            font=('Microsoft YaHei', 11, 'bold'),
            bg='white',
            padx=20, 
            pady=20
        )
        config_frame.grid(row=1, column=0, sticky='ew', pady=10)
        config_frame.grid_columnconfigure(1, weight=1)
        
        # API Key
        tk.Label(
            config_frame, 
            text="DeepSeek API Key:", 
            font=('Microsoft YaHei', 10),
            bg='white'
        ).grid(row=0, column=0, sticky='w', pady=10, padx=(0, 10))
        
        self.api_key_var = tk.StringVar()
        api_key_entry = tk.Entry(
            config_frame, 
            textvariable=self.api_key_var, 
            font=('Microsoft YaHei', 10),
            show="*"
        )
        api_key_entry.grid(row=0, column=1, sticky='ew', pady=10)
        
        # 规则文件路径
        tk.Label(
            config_frame, 
            text="规则文件路径:", 
            font=('Microsoft YaHei', 10),
            bg='white'
        ).grid(row=1, column=0, sticky='w', pady=10, padx=(0, 10))
        
        # 设置默认路径
        default_rules_path = os.path.join(Path(__file__).parent, "data", "rule", "rules.xlsx")
        self.rules_path_var = tk.StringVar(value=default_rules_path)
        
        path_frame = tk.Frame(config_frame, bg='white')
        path_frame.grid(row=1, column=1, sticky='ew')
        path_frame.grid_columnconfigure(0, weight=1)
        
        rules_entry = tk.Entry(
            path_frame, 
            textvariable=self.rules_path_var, 
            font=('Microsoft YaHei', 10)
        )
        rules_entry.grid(row=0, column=0, sticky='ew', padx=(0, 5))
        
        # 浏览按钮
        tk.Button(
            path_frame,
            text="浏览",
            command=self._browse_rules,
            font=('Microsoft YaHei', 9),
            bg='#3498db',
            fg='white',
            cursor='hand2'
        ).grid(row=0, column=1)
        
        # 学习配置
        tk.Label(
            config_frame, 
            text="学习设置:", 
            font=('Microsoft YaHei', 10, 'bold'),
            bg='white'
        ).grid(row=2, column=0, sticky='w', pady=15)
        
        self.learn_from_ai_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            config_frame,
            text="从AI生成学习（需人工审核）",
            variable=self.learn_from_ai_var,
            bg='white',
            font=('Microsoft YaHei', 10)
        ).grid(row=3, column=0, columnspan=2, sticky='w', pady=2)
        
        self.learn_from_case_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            config_frame,
            text="从通过用例学习（需人工审核）",
            variable=self.learn_from_case_var,
            bg='white',
            font=('Microsoft YaHei', 10)
        ).grid(row=4, column=0, columnspan=2, sticky='w', pady=2)
        
        # 按钮框架
        btn_frame = tk.Frame(main_frame, bg='white')
        btn_frame.grid(row=2, column=0, pady=30)
        btn_frame.grid_columnconfigure(0, weight=1)
        btn_frame.grid_columnconfigure(1, weight=1)
        
        # 开始按钮
        self.start_btn = tk.Button(
            btn_frame,
            text="🚀 开始系统",
            command=self.start_system,
            bg='#27ae60',
            fg='white',
            font=('Microsoft YaHei', 14, 'bold'),
            width=15,
            height=2,
            cursor='hand2',
            relief=tk.RAISED,
            bd=2
        )
        self.start_btn.grid(row=0, column=0, padx=10)
        
        # 退出按钮
        tk.Button(
            btn_frame,
            text="❌ 退出",
            command=self.window.quit,
            bg='#e74c3c',
            fg='white',
            font=('Microsoft YaHei', 14, 'bold'),
            width=15,
            height=2,
            cursor='hand2',
            relief=tk.RAISED,
            bd=2
        ).grid(row=0, column=1, padx=10)
        
        # 状态栏
        status_frame = tk.Frame(self.window, bg='#ecf0f1', height=30)
        status_frame.grid(row=1, column=0, sticky='ew')
        status_frame.grid_propagate(False)
        status_frame.grid_columnconfigure(0, weight=1)
        
        self.status_var = tk.StringVar(value="就绪")
        status_label = tk.Label(
            status_frame,
            textvariable=self.status_var,
            bg='#ecf0f1',
            fg='#7f8c8d',
            font=('Microsoft YaHei', 9)
        )
        status_label.grid(row=0, column=0, sticky='w', padx=10, pady=5)
        
        # 版本信息
        version_label = tk.Label(
            status_frame,
            text="v1.0.0",
            bg='#ecf0f1',
            fg='#7f8c8d',
            font=('Microsoft YaHei', 8)
        )
        version_label.grid(row=0, column=1, sticky='e', padx=10, pady=5)
    
    def _browse_rules(self):
        """浏览规则文件"""
        from tkinter import filedialog
        filename = filedialog.askopenfilename(
            title="选择规则文件",
            filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")]
        )
        if filename:
            self.rules_path_var.set(filename)
    
    def start_system(self):
        """启动系统"""
        # 禁用开始按钮
        self.start_btn.config(state='disabled', text='⏳ 启动中...')
        self.status_var.set("正在启动...")
        
        # 验证配置
        if not self.api_key_var.get():
            messagebox.showwarning("警告", "请输入DeepSeek API Key")
            self.start_btn.config(state='normal', text='🚀 开始系统')
            self.status_var.set("就绪")
            return
        
        # 显示加载窗口
        self._show_loading()
        
        # 在新线程中初始化
        thread = threading.Thread(target=self._initialize_system, daemon=True)
        thread.start()
    
    def _show_loading(self):
        """显示加载窗口"""
        self.loading_window = tk.Toplevel(self.window)
        self.loading_window.title("初始化中")
        self.loading_window.geometry("400x200")
        self.loading_window.transient(self.window)
        self.loading_window.grab_set()
        self.loading_window.resizable(False, False)
        
        # 居中
        self.center_window(self.loading_window)
        
        # 内容
        main_frame = tk.Frame(self.loading_window, bg='white', padx=30, pady=30)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        tk.Label(
            main_frame,
            text="🚀 正在初始化系统...",
            font=('Microsoft YaHei', 16, 'bold'),
            bg='white',
            fg='#2c3e50'
        ).pack(pady=(0, 20))
        
        tk.Label(
            main_frame,
            text="请稍候，正在加载规则和模型",
            font=('Microsoft YaHei', 10),
            bg='white',
            fg='gray'
        ).pack()
        
        self.progress = ttk.Progressbar(main_frame, mode='indeterminate', length=300)
        self.progress.pack(pady=30)
        self.progress.start(10)
        
        self.loading_var = tk.StringVar(value="正在初始化...")
        tk.Label(
            main_frame,
            textvariable=self.loading_var,
            font=('Microsoft YaHei', 9),
            bg='white',
            fg='#7f8c8d'
        ).pack()
    
    def _initialize_system(self):
        """初始化系统（在后台线程执行）"""
        try:
            # 更新加载窗口状态
            self._safe_gui_call(lambda: self.loading_var.set("初始化控制器..."))
            
            # 创建控制器
            self.controller = EnhancedHybridController()
            
            # 配置
            config = {
                'learning': {
                    'enabled': True,
                    'propose_from_ai': self.learn_from_ai_var.get(),
                    'propose_from_passed_cases': self.learn_from_case_var.get(),
                    'min_confidence': 0.8,
                    'require_review': True
                },
                'deepseek': {
                    'api_key': self.api_key_var.get(),
                    'model': 'deepseek-chat',
                    'timeout': 30,
                    'max_retries': 3,
                    'cache_enabled': True
                },
                'rules_path': self.rules_path_var.get()
            }
            
            # 更新状态
            self._safe_gui_call(lambda: self.loading_var.set("加载规则引擎..."))
            
            # 初始化
            self.controller.initialize(config)
            
            # 创建GUI（注意：必须在主线程中创建）
            self._safe_gui_call(self._create_gui)
            
        except Exception as e:
            logger.error(f"初始化失败: {e}")
            self._safe_gui_call(lambda: self._show_error(str(e)))
    
    def _create_gui(self):
        """创建GUI（在主线程中执行）"""
        self.gui = RuleReviewGUI(self.controller, self.task_queue)
        
        # 关闭加载窗口
        if hasattr(self, 'loading_window'):
            self.loading_window.destroy()
        
        # 恢复开始按钮
        self.start_btn.config(state='normal', text='🚀 开始系统')
        
        # 隐藏启动窗口，显示主GUI
        self.window.withdraw()
        
        # 运行GUI
        self.gui.run()
        
        # 当主GUI关闭时，重新显示启动窗口
        self.window.deiconify()
        self.center_window(self.window)
    
    def _show_error(self, error_msg: str):
        """显示错误（在主线程中执行）"""
        if hasattr(self, 'loading_window'):
            self.loading_window.destroy()
        
        # 恢复开始按钮
        self.start_btn.config(state='normal', text='🚀 开始系统')
        
        messagebox.showerror("初始化失败", f"系统初始化失败:\n{error_msg}")
        self.status_var.set("初始化失败")
    
    def _safe_gui_call(self, func):
        """安全地在主线程中执行GUI操作"""
        self.task_queue.put(func)
    
    def run(self):
        """运行应用"""
        self.window.mainloop()


if __name__ == "__main__":
    app = ReviewSystemApp()
    app.run()