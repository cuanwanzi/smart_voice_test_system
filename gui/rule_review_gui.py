"""
rule_review_gui.py - 规则审核GUI主界面
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import asyncio
import json
from datetime import datetime
from typing import Dict, List, Optional
import logging
import queue

from gui.review_dialog import ReviewDialog

logger = logging.getLogger(__name__)


class RuleReviewGUI:
    """规则审核GUI主界面 - 修复线程问题"""
    
    def __init__(self, controller, task_queue=None):
        self.controller = controller
        self.task_queue = task_queue or queue.Queue()
        self.window = tk.Tk()
        self.window.title("🤖 规则审核系统 - AI语音HMI自动化测试")
        self.window.geometry("1400x800")
        self.window.minsize(1000, 600)
        self.window.resizable(True, True)
        
        # 设置图标（如果有）
        try:
            self.window.iconbitmap(default='icon.ico')
        except:
            pass
        
        # 配置颜色
        self.colors = {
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
        
        # 设置窗口背景
        self.window.configure(bg=self.colors['bg'])
        
        # 当前选中的候选ID
        self.selected_candidate_id = None
        
        # 初始化UI
        self._setup_ui()
        
        # 启动任务处理循环
        self._process_task_queue()
        
        # 加载数据
        self.refresh_data()
        
        # 设置自动刷新（每30秒）
        self.auto_refresh = True
        self._schedule_refresh()
        
        # 居中显示
        self.center_window()
    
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
    
    def center_window(self):
        """使窗口居中"""
        self.window.update_idletasks()
        width = self.window.winfo_width()
        height = self.window.winfo_height()
        x = (self.window.winfo_screenwidth() - width) // 2
        y = (self.window.winfo_screenheight() - height) // 2
        self.window.geometry(f'{width}x{height}+{x}+{y}')
    
    def _setup_ui(self):
        """设置UI布局"""
        # 主容器
        self.window.grid_rowconfigure(1, weight=1)
        self.window.grid_columnconfigure(0, weight=1)
        
        # ===== 顶部标题栏 =====
        header_frame = tk.Frame(self.window, bg=self.colors['header_bg'], height=80)
        header_frame.grid(row=0, column=0, sticky='ew', padx=0, pady=0)
        header_frame.grid_propagate(False)
        header_frame.grid_columnconfigure(0, weight=1)
        header_frame.grid_columnconfigure(1, weight=0)
        
        # 标题
        title_label = tk.Label(
            header_frame, 
            text="🤖 规则审核系统", 
            bg=self.colors['header_bg'],
            fg=self.colors['header_fg'],
            font=('Microsoft YaHei', 20, 'bold')
        )
        title_label.grid(row=0, column=0, sticky='w', padx=30, pady=20)
        
        # 按钮框架
        btn_frame = tk.Frame(header_frame, bg=self.colors['header_bg'])
        btn_frame.grid(row=0, column=1, sticky='e', padx=30, pady=20)
        
        # 刷新按钮
        refresh_btn = tk.Button(
            btn_frame,
            text="🔄 刷新",
            bg=self.colors['info'],
            fg='white',
            font=('Microsoft YaHei', 10, 'bold'),
            width=8,
            height=1,
            cursor='hand2',
            command=self.refresh_data
        )
        refresh_btn.pack(side=tk.LEFT, padx=5)
        
        # 返回启动页按钮
        back_btn = tk.Button(
            btn_frame,
            text="🏠 返回",
            bg='#95a5a6',
            fg='white',
            font=('Microsoft YaHei', 10, 'bold'),
            width=8,
            height=1,
            cursor='hand2',
            command=self._back_to_launcher
        )
        back_btn.pack(side=tk.LEFT, padx=5)
        
        # 状态标签
        self.status_var = tk.StringVar(value="就绪")
        status_label = tk.Label(
            header_frame,
            textvariable=self.status_var,
            bg=self.colors['header_bg'],
            fg='#ecf0f1',
            font=('Microsoft YaHei', 10)
        )
        status_label.grid(row=1, column=0, columnspan=2, sticky='e', padx=30, pady=(0, 10))
        
        # ===== 主内容区域 =====
        content_frame = tk.Frame(self.window, bg=self.colors['bg'])
        content_frame.grid(row=1, column=0, sticky='nsew', padx=10, pady=10)
        content_frame.grid_rowconfigure(2, weight=1)
        content_frame.grid_columnconfigure(0, weight=1)
        content_frame.grid_columnconfigure(1, weight=1)
        
        # ===== 统计信息区域 =====
        stats_frame = tk.Frame(content_frame, bg='white', relief=tk.RAISED, bd=1)
        stats_frame.grid(row=0, column=0, columnspan=2, sticky='ew', pady=(0, 10))
        stats_frame.grid_columnconfigure(0, weight=1)
        stats_frame.grid_columnconfigure(1, weight=1)
        stats_frame.grid_columnconfigure(2, weight=1)
        stats_frame.grid_columnconfigure(3, weight=1)
        
        self.stats_vars = {
            'pending': tk.StringVar(value="0"),
            'approved': tk.StringVar(value="0"),
            'rejected': tk.StringVar(value="0"),
            'total': tk.StringVar(value="0")
        }
        
        # 待审核
        pending_frame = tk.Frame(stats_frame, bg='white', relief=tk.GROOVE, bd=1)
        pending_frame.grid(row=0, column=0, sticky='nsew', padx=5, pady=5)
        
        tk.Label(
            pending_frame, 
            text="待审核", 
            bg='white',
            fg=self.colors['warning'],
            font=('Microsoft YaHei', 12, 'bold')
        ).pack(pady=(15, 5))
        
        tk.Label(
            pending_frame,
            textvariable=self.stats_vars['pending'],
            bg='white',
            font=('Microsoft YaHei', 32, 'bold')
        ).pack(pady=(0, 15))
        
        # 已通过
        approved_frame = tk.Frame(stats_frame, bg='white', relief=tk.GROOVE, bd=1)
        approved_frame.grid(row=0, column=1, sticky='nsew', padx=5, pady=5)
        
        tk.Label(
            approved_frame, 
            text="已通过", 
            bg='white',
            fg=self.colors['success'],
            font=('Microsoft YaHei', 12, 'bold')
        ).pack(pady=(15, 5))
        
        tk.Label(
            approved_frame,
            textvariable=self.stats_vars['approved'],
            bg='white',
            font=('Microsoft YaHei', 32, 'bold')
        ).pack(pady=(0, 15))
        
        # 已拒绝
        rejected_frame = tk.Frame(stats_frame, bg='white', relief=tk.GROOVE, bd=1)
        rejected_frame.grid(row=0, column=2, sticky='nsew', padx=5, pady=5)
        
        tk.Label(
            rejected_frame, 
            text="已拒绝", 
            bg='white',
            fg=self.colors['danger'],
            font=('Microsoft YaHei', 12, 'bold')
        ).pack(pady=(15, 5))
        
        tk.Label(
            rejected_frame,
            textvariable=self.stats_vars['rejected'],
            bg='white',
            font=('Microsoft YaHei', 32, 'bold')
        ).pack(pady=(0, 15))
        
        # 总提议
        total_frame = tk.Frame(stats_frame, bg='white', relief=tk.GROOVE, bd=1)
        total_frame.grid(row=0, column=3, sticky='nsew', padx=5, pady=5)
        
        tk.Label(
            total_frame, 
            text="总提议", 
            bg='white',
            fg=self.colors['info'],
            font=('Microsoft YaHei', 12, 'bold')
        ).pack(pady=(15, 5))
        
        tk.Label(
            total_frame,
            textvariable=self.stats_vars['total'],
            bg='white',
            font=('Microsoft YaHei', 32, 'bold')
        ).pack(pady=(0, 15))
        
        # ===== 工具栏 =====
        toolbar = tk.Frame(content_frame, bg='white', relief=tk.RAISED, bd=1)
        toolbar.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(0, 10))
        
        # 全选复选框
        self.select_all_var = tk.BooleanVar()
        select_all_cb = tk.Checkbutton(
            toolbar,
            text="全选",
            variable=self.select_all_var,
            command=self._toggle_select_all,
            bg='white',
            font=('Microsoft YaHei', 10)
        )
        select_all_cb.pack(side=tk.LEFT, padx=10, pady=8)
        
        # 批量通过按钮
        batch_approve_btn = tk.Button(
            toolbar,
            text="✅ 批量通过",
            bg=self.colors['success'],
            fg='white',
            font=('Microsoft YaHei', 10, 'bold'),
            cursor='hand2',
            command=self.batch_approve
        )
        batch_approve_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 批量拒绝按钮
        batch_reject_btn = tk.Button(
            toolbar,
            text="❌ 批量拒绝",
            bg=self.colors['danger'],
            fg='white',
            font=('Microsoft YaHei', 10, 'bold'),
            cursor='hand2',
            command=self.batch_reject
        )
        batch_reject_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        # 分隔线
        ttk.Separator(toolbar, orient=tk.VERTICAL).pack(side=tk.LEFT, padx=20, fill=tk.Y, pady=5)
        
        # 筛选标签
        tk.Label(
            toolbar,
            text="筛选:",
            bg='white',
            font=('Microsoft YaHei', 10)
        ).pack(side=tk.LEFT, padx=5)
        
        # 筛选下拉框
        self.filter_var = tk.StringVar(value="全部")
        filter_combo = ttk.Combobox(
            toolbar,
            textvariable=self.filter_var,
            values=["全部", "AI生成", "用例优化"],
            state="readonly",
            width=12,
            font=('Microsoft YaHei', 10)
        )
        filter_combo.pack(side=tk.LEFT, padx=5, pady=5)
        filter_combo.bind('<<ComboboxSelected>>', lambda e: self.refresh_data())
        
        # 右侧空白填充
        tk.Label(toolbar, bg='white').pack(side=tk.RIGHT, fill=tk.X, expand=True)
        
        # ===== 左侧：待审核列表 =====
        left_frame = tk.LabelFrame(
            content_frame, 
            text="📋 待审核规则", 
            bg='white',
            font=('Microsoft YaHei', 11, 'bold'),
            padx=5,
            pady=5
        )
        left_frame.grid(row=2, column=0, sticky='nsew', padx=(0, 5))
        left_frame.grid_rowconfigure(0, weight=1)
        left_frame.grid_columnconfigure(0, weight=1)
        
        # 创建Canvas和Scrollbar
        canvas_frame = tk.Frame(left_frame, bg='white')
        canvas_frame.grid(row=0, column=0, sticky='nsew')
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)
        
        self.canvas = tk.Canvas(canvas_frame, bg='white', highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg='white')
        
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        self.canvas.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        
        # 绑定鼠标滚轮
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        
        # 绑定窗口大小变化
        self.canvas.bind('<Configure>', self._on_canvas_configure)
        
        # ===== 右侧：详情区域 =====
        right_frame = tk.LabelFrame(
            content_frame, 
            text="🔍 规则详情", 
            bg='white',
            font=('Microsoft YaHei', 11, 'bold'),
            padx=5,
            pady=5
        )
        right_frame.grid(row=2, column=1, sticky='nsew', padx=(5, 0))
        right_frame.grid_rowconfigure(0, weight=1)
        right_frame.grid_columnconfigure(0, weight=1)
        
        # 详情文本
        self.detail_text = scrolledtext.ScrolledText(
            right_frame,
            wrap=tk.WORD,
            font=('Consolas', 11),
            bg='#f8f9fa',
            height=20
        )
        self.detail_text.grid(row=0, column=0, sticky='nsew')
        
        # ===== 底部状态栏 =====
        status_frame = tk.Frame(self.window, bg='#ecf0f1', height=30)
        status_frame.grid(row=2, column=0, sticky='ew')
        status_frame.grid_propagate(False)
        status_frame.grid_columnconfigure(0, weight=1)
        
        self.bottom_status_var = tk.StringVar(value="就绪 | 双击规则查看详情 | 窗口可调整大小")
        status_label = tk.Label(
            status_frame,
            textvariable=self.bottom_status_var,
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
    
    def _back_to_launcher(self):
        """返回启动页面"""
        if messagebox.askyesno("确认", "确定要返回启动页面吗？当前页面将关闭。"):
            self.window.quit()
            self.window.destroy()
    
    def _on_canvas_configure(self, event):
        """画布大小变化时调整内部框架宽度"""
        self.canvas.itemconfig(1, width=event.width)
    
    def _on_mousewheel(self, event):
        """鼠标滚轮滚动"""
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
    
    def _toggle_select_all(self):
        """全选/取消全选"""
        select_all = self.select_all_var.get()
        for widget in self.scrollable_frame.winfo_children():
            if isinstance(widget, tk.Frame) and hasattr(widget, 'checkbox_var'):
                widget.checkbox_var.set(select_all)
    
    def refresh_data(self):
        """刷新数据"""
        self.status_var.set("正在加载...")
        self.bottom_status_var.set("正在加载数据...")
        
        # 在新线程中执行
        thread = threading.Thread(target=self._load_data, daemon=True)
        thread.start()
    
    def _load_data(self):
        """加载数据（在后台线程执行）"""
        try:
            # 获取统计信息
            stats = self.controller.get_learning_stats()
            
            # 更新统计显示
            self._safe_gui_call(lambda: self._update_stats(stats))
            
            # 获取待审核列表
            pending = self.controller.get_pending_reviews()
            
            # 更新列表
            self._safe_gui_call(lambda: self._update_list(pending))
            
            self._safe_gui_call(lambda: self.status_var.set("就绪"))
            self._safe_gui_call(lambda: self.bottom_status_var.set(
                f"加载完成 | 共 {len(pending)} 条待审核规则 | 窗口可调整大小"
            ))
            
        except Exception as e:
            logger.error(f"加载数据失败: {e}")
            self._safe_gui_call(lambda: messagebox.showerror("错误", f"加载数据失败: {e}"))
            self._safe_gui_call(lambda: self.status_var.set("加载失败"))
    
    def _safe_gui_call(self, func):
        """安全地在主线程中执行GUI操作"""
        if hasattr(self, 'task_queue'):
            self.task_queue.put(func)
        else:
            # 如果没有任务队列，直接在主线程中执行
            self.window.after(0, func)
    
    def _update_stats(self, stats: Dict):
        """更新统计信息"""
        self.stats_vars['pending'].set(str(stats.get('pending_reviews', 0)))
        self.stats_vars['approved'].set(str(stats.get('approved_rules', 0)))
        self.stats_vars['rejected'].set(str(stats.get('rejected_rules', 0)))
        self.stats_vars['total'].set(str(stats.get('proposed_rules', 0)))
    
    def _update_list(self, pending: List[Dict]):
        """更新待审核列表"""
        # 清空现有列表
        for widget in self.scrollable_frame.winfo_children():
            widget.destroy()
        
        if not pending:
            # 显示空状态
            empty_frame = tk.Frame(self.scrollable_frame, bg='white', height=200)
            empty_frame.pack(fill=tk.BOTH, expand=True)
            
            empty_label = tk.Label(
                empty_frame,
                text="✨ 暂无待审核规则",
                font=('Microsoft YaHei', 16),
                fg='gray',
                bg='white'
            )
            empty_label.pack(expand=True)
            return
        
        # 筛选
        filter_value = self.filter_var.get()
        for item in pending:
            if filter_value == "AI生成" and item.get('source') != 'ai_generated':
                continue
            if filter_value == "用例优化" and item.get('source') != 'case_optimized':
                continue
            
            self._create_list_item(item)
    
    def _create_list_item(self, item: Dict):
        """创建列表项"""
        item_frame = tk.Frame(
            self.scrollable_frame,
            bg='white',
            relief=tk.GROOVE,
            bd=1,
            padx=10,
            pady=10
        )
        item_frame.pack(fill=tk.X, pady=2, padx=2)
        
        # 绑定双击事件
        item_frame.bind('<Double-Button-1>', lambda e, id=item['candidate_id']: self.show_detail_dialog(id))
        
        # 复选框变量
        checkbox_var = tk.BooleanVar()
        item_frame.checkbox_var = checkbox_var
        
        # 第一行：标题和来源
        header_frame = tk.Frame(item_frame, bg='white')
        header_frame.pack(fill=tk.X)
        
        # 复选框
        cb = tk.Checkbutton(
            header_frame,
            variable=checkbox_var,
            bg='white',
            cursor='hand2'
        )
        cb.pack(side=tk.LEFT)
        
        # 关键词
        keyword_label = tk.Label(
            header_frame,
            text=item.get('keyword', ''),
            bg='white',
            font=('Microsoft YaHei', 12, 'bold'),
            cursor='hand2'
        )
        keyword_label.pack(side=tk.LEFT, padx=(5, 10))
        keyword_label.bind('<Double-Button-1>', lambda e, id=item['candidate_id']: self.show_detail_dialog(id))
        
        # 来源标签
        source = item.get('source', '')
        if source == 'ai_generated':
            source_text = "AI生成"
            source_color = self.colors['ai_source']
        else:
            source_text = "用例优化"
            source_color = self.colors['case_source']
        
        source_label = tk.Label(
            header_frame,
            text=source_text,
            bg=source_color,
            fg='white',
            font=('Microsoft YaHei', 9, 'bold'),
            padx=8,
            pady=2
        )
        source_label.pack(side=tk.LEFT, padx=5)
        
        # 第二行：详情
        detail_frame = tk.Frame(item_frame, bg='#f8f9fa', padx=10, pady=8)
        detail_frame.pack(fill=tk.X, pady=(5, 0))
        
        # 使用grid布局
        detail_frame.columnconfigure(1, weight=1)
        
        # 执行类型
        tk.Label(
            detail_frame, 
            text="执行类型:", 
            bg='#f8f9fa', 
            font=('Microsoft YaHei', 9, 'bold')
        ).grid(row=0, column=0, sticky='w', padx=5)
        
        tk.Label(
            detail_frame, 
            text=item.get('execute_type', ''), 
            bg='#f8f9fa',
            font=('Microsoft YaHei', 9)
        ).grid(row=0, column=1, sticky='w', padx=5)
        
        # 命令
        tk.Label(
            detail_frame, 
            text="命令:", 
            bg='#f8f9fa', 
            font=('Microsoft YaHei', 9, 'bold')
        ).grid(row=1, column=0, sticky='w', padx=5)
        
        cmd = item.get('command', '')
        if len(cmd) > 80:
            cmd = cmd[:80] + '...'
        
        cmd_label = tk.Label(
            detail_frame, 
            text=cmd, 
            bg='#f8f9fa',
            font=('Consolas', 9)
        )
        cmd_label.grid(row=1, column=1, sticky='w', padx=5)
        
        # 置信度和创建时间
        info_frame = tk.Frame(detail_frame, bg='#f8f9fa')
        info_frame.grid(row=2, column=0, columnspan=2, sticky='ew', pady=(5, 0))
        
        # 置信度
        confidence = item.get('confidence', '0%')
        tk.Label(
            info_frame, 
            text=f"置信度: {confidence}", 
            bg='#f8f9fa',
            fg=self.colors['info'],
            font=('Microsoft YaHei', 9)
        ).pack(side=tk.LEFT, padx=5)
        
        # 创建时间
        created = item.get('created_time', '')
        if len(created) > 16:
            created = created[:16]
        
        tk.Label(
            info_frame, 
            text=f"创建时间: {created}", 
            bg='#f8f9fa',
            fg='gray',
            font=('Microsoft YaHei', 9)
        ).pack(side=tk.RIGHT, padx=5)
        
        # 第三行：按钮
        btn_frame = tk.Frame(item_frame, bg='white')
        btn_frame.pack(fill=tk.X, pady=(10, 0))
        
        # 查看详情
        tk.Button(
            btn_frame,
            text="📄 查看详情",
            bg=self.colors['info'],
            fg='white',
            font=('Microsoft YaHei', 9, 'bold'),
            width=10,
            cursor='hand2',
            command=lambda id=item['candidate_id']: self.show_detail_dialog(id)
        ).pack(side=tk.LEFT, padx=2)
        
        # 通过
        tk.Button(
            btn_frame,
            text="✅ 通过",
            bg=self.colors['success'],
            fg='white',
            font=('Microsoft YaHei', 9, 'bold'),
            width=8,
            cursor='hand2',
            command=lambda id=item['candidate_id']: self.approve_rule(id)
        ).pack(side=tk.LEFT, padx=2)
        
        # 拒绝
        tk.Button(
            btn_frame,
            text="❌ 拒绝",
            bg=self.colors['danger'],
            fg='white',
            font=('Microsoft YaHei', 9, 'bold'),
            width=8,
            cursor='hand2',
            command=lambda id=item['candidate_id']: self.reject_rule(id)
        ).pack(side=tk.LEFT, padx=2)
        
        # 存储candidate_id
        item_frame.candidate_id = item['candidate_id']
    
    def show_detail_dialog(self, candidate_id: str):
        """显示详情对话框"""
        # 获取候选数据
        candidate = self.controller.get_candidate_for_display(candidate_id)
        if candidate:
            ReviewDialog(self.window, self.controller, candidate_id, candidate, self.task_queue)
    
    def approve_rule(self, candidate_id: str):
        """通过规则"""
        self._show_review_dialog(candidate_id, True)
    
    def reject_rule(self, candidate_id: str):
        """拒绝规则"""
        self._show_review_dialog(candidate_id, False)
    
    def _show_review_dialog(self, candidate_id: str, is_approve: bool):
        """显示审核对话框"""
        dialog = tk.Toplevel(self.window)
        dialog.title("审核规则" if is_approve else "拒绝规则")
        dialog.geometry("550x400")
        dialog.minsize(500, 350)
        dialog.resizable(True, True)
        dialog.transient(self.window)
        dialog.grab_set()
        
        # 居中显示
        dialog.update_idletasks()
        x = self.window.winfo_x() + (self.window.winfo_width() - dialog.winfo_width()) // 2
        y = self.window.winfo_y() + (self.window.winfo_height() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{x}+{y}")
        
        # 设置颜色
        if is_approve:
            title_color = self.colors['success']
            btn_color = self.colors['success']
            action_text = "通过"
        else:
            title_color = self.colors['danger']
            btn_color = self.colors['danger']
            action_text = "拒绝"
        
        # 内容
        main_frame = tk.Frame(dialog, bg='white', padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        main_frame.grid_rowconfigure(3, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)
        
        # 图标和标题
        icon = "✅" if is_approve else "❌"
        tk.Label(
            main_frame,
            text=f"{icon} {action_text}规则",
            font=('Microsoft YaHei', 16, 'bold'),
            fg=title_color,
            bg='white'
        ).grid(row=0, column=0, pady=(0, 20))
        
        # 规则信息
        info_frame = tk.Frame(main_frame, bg='#f8f9fa', padx=15, pady=15)
        info_frame.grid(row=1, column=0, sticky='ew', pady=(0, 20))
        info_frame.grid_columnconfigure(1, weight=1)
        
        # 获取候选信息
        candidate = self.controller.get_candidate_for_display(candidate_id)
        if candidate:
            tk.Label(
                info_frame,
                text="关键词:",
                bg='#f8f9fa',
                font=('Microsoft YaHei', 10, 'bold')
            ).grid(row=0, column=0, sticky='w', pady=2)
            
            tk.Label(
                info_frame,
                text=candidate.get('keyword', ''),
                bg='#f8f9fa',
                font=('Microsoft YaHei', 10),
                wraplength=300
            ).grid(row=0, column=1, sticky='w', pady=2, padx=(10, 0))
            
            tk.Label(
                info_frame,
                text="命令:",
                bg='#f8f9fa',
                font=('Microsoft YaHei', 10, 'bold')
            ).grid(row=1, column=0, sticky='w', pady=2)
            
            cmd_text = tk.Text(info_frame, height=3, width=40, font=('Consolas', 9), wrap=tk.WORD)
            cmd_text.grid(row=1, column=1, sticky='ew', pady=2, padx=(10, 0))
            cmd_text.insert(1.0, candidate.get('command', ''))
            cmd_text.config(state='disabled')
        
        # 审核意见
        tk.Label(
            main_frame,
            text="审核意见:",
            font=('Microsoft YaHei', 11, 'bold'),
            bg='white'
        ).grid(row=2, column=0, sticky='w', pady=(0, 5))
        
        comment_text = tk.Text(main_frame, height=5, font=('Microsoft YaHei', 10), wrap=tk.WORD)
        comment_text.grid(row=3, column=0, sticky='nsew', pady=(0, 20))
        
        # 按钮
        btn_frame = tk.Frame(main_frame, bg='white')
        btn_frame.grid(row=4, column=0)
        
        def submit():
            comment = comment_text.get(1.0, tk.END).strip()
            thread = threading.Thread(
                target=self._do_review,
                args=(candidate_id, is_approve, comment),
                daemon=True
            )
            thread.start()
            dialog.destroy()
        
        tk.Button(
            btn_frame,
            text=action_text,
            bg=btn_color,
            fg='white',
            font=('Microsoft YaHei', 12, 'bold'),
            width=10,
            height=1,
            cursor='hand2',
            command=submit
        ).pack(side=tk.LEFT, padx=10)
        
        tk.Button(
            btn_frame,
            text="取消",
            bg='#95a5a6',
            fg='white',
            font=('Microsoft YaHei', 12),
            width=8,
            height=1,
            cursor='hand2',
            command=dialog.destroy
        ).pack(side=tk.LEFT, padx=10)
    
    def _do_review(self, candidate_id: str, approved: bool, comment: str):
        """执行审核（后台线程）"""
        try:
            # 创建新的事件循环
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            # 执行审核
            result = loop.run_until_complete(
                self.controller.review_rule(
                    candidate_id,
                    approved,
                    "gui_user",
                    comment
                )
            )
            
            loop.close()
            
            if result.get('success'):
                self._safe_gui_call(lambda: messagebox.showinfo(
                    "成功", 
                    f"规则已{'通过' if approved else '拒绝'}"
                ))
                self._safe_gui_call(self.refresh_data)
            else:
                self._safe_gui_call(lambda: messagebox.showerror(
                    "错误", 
                    f"审核失败: {result.get('error')}"
                ))
        except Exception as e:
            logger.error(f"审核失败: {e}")
            self._safe_gui_call(lambda: messagebox.showerror("错误", f"审核失败: {e}"))
    
    def batch_approve(self):
        """批量通过"""
        self._batch_review(True)
    
    def batch_reject(self):
        """批量拒绝"""
        self._batch_review(False)
    
    def _batch_review(self, approved: bool):
        """批量审核"""
        # 获取选中的ID
        selected_ids = []
        for widget in self.scrollable_frame.winfo_children():
            if isinstance(widget, tk.Frame) and hasattr(widget, 'checkbox_var'):
                if widget.checkbox_var.get():
                    selected_ids.append(widget.candidate_id)
        
        if not selected_ids:
            messagebox.showwarning("警告", "请先选择要操作的规则")
            return
        
        # 确认对话框
        action = "通过" if approved else "拒绝"
        if not messagebox.askyesno("确认", f"确定要批量{action} {len(selected_ids)} 条规则吗？"):
            return
        
        # 执行批量审核
        thread = threading.Thread(
            target=self._do_batch_review,
            args=(selected_ids, approved),
            daemon=True
        )
        thread.start()
    
    def _do_batch_review(self, candidate_ids: List[str], approved: bool):
        """执行批量审核（后台线程）"""
        try:
            reviews = [{
                'candidate_id': cid,
                'approved': approved,
                'comment': f'批量{"通过" if approved else "拒绝"}'
            } for cid in candidate_ids]
            
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            results = loop.run_until_complete(
                self.controller.batch_review(reviews, "gui_user")
            )
            
            loop.close()
            
            success_count = sum(1 for r in results if r.get('success'))
            
            self._safe_gui_call(lambda: messagebox.showinfo(
                "完成",
                f"批量审核完成\n成功: {success_count}\n失败: {len(results) - success_count}"
            ))
            
            self._safe_gui_call(self.refresh_data)
            
        except Exception as e:
            logger.error(f"批量审核失败: {e}")
            self._safe_gui_call(lambda: messagebox.showerror("错误", f"批量审核失败: {e}"))
    
    def _schedule_refresh(self):
        """定时刷新"""
        if self.auto_refresh:
            self.refresh_data()
            self.window.after(30000, self._schedule_refresh)  # 30秒后再次刷新
    
    def run(self):
        """运行GUI"""
        self.window.mainloop()