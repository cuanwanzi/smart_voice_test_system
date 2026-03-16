"""
review_dialog.py - 规则审核详情对话框（修复线程问题）
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
import threading
import asyncio


class ReviewDialog:
    """规则审核详情对话框"""
    
    def __init__(self, parent, controller, candidate_id: str, candidate_data: dict = None, task_queue=None):
        self.parent = parent
        self.controller = controller
        self.candidate_id = candidate_id
        self.candidate_data = candidate_data
        self.task_queue = task_queue
        
        # 创建窗口
        self.dialog = tk.Toplevel(parent)
        self.dialog.title("规则详情")
        self.dialog.geometry("800x700")
        self.dialog.minsize(700, 600)
        self.dialog.resizable(True, True)
        self.dialog.transient(parent)
        self.dialog.grab_set()
        
        # 居中显示
        self.center_dialog()
        
        # 设置UI
        self._setup_ui()
        
        # 显示数据
        if candidate_data:
            self._display_data(candidate_data)
    
    def center_dialog(self):
        """使对话框居中"""
        self.dialog.update_idletasks()
        width = self.dialog.winfo_width()
        height = self.dialog.winfo_height()
        x = self.parent.winfo_x() + (self.parent.winfo_width() - width) // 2
        y = self.parent.winfo_y() + (self.parent.winfo_height() - height) // 2
        self.dialog.geometry(f'{width}x{height}+{x}+{y}')
    
    def _setup_ui(self):
        """设置UI"""
        # 主容器
        main_frame = tk.Frame(self.dialog, bg='white', padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        main_frame.grid_rowconfigure(2, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)
        
        # 标题
        title_frame = tk.Frame(main_frame, bg='white')
        title_frame.grid(row=0, column=0, sticky='ew', pady=(0, 20))
        title_frame.grid_columnconfigure(0, weight=1)
        
        tk.Label(
            title_frame,
            text="📋 规则详情",
            font=('Microsoft YaHei', 18, 'bold'),
            bg='white'
        ).pack(side=tk.LEFT)
        
        # 规则ID
        self.id_var = tk.StringVar()
        tk.Label(
            title_frame,
            textvariable=self.id_var,
            font=('Consolas', 9),
            fg='gray',
            bg='white'
        ).pack(side=tk.RIGHT)
        
        # 使用Notebook分页
        notebook = ttk.Notebook(main_frame)
        notebook.grid(row=1, column=0, sticky='nsew', pady=(0, 20))
        main_frame.grid_rowconfigure(1, weight=1)
        
        # ===== 基本信息页 =====
        basic_frame = tk.Frame(notebook, bg='#f8f9fa', padx=20, pady=20)
        notebook.add(basic_frame, text="基本信息")
        basic_frame.grid_columnconfigure(1, weight=1)
        
        fields = [
            ("关键词:", "keyword"),
            ("执行类型:", "execute_type"),
            ("来源:", "source"),
            ("置信度:", "confidence"),
            ("创建时间:", "created_time"),
            ("原始语音:", "voice_command")
        ]
        
        self.basic_vars = {}
        for i, (label, field) in enumerate(fields):
            # 标签
            tk.Label(
                basic_frame,
                text=label,
                font=('Microsoft YaHei', 10, 'bold'),
                bg='#f8f9fa'
            ).grid(row=i, column=0, sticky='w', pady=8, padx=(0, 20))
            
            # 值
            var = tk.StringVar()
            self.basic_vars[field] = var
            
            value_label = tk.Label(
                basic_frame,
                textvariable=var,
                font=('Microsoft YaHei', 10),
                bg='#f8f9fa',
                wraplength=400,
                justify=tk.LEFT
            )
            value_label.grid(row=i, column=1, sticky='w', pady=8)
        
        # ===== 命令页 =====
        command_frame = tk.Frame(notebook, bg='#f8f9fa', padx=20, pady=20)
        notebook.add(command_frame, text="命令")
        command_frame.grid_columnconfigure(0, weight=1)
        command_frame.grid_rowconfigure(1, weight=1)
        
        tk.Label(
            command_frame,
            text="执行命令:",
            font=('Microsoft YaHei', 10, 'bold'),
            bg='#f8f9fa'
        ).grid(row=0, column=0, sticky='w', pady=(0, 10))
        
        self.command_text = tk.Text(
            command_frame,
            wrap=tk.WORD,
            font=('Consolas', 11),
            height=8,
            bg='white',
            relief=tk.SUNKEN,
            bd=1
        )
        self.command_text.grid(row=1, column=0, sticky='nsew')
        
        # ===== 描述页 =====
        desc_frame = tk.Frame(notebook, bg='#f8f9fa', padx=20, pady=20)
        notebook.add(desc_frame, text="描述")
        desc_frame.grid_columnconfigure(0, weight=1)
        desc_frame.grid_rowconfigure(1, weight=1)
        
        self.desc_text = tk.Text(
            desc_frame,
            wrap=tk.WORD,
            font=('Microsoft YaHei', 10),
            height=6,
            bg='white',
            relief=tk.SUNKEN,
            bd=1
        )
        self.desc_text.grid(row=1, column=0, sticky='nsew')
        
        # ===== 执行结果页 =====
        result_frame = tk.Frame(notebook, bg='#f8f9fa', padx=20, pady=20)
        notebook.add(result_frame, text="执行结果")
        result_frame.grid_columnconfigure(0, weight=1)
        result_frame.grid_rowconfigure(1, weight=1)
        
        self.result_text = tk.Text(
            result_frame,
            wrap=tk.WORD,
            font=('Consolas', 10),
            height=15,
            bg='#1e1e1e',
            fg='#d4d4d4',
            relief=tk.SUNKEN,
            bd=1
        )
        self.result_text.grid(row=1, column=0, sticky='nsew')
        
        # ===== 按钮 =====
        btn_frame = tk.Frame(main_frame, bg='white')
        btn_frame.grid(row=2, column=0)
        
        # 通过按钮
        tk.Button(
            btn_frame,
            text="✅ 通过",
            bg='#27ae60',
            fg='white',
            font=('Microsoft YaHei', 11, 'bold'),
            width=10,
            cursor='hand2',
            command=self.approve
        ).pack(side=tk.LEFT, padx=5)
        
        # 拒绝按钮
        tk.Button(
            btn_frame,
            text="❌ 拒绝",
            bg='#e74c3c',
            fg='white',
            font=('Microsoft YaHei', 11, 'bold'),
            width=10,
            cursor='hand2',
            command=self.reject
        ).pack(side=tk.LEFT, padx=5)
        
        # 关闭按钮
        tk.Button(
            btn_frame,
            text="关闭",
            bg='#95a5a6',
            fg='white',
            font=('Microsoft YaHei', 11),
            width=8,
            cursor='hand2',
            command=self.dialog.destroy
        ).pack(side=tk.RIGHT, padx=5)
    
    def _safe_gui_call(self, func):
        """安全地在主线程中执行GUI操作"""
        if self.task_queue:
            self.task_queue.put(func)
        else:
            self.dialog.after(0, func)
    
    def _display_data(self, data: dict):
        """显示数据"""
        # 基本信息
        for field, var in self.basic_vars.items():
            var.set(data.get(field, ''))
        
        # 规则ID
        self.id_var.set(f"ID: {data.get('candidate_id', '')}")
        
        # 命令
        self.command_text.delete(1.0, tk.END)
        self.command_text.insert(1.0, data.get('command', ''))
        self.command_text.config(state='disabled')
        
        # 描述
        self.desc_text.delete(1.0, tk.END)
        self.desc_text.insert(1.0, data.get('description', '无描述'))
        self.desc_text.config(state='disabled')
        
        # 执行结果
        self.result_text.delete(1.0, tk.END)
        self.result_text.insert(1.0, data.get('execution_result', '{}'))
        self.result_text.config(state='disabled')
    
    def approve(self):
        """通过"""
        self._review(True)
    
    def reject(self):
        """拒绝"""
        self._review(False)
    
    def _review(self, approved: bool):
        """执行审核"""
        # 创建审核对话框
        review_dialog = tk.Toplevel(self.dialog)
        review_dialog.title("审核规则" if approved else "拒绝规则")
        review_dialog.geometry("550x400")
        review_dialog.minsize(500, 350)
        review_dialog.resizable(True, True)
        review_dialog.transient(self.dialog)
        review_dialog.grab_set()
        
        # 居中
        review_dialog.update_idletasks()
        x = self.dialog.winfo_x() + (self.dialog.winfo_width() - review_dialog.winfo_width()) // 2
        y = self.dialog.winfo_y() + (self.dialog.winfo_height() - review_dialog.winfo_height()) // 2
        review_dialog.geometry(f"+{x}+{y}")
        
        # 颜色
        if approved:
            title_color = '#27ae60'
            btn_color = '#27ae60'
            action_text = "通过"
        else:
            title_color = '#e74c3c'
            btn_color = '#e74c3c'
            action_text = "拒绝"
        
        # 内容
        main_frame = tk.Frame(review_dialog, bg='white', padx=20, pady=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        main_frame.grid_rowconfigure(3, weight=1)
        main_frame.grid_columnconfigure(0, weight=1)
        
        tk.Label(
            main_frame,
            text=f"{'✅' if approved else '❌'} {action_text}规则",
            font=('Microsoft YaHei', 16, 'bold'),
            fg=title_color,
            bg='white'
        ).grid(row=0, column=0, pady=(0, 20))
        
        # 规则信息
        info_frame = tk.Frame(main_frame, bg='#f8f9fa', padx=15, pady=15)
        info_frame.grid(row=1, column=0, sticky='ew', pady=(0, 20))
        info_frame.grid_columnconfigure(1, weight=1)
        
        tk.Label(
            info_frame,
            text="关键词:",
            bg='#f8f9fa',
            font=('Microsoft YaHei', 10, 'bold')
        ).grid(row=0, column=0, sticky='w', pady=2)
        
        tk.Label(
            info_frame,
            text=self.basic_vars['keyword'].get(),
            bg='#f8f9fa',
            font=('Microsoft YaHei', 10),
            wraplength=300
        ).grid(row=0, column=1, sticky='w', pady=2, padx=(10, 0))
        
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
            self._do_review(approved, comment)
            review_dialog.destroy()
            self.dialog.destroy()
        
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
            command=review_dialog.destroy
        ).pack(side=tk.LEFT, padx=10)
    
    def _do_review(self, approved: bool, comment: str):
        """执行审核"""
        def review_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            result = loop.run_until_complete(
                self.controller.review_rule(
                    self.candidate_id,
                    approved,
                    "gui_user",
                    comment
                )
            )
            
            loop.close()
            
            if result.get('success'):
                self._safe_gui_call(lambda: messagebox.showinfo("成功", f"规则已{'通过' if approved else '拒绝'}"))
                if hasattr(self.parent, 'refresh_data'):
                    self._safe_gui_call(self.parent.refresh_data)
            else:
                self._safe_gui_call(lambda: messagebox.showerror("错误", f"审核失败: {result.get('error')}"))
        
        thread = threading.Thread(target=review_thread, daemon=True)
        thread.start()