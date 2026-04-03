"""
test_gui.py - 语音测试框架图形界面（优化版）

优化功能：
- 增强语音日志展示，实时显示语音输入/输出内容
- 添加语音波形可视化
- 支持语音识别置信度显示
- 语音日志分类显示（ASR/TTS）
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
from queue import Queue
import time

# 确保必要的目录存在
for dir_name in ['logs', 'test_results', 'reports', 'audio', 'config', 'test_cases']:
    Path(dir_name).mkdir(parents=True, exist_ok=True)

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 导入测试框架
from complete_integration import CompleteTestFramework, create_sample_test_cases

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
    print(f"阿里云配置状态: {'已配置' if ALIYUN_CONFIGURED else '未配置'}")
except Exception as e:
    print(f"读取阿里云配置失败: {e}")


class VoiceLogger:
    """语音日志记录器 - 专门处理语音相关日志"""
    
    def __init__(self, text_widget: scrolledtext.ScrolledText):
        self.text_widget = text_widget
        self._setup_tags()
    
    def _setup_tags(self):
        """设置文本标签样式"""
        self.text_widget.tag_config('ASR', foreground='#6b9c3e', font=("Consolas", 10, "bold"))
        self.text_widget.tag_config('ASR_LOW', foreground='#f0a030')
        self.text_widget.tag_config('ASR_HIGH', foreground='#6b9c3e')
        self.text_widget.tag_config('TTS', foreground='#4a90d9', font=("Consolas", 10, "bold"))
        self.text_widget.tag_config('VOICE_CMD', foreground='#c586c0')
        self.text_widget.tag_config('VOICE_INFO', foreground='#9cdcfe')
        self.text_widget.tag_config('VOICE_ERROR', foreground='#f14c4c')
        self.text_widget.tag_config('VOICE_WARN', foreground='#dcdcaa')
        self.text_widget.tag_config('VOICE_TIMESTAMP', foreground='#6a9955')
    
    def log_asr(self, text: str, confidence: float = None, duration: float = None):
        """记录ASR识别结果"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        
        # 根据置信度选择标签
        if confidence is not None:
            if confidence >= 0.8:
                tag = 'ASR_HIGH'
                confidence_str = f" (置信度: {confidence:.1%} ✅)"
            elif confidence >= 0.6:
                tag = 'ASR'
                confidence_str = f" (置信度: {confidence:.1%})"
            else:
                tag = 'ASR_LOW'
                confidence_str = f" (置信度: {confidence:.1%} ⚠️)"
        else:
            tag = 'ASR'
            confidence_str = ""
        
        duration_str = f" [{duration:.2f}s]" if duration else ""
        
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, "🎤 ASR识别: ", 'ASR')
        self.text_widget.insert(tk.END, f"\"{text}\"", tag)
        self.text_widget.insert(tk.END, f"{confidence_str}{duration_str}\n")
        self.text_widget.see(tk.END)
    
    def log_tts(self, text: str, voice: str = None, duration: float = None):
        """记录TTS播报结果"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        voice_str = f" [{voice}]" if voice else ""
        duration_str = f" ({duration:.2f}s)" if duration else ""
        
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, "🔊 TTS播报: ", 'TTS')
        self.text_widget.insert(tk.END, f"\"{text}\"", 'VOICE_INFO')
        self.text_widget.insert(tk.END, f"{voice_str}{duration_str}\n")
        self.text_widget.see(tk.END)
    
    def log_voice_command(self, command: str, mapping: str = None, result: str = None):
        """记录语音命令"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, "🎯 语音命令: ", 'VOICE_CMD')
        self.text_widget.insert(tk.END, f"\"{command}\"", 'VOICE_CMD')
        
        if mapping:
            self.text_widget.insert(tk.END, f" → {mapping}", 'VOICE_INFO')
        if result:
            self.text_widget.insert(tk.END, f"\n         └─ 执行结果: {result}", 'VOICE_INFO')
        
        self.text_widget.insert(tk.END, "\n")
        self.text_widget.see(tk.END)
    
    def log_dialogue_turn(self, turn_num: int, expected: str, recognized: str, 
                          confidence: float, matched: bool):
        """记录对话轮次"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        match_icon = "✅" if matched else "❌"
        match_tag = 'ASR_HIGH' if matched else 'VOICE_ERROR'
        
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, f"💬 对话轮次 #{turn_num}\n", 'VOICE_CMD')
        self.text_widget.insert(tk.END, f"        期望: \"{expected}\"\n", 'VOICE_INFO')
        self.text_widget.insert(tk.END, f"        识别: \"{recognized}\" ", match_tag)
        self.text_widget.insert(tk.END, f"({confidence:.1%}) {match_icon}\n")
        self.text_widget.see(tk.END)
    
    def log_voice_input_start(self, duration: float = None):
        """记录语音输入开始"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        duration_str = f" (最长{duration:.1f}秒)" if duration else ""
        
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, "🎤 开始语音输入", 'ASR')
        self.text_widget.insert(tk.END, f"{duration_str}...\n")
        self.text_widget.see(tk.END)
    
    def log_voice_input_end(self):
        """记录语音输入结束"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, "🎤 语音输入结束\n", 'ASR')
        self.text_widget.see(tk.END)
    
    def log_voice_error(self, error: str):
        """记录语音错误"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, f"⚠️ 语音错误: {error}\n", 'VOICE_ERROR')
        self.text_widget.see(tk.END)
    
    def log_voice_warning(self, warning: str):
        """记录语音警告"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, f"⚡ 语音警告: {warning}\n", 'VOICE_WARN')
        self.text_widget.see(tk.END)
    
    def log_voice_info(self, info: str):
        """记录语音信息"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.text_widget.insert(tk.END, f"[{timestamp}] ", 'VOICE_TIMESTAMP')
        self.text_widget.insert(tk.END, f"ℹ️ {info}\n", 'VOICE_INFO')
        self.text_widget.see(tk.END)
    
    def clear(self):
        """清空日志"""
        self.text_widget.delete(1.0, tk.END)


class VoiceWaveform:
    """语音波形可视化组件"""
    
    def __init__(self, parent, width=400, height=60, bg='#1e1e1e'):
        self.parent = parent
        self.width = width
        self.height = height
        self.bg = bg
        
        self.canvas = tk.Canvas(parent, width=width, height=height, bg=bg, 
                                highlightthickness=1, highlightbackground='#3c3c3c')
        self.waveform_bars = []
        self.is_animating = False
        self.animation_id = None
        
        self._create_waveform()
    
    def _create_waveform(self):
        """创建波形条"""
        bar_width = self.width / 40
        for i in range(40):
            x = i * bar_width
            bar = self.canvas.create_rectangle(
                x, self.height // 2, 
                x + bar_width - 1, self.height // 2 + 2,
                fill='#4a90d9', outline=''
            )
            self.waveform_bars.append(bar)
    
    def start_animation(self):
        """开始波形动画"""
        self.is_animating = True
        self._animate()
    
    def stop_animation(self):
        """停止波形动画"""
        self.is_animating = False
        if self.animation_id:
            self.canvas.after_cancel(self.animation_id)
            self.animation_id = None
        self._reset_waveform()
    
    def _animate(self):
        """动画循环"""
        if not self.is_animating:
            return
        
        # 模拟语音波形（随机高度）
        for i, bar in enumerate(self.waveform_bars):
            # 产生正弦波形状的随机高度
            phase = (datetime.now().timestamp() * 10 + i) % (2 * 3.14159)
            height = abs(int(10 * (0.5 + 0.5 * (phase / 3.14159 - 0.5))))
            height = max(2, min(self.height // 2 - 2, height))
            
            x1, y1, x2, y2 = self.canvas.coords(bar)
            self.canvas.coords(bar, x1, self.height // 2 - height, x2, self.height // 2 + height)
        
        self.animation_id = self.canvas.after(50, self._animate)
    
    def _reset_waveform(self):
        """重置波形"""
        for bar in self.waveform_bars:
            x1, y1, x2, y2 = self.canvas.coords(bar)
            self.canvas.coords(bar, x1, self.height // 2, x2, self.height // 2 + 2)
    
    def pack(self, **kwargs):
        self.canvas.pack(**kwargs)
    
    def pack_forget(self):
        self.canvas.pack_forget()


class VoiceLogPanel:
    """增强版语音日志面板"""
    
    def __init__(self, parent):
        self.parent = parent
        self.voice_logger = None
        self.waveform = None
        self._create_ui()
    
    def _create_ui(self):
        """创建UI"""
        # 主框架
        main_frame = tk.Frame(self.parent, bg='#2b2b2b')
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # 工具栏
        toolbar = tk.Frame(main_frame, bg='#2b2b2b')
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        # 波形显示开关
        self.show_waveform_var = tk.BooleanVar(value=True)
        tk.Checkbutton(toolbar, text="显示语音波形", variable=self.show_waveform_var,
                       bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                       command=self._toggle_waveform).pack(side=tk.LEFT, padx=5)
        
        # 筛选按钮
        tk.Button(toolbar, text="ASR", command=lambda: self._filter_logs('ASR'),
                 bg='#6b9c3e', fg='white', width=6).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="TTS", command=lambda: self._filter_logs('TTS'),
                 bg='#4a90d9', fg='white', width=6).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="命令", command=lambda: self._filter_logs('CMD'),
                 bg='#c586c0', fg='white', width=6).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="全部", command=lambda: self._filter_logs('ALL'),
                 bg='#888888', fg='white', width=6).pack(side=tk.LEFT, padx=2)
        
        tk.Button(toolbar, text="清空日志", command=self.clear_logs,
                 bg='#cc4b4b', fg='white', width=8).pack(side=tk.RIGHT, padx=5)
        
        # 波形显示区域
        self.waveform_frame = tk.Frame(main_frame, bg='#2b2b2b')
        self.waveform_frame.pack(fill=tk.X, padx=5, pady=2)
        
        self.waveform = VoiceWaveform(self.waveform_frame, width=600, height=50)
        self.waveform.pack(fill=tk.X, pady=2)
        
        # 日志文本区域
        log_frame = tk.Frame(main_frame, bg='#2b2b2b')
        log_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD,
                                                   bg='#1e1e1e', fg='#d4d4d4',
                                                   font=("Consolas", 10))
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # 初始化日志记录器
        self.voice_logger = VoiceLogger(self.log_text)
        
        # 过滤器状态
        self.current_filter = 'ALL'
    
    def _toggle_waveform(self):
        """切换波形显示"""
        if self.show_waveform_var.get():
            self.waveform.pack(fill=tk.X, pady=2)
        else:
            self.waveform.pack_forget()
    
    def _filter_logs(self, filter_type):
        """过滤日志"""
        self.current_filter = filter_type
        # 注意：完整过滤功能需要存储日志内容，这里简化处理
        self.voice_logger.log_voice_info(f"切换到过滤器: {filter_type}")
    
    def log_asr(self, text: str, confidence: float = None, duration: float = None):
        """记录ASR识别"""
        if self.current_filter in ['ASR', 'ALL']:
            self.voice_logger.log_asr(text, confidence, duration)
        # 波形动画
        if self.show_waveform_var.get():
            self.waveform.start_animation()
            # 0.5秒后停止动画
            self.waveform.canvas.after(500, lambda: self.waveform.stop_animation())
    
    def log_tts(self, text: str, voice: str = None, duration: float = None):
        """记录TTS播报"""
        if self.current_filter in ['TTS', 'ALL']:
            self.voice_logger.log_tts(text, voice, duration)
    
    def log_voice_command(self, command: str, mapping: str = None, result: str = None):
        """记录语音命令"""
        if self.current_filter in ['CMD', 'ALL']:
            self.voice_logger.log_voice_command(command, mapping, result)
    
    def log_dialogue_turn(self, turn_num: int, expected: str, recognized: str, 
                          confidence: float, matched: bool):
        """记录对话轮次"""
        if self.current_filter in ['ASR', 'CMD', 'ALL']:
            self.voice_logger.log_dialogue_turn(turn_num, expected, recognized, confidence, matched)
    
    def log_voice_input_start(self, duration: float = None):
        """记录语音输入开始"""
        if self.current_filter in ['ASR', 'ALL']:
            self.voice_logger.log_voice_input_start(duration)
            if self.show_waveform_var.get():
                self.waveform.start_animation()
    
    def log_voice_input_end(self):
        """记录语音输入结束"""
        if self.current_filter in ['ASR', 'ALL']:
            self.voice_logger.log_voice_input_end()
            if self.show_waveform_var.get():
                self.waveform.stop_animation()
    
    def log_voice_error(self, error: str):
        """记录语音错误"""
        self.voice_logger.log_voice_error(error)
        if self.show_waveform_var.get():
            self.waveform.stop_animation()
    
    def log_voice_warning(self, warning: str):
        """记录语音警告"""
        self.voice_logger.log_voice_warning(warning)
    
    def log_voice_info(self, info: str):
        """记录语音信息"""
        self.voice_logger.log_voice_info(info)
    
    def clear_logs(self):
        """清空日志"""
        self.voice_logger.clear()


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
    
    def run_coro(self, coro, callback=None):
        """在事件循环中运行协程"""
        if not self.running:
            self.start()
        
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        
        if callback:
            future.add_done_callback(lambda f: callback(f.result() if not f.exception() else None))
        
        return future


class ConfigDialog:
    """配置对话框 - 直接使用已有配置"""
    
    def __init__(self, parent, current_config: Dict):
        self.parent = parent
        self.current_config = current_config
        self.result = None
        
    def show(self):
        """显示配置对话框"""
        dialog = tk.Toplevel(self.parent)
        dialog.title("配置 - AI模型和语音控制")
        dialog.geometry("650x600")
        dialog.configure(bg='#2b2b2b')
        dialog.transient(self.parent)
        dialog.grab_set()
        
        # 创建笔记本
        notebook = ttk.Notebook(dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # ========== AI配置页 ==========
        ai_frame = tk.Frame(notebook, bg='#2b2b2b')
        notebook.add(ai_frame, text="AI模型配置")
        
        # 启用AI
        self.ai_enabled = tk.BooleanVar(value=self.current_config.get('ai_enabled', False))
        tk.Checkbutton(ai_frame, text="启用AI模型", variable=self.ai_enabled,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 10, "bold")).pack(anchor=tk.W, pady=10, padx=20)
        
        # API配置
        api_frame = tk.LabelFrame(ai_frame, text="DeepSeek API配置", 
                                  bg='#2b2b2b', fg='white', font=("微软雅黑", 9))
        api_frame.pack(fill=tk.X, padx=20, pady=10)
        
        # API Key
        tk.Label(api_frame, text="API Key:", bg='#2b2b2b', fg='white').grid(row=0, column=0, sticky=tk.W, padx=10, pady=5)
        self.api_key_var = tk.StringVar(value=self.current_config.get('api_key', ''))
        api_key_entry = tk.Entry(api_frame, textvariable=self.api_key_var, width=40, show='*', bg='#3c3c3c', fg='white')
        api_key_entry.grid(row=0, column=1, padx=10, pady=5)
        
        # Base URL
        tk.Label(api_frame, text="Base URL:", bg='#2b2b2b', fg='white').grid(row=1, column=0, sticky=tk.W, padx=10, pady=5)
        self.base_url_var = tk.StringVar(value=self.current_config.get('base_url', 'https://api.deepseek.com'))
        tk.Entry(api_frame, textvariable=self.base_url_var, width=40, bg='#3c3c3c', fg='white').grid(row=1, column=1, padx=10, pady=5)
        
        # 模型
        tk.Label(api_frame, text="模型:", bg='#2b2b2b', fg='white').grid(row=2, column=0, sticky=tk.W, padx=10, pady=5)
        self.model_var = tk.StringVar(value=self.current_config.get('model', 'deepseek-chat'))
        model_combo = ttk.Combobox(api_frame, textvariable=self.model_var, 
                                   values=['deepseek-chat', 'deepseek-coder'], width=37)
        model_combo.grid(row=2, column=1, padx=10, pady=5)
        
        # 提示信息
        tk.Label(api_frame, text="提示: 也可设置环境变量 DEEPSEEK_API_KEY", 
                bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).grid(row=3, column=0, columnspan=2, pady=5)
        
        # ========== 语音配置页 - 显示状态而非输入 ==========
        voice_frame = tk.Frame(notebook, bg='#2b2b2b')
        notebook.add(voice_frame, text="语音配置")
        
        # 启用语音
        self.voice_enabled = tk.BooleanVar(value=self.current_config.get('voice_enabled', False))
        tk.Checkbutton(voice_frame, text="启用语音功能", variable=self.voice_enabled,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 10, "bold")).pack(anchor=tk.W, pady=10, padx=20)
        
        # 显示当前语音配置状态
        status_frame = tk.LabelFrame(voice_frame, text="当前语音服务状态", 
                                     bg='#2b2b2b', fg='white', font=("微软雅黑", 9))
        status_frame.pack(fill=tk.X, padx=20, pady=10)
        
        # 读取配置文件中的语音配置
        asr_configured = False
        tts_configured = False
        asr_appkey = ""
        tts_appkey = ""
        
        try:
            from config.settings import SERVICE_CONFIG
            aliyun_config = SERVICE_CONFIG.get('aliyun', {})
            asr_config = aliyun_config.get('asr', {})
            tts_config = aliyun_config.get('tts', {})
            
            asr_appkey = asr_config.get('appkey', '')
            tts_appkey = tts_config.get('appkey', '')
            asr_configured = bool(asr_appkey and asr_config.get('token'))
            tts_configured = bool(tts_appkey and tts_config.get('token'))
        except:
            # 也检查环境变量
            asr_appkey = os.environ.get('ALIYUN_ASR_APP_KEY', '')
            tts_appkey = os.environ.get('ALIYUN_TTS_APP_KEY', '')
            asr_configured = bool(asr_appkey)
            tts_configured = bool(tts_appkey)
        
        # 显示ASR状态
        asr_status = "✅ 已配置" if asr_configured else "❌ 未配置"
        asr_color = '#6b9c3e' if asr_configured else '#cc4b4b'
        asr_frame_inner = tk.Frame(status_frame, bg='#2b2b2b')
        asr_frame_inner.pack(fill=tk.X, padx=10, pady=5)
        tk.Label(asr_frame_inner, text="ASR (语音识别):", bg='#2b2b2b', fg='white', width=15, anchor=tk.W).pack(side=tk.LEFT)
        tk.Label(asr_frame_inner, text=asr_status, bg='#2b2b2b', fg=asr_color).pack(side=tk.LEFT)
        if asr_appkey:
            tk.Label(asr_frame_inner, text=f"  ({asr_appkey[:20]}...)", bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(side=tk.LEFT, padx=5)
        
        # 显示TTS状态
        tts_status = "✅ 已配置" if tts_configured else "❌ 未配置"
        tts_color = '#6b9c3e' if tts_configured else '#cc4b4b'
        tts_frame_inner = tk.Frame(status_frame, bg='#2b2b2b')
        tts_frame_inner.pack(fill=tk.X, padx=10, pady=5)
        tk.Label(tts_frame_inner, text="TTS (语音合成):", bg='#2b2b2b', fg='white', width=15, anchor=tk.W).pack(side=tk.LEFT)
        tk.Label(tts_frame_inner, text=tts_status, bg='#2b2b2b', fg=tts_color).pack(side=tk.LEFT)
        if tts_appkey:
            tk.Label(tts_frame_inner, text=f"  ({tts_appkey[:20]}...)", bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(side=tk.LEFT, padx=5)
        
        # 配置提示
        if not asr_configured or not tts_configured:
            tip_frame = tk.Frame(voice_frame, bg='#2b2b2b')
            tip_frame.pack(fill=tk.X, padx=20, pady=10)
            
            tk.Label(tip_frame, text="如何配置语音服务:", 
                    bg='#2b2b2b', fg='#f0a030', font=("微软雅黑", 9, "bold")).pack(anchor=tk.W)
            tk.Label(tip_frame, text="1. 编辑 config/settings.py 中的 SERVICE_CONFIG", 
                    bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(anchor=tk.W, padx=10)
            tk.Label(tip_frame, text="2. 或设置环境变量:", 
                    bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(anchor=tk.W, padx=10)
            tk.Label(tip_frame, text="   ALIYUN_ACCESS_KEY_ID, ALIYUN_ACCESS_KEY_SECRET", 
                    bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(anchor=tk.W, padx=20)
            tk.Label(tip_frame, text="   ALIYUN_ASR_APP_KEY, ALIYUN_TTS_APP_KEY", 
                    bg='#2b2b2b', fg='#888888', font=("微软雅黑", 8)).pack(anchor=tk.W, padx=20)
        
        # 刷新配置按钮
        def refresh_voice_status():
            """刷新语音配置状态"""
            # 重新读取配置
            nonlocal asr_configured, tts_configured, asr_appkey, tts_appkey
            try:
                from config.settings import SERVICE_CONFIG
                aliyun_config = SERVICE_CONFIG.get('aliyun', {})
                asr_config = aliyun_config.get('asr', {})
                tts_config = aliyun_config.get('tts', {})
                
                asr_appkey = asr_config.get('appkey', '')
                tts_appkey = tts_config.get('appkey', '')
                asr_configured = bool(asr_appkey and asr_config.get('token'))
                tts_configured = bool(tts_appkey and tts_config.get('token'))
            except:
                asr_appkey = os.environ.get('ALIYUN_ASR_APP_KEY', '')
                tts_appkey = os.environ.get('ALIYUN_TTS_APP_KEY', '')
                asr_configured = bool(asr_appkey)
                tts_configured = bool(tts_appkey)
            
            # 更新显示
            asr_status = "✅ 已配置" if asr_configured else "❌ 未配置"
            asr_color = '#6b9c3e' if asr_configured else '#cc4b4b'
            tts_status = "✅ 已配置" if tts_configured else "❌ 未配置"
            tts_color = '#6b9c3e' if tts_configured else '#cc4b4b'
            
            messagebox.showinfo("刷新", f"ASR: {asr_status}\nTTS: {tts_status}")
        
        tk.Button(voice_frame, text="刷新语音配置状态", command=refresh_voice_status,
                 bg='#4a90d9', fg='white', padx=10).pack(pady=5)
        
        # ASR置信度阈值
        threshold_frame = tk.LabelFrame(voice_frame, text="识别参数", 
                                        bg='#2b2b2b', fg='white', font=("微软雅黑", 9))
        threshold_frame.pack(fill=tk.X, padx=20, pady=10)
        
        tk.Label(threshold_frame, text="ASR置信度阈值:", bg='#2b2b2b', fg='white').pack(anchor=tk.W, padx=10, pady=5)
        self.asr_threshold_var = tk.DoubleVar(value=self.current_config.get('asr_threshold', 0.7))
        threshold_scale = tk.Scale(threshold_frame, from_=0, to=1, resolution=0.05, 
                                   orient=tk.HORIZONTAL, variable=self.asr_threshold_var,
                                   bg='#2b2b2b', fg='white', length=300)
        threshold_scale.pack(fill=tk.X, padx=10, pady=5)
        
        # ========== 学习配置页 ==========
        learning_frame = tk.Frame(notebook, bg='#2b2b2b')
        notebook.add(learning_frame, text="规则学习配置")
        
        # 启用学习
        self.learning_enabled = tk.BooleanVar(value=self.current_config.get('learning_enabled', True))
        tk.Checkbutton(learning_frame, text="启用规则学习", variable=self.learning_enabled,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b',
                      font=("微软雅黑", 10, "bold")).pack(anchor=tk.W, pady=10, padx=20)
        
        # 学习配置
        learn_config_frame = tk.Frame(learning_frame, bg='#2b2b2b')
        learn_config_frame.pack(fill=tk.X, padx=20, pady=10)
        
        # 从AI学习
        self.learn_from_ai = tk.BooleanVar(value=self.current_config.get('learn_from_ai', True))
        tk.Checkbutton(learn_config_frame, text="从AI结果学习", variable=self.learn_from_ai,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b').pack(anchor=tk.W, pady=5)
        
        # 从通过用例学习
        self.learn_from_cases = tk.BooleanVar(value=self.current_config.get('learn_from_cases', True))
        tk.Checkbutton(learn_config_frame, text="从通过的用例学习", variable=self.learn_from_cases,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b').pack(anchor=tk.W, pady=5)
        
        # 最小置信度
        tk.Label(learn_config_frame, text="最小置信度:", bg='#2b2b2b', fg='white').pack(anchor=tk.W, pady=5)
        self.min_confidence_var = tk.DoubleVar(value=self.current_config.get('min_confidence', 0.8))
        min_conf_scale = tk.Scale(learn_config_frame, from_=0, to=1, resolution=0.05,
                                  orient=tk.HORIZONTAL, variable=self.min_confidence_var,
                                  bg='#2b2b2b', fg='white', length=300)
        min_conf_scale.pack(fill=tk.X, pady=5)
        
        # 需要审核
        self.require_review = tk.BooleanVar(value=self.current_config.get('require_review', True))
        tk.Checkbutton(learn_config_frame, text="新规则需要人工审核", variable=self.require_review,
                      bg='#2b2b2b', fg='white', selectcolor='#2b2b2b').pack(anchor=tk.W, pady=5)
        
        # ========== 按钮 ==========
        btn_frame = tk.Frame(dialog, bg='#2b2b2b')
        btn_frame.pack(fill=tk.X, padx=20, pady=20)
        
        def on_save():
            self.result = {
                'ai_enabled': self.ai_enabled.get(),
                'api_key': self.api_key_var.get(),
                'base_url': self.base_url_var.get(),
                'model': self.model_var.get(),
                'voice_enabled': self.voice_enabled.get(),
                'asr_threshold': self.asr_threshold_var.get(),
                'learning_enabled': self.learning_enabled.get(),
                'learn_from_ai': self.learn_from_ai.get(),
                'learn_from_cases': self.learn_from_cases.get(),
                'min_confidence': self.min_confidence_var.get(),
                'require_review': self.require_review.get()
            }
            dialog.destroy()
        
        tk.Button(btn_frame, text="保存", command=on_save,
                 bg='#6b9c3e', fg='white', padx=20, font=("微软雅黑", 10)).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="取消", command=dialog.destroy,
                 bg='#cc4b4b', fg='white', padx=20, font=("微软雅黑", 10)).pack(side=tk.LEFT, padx=10)
        
        # 测试AI连接按钮
        def test_ai_connection():
            if not self.api_key_var.get():
                messagebox.showwarning("警告", "请先输入API Key")
                return
            messagebox.showinfo("测试", f"API Key已设置: {self.api_key_var.get()[:10]}...")
        
        tk.Button(ai_frame, text="测试AI连接", command=test_ai_connection,
                 bg='#4a90d9', fg='white', padx=20).pack(pady=10)
        
        self.parent.wait_window(dialog)
        return self.result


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
        
        # AI和语音控制状态
        self.ai_enabled = False
        self.voice_enabled = False
        self.learning_enabled = True
        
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
        
        # 配置样式
        self._setup_styles()
        
        # 创建界面
        self._create_menu()
        self._create_main_layout()
        
        # 初始化框架
        self._init_framework()
        
        # 设置关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)
    
    def _load_saved_config(self) -> Dict:
        """加载保存的配置"""
        config_file = Path("config/gui_config.json")
        if config_file.exists():
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                pass
        return {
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
            'require_review': True
        }
    
    def _save_config(self):
        """保存配置"""
        config_file = Path("config/gui_config.json")
        config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
    
    def _setup_styles(self):
        """设置界面样式"""
        self.root.configure(bg=self.colors['bg'])
        
        # 配置ttk样式
        style = ttk.Style()
        style.theme_use('clam')
        
        # 自定义样式
        style.configure('Success.TButton', background=self.colors['success'])
        style.configure('Error.TButton', background=self.colors['error'])
        style.configure('Info.TButton', background=self.colors['info'])
        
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
        file_menu.add_command(label="生成示例测试用例", command=self._generate_samples)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self._on_closing)
        
        # 测试菜单
        test_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="测试", menu=test_menu)
        test_menu.add_command(label="执行所有测试", command=self._run_all_tests)
        test_menu.add_command(label="执行选中测试", command=self._run_selected_tests)
        test_menu.add_command(label="停止测试", command=self._stop_tests)
        test_menu.add_separator()
        test_menu.add_command(label="清空结果", command=self._clear_results)
        
        # 规则菜单
        rule_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="规则管理", menu=rule_menu)
        rule_menu.add_command(label="查看待审核规则", command=self._show_pending_rules)
        rule_menu.add_command(label="审核所有规则", command=self._review_all_rules)
        rule_menu.add_command(label="导出规则", command=self._export_rules)
        
        # 报告菜单
        report_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="报告", menu=report_menu)
        report_menu.add_command(label="生成测试报告", command=self._generate_report)
        report_menu.add_command(label="查看历史报告", command=self._view_reports)
        report_menu.add_command(label="导出JSON报告", command=self._export_report)
        
        # 设置菜单 - 添加AI和语音控制
        settings_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="设置", menu=settings_menu)
        settings_menu.add_command(label="AI和语音配置", command=self._show_full_config)
        settings_menu.add_separator()
        
        # AI开关
        self.ai_var = tk.BooleanVar(value=self.config.get('ai_enabled', False))
        settings_menu.add_checkbutton(label="启用AI模型", variable=self.ai_var,
                                     command=self._toggle_ai)
        
        # 语音开关
        self.voice_var = tk.BooleanVar(value=self.config.get('voice_enabled', False))
        settings_menu.add_checkbutton(label="启用语音", variable=self.voice_var,
                                     command=self._toggle_voice)
        
        # 规则学习开关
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
        # 主框架
        main_paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 左侧面板 - 测试用例列表
        left_frame = ttk.Frame(main_paned)
        main_paned.add(left_frame, weight=1)
        
        # 测试用例列表标题
        list_title = tk.Label(left_frame, text="测试用例列表", 
                              font=("微软雅黑", 12, "bold"),
                              bg=self.colors['bg'], fg=self.colors['fg'])
        list_title.pack(fill=tk.X, padx=5, pady=5)
        
        # 工具栏
        toolbar = tk.Frame(left_frame, bg=self.colors['bg'])
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Button(toolbar, text="刷新", command=self._refresh_test_list,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="全选", command=self._select_all,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        tk.Button(toolbar, text="取消全选", command=self._deselect_all,
                 bg=self.colors['info'], fg='white', padx=10).pack(side=tk.LEFT, padx=2)
        
        # 搜索框
        search_frame = tk.Frame(left_frame, bg=self.colors['bg'])
        search_frame.pack(fill=tk.X, padx=5, pady=5)
        tk.Label(search_frame, text="搜索:", bg=self.colors['bg'], fg=self.colors['fg']).pack(side=tk.LEFT)
        self.search_var = tk.StringVar()
        self.search_var.trace('w', lambda *args: self._filter_test_list())
        search_entry = tk.Entry(search_frame, textvariable=self.search_var, bg='#3c3c3c', fg='white')
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        
        # 测试用例树形列表
        tree_frame = tk.Frame(left_frame, bg=self.colors['bg'])
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 创建滚动条
        tree_scroll_y = tk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        tree_scroll_x = tk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)
        
        self.test_tree = ttk.Treeview(tree_frame, 
                                      columns=('name', 'status', 'duration'),
                                      show='tree headings',
                                      yscrollcommand=tree_scroll_y.set,
                                      xscrollcommand=tree_scroll_x.set)
        
        tree_scroll_y.config(command=self.test_tree.yview)
        tree_scroll_x.config(command=self.test_tree.xview)
        
        # 设置列
        self.test_tree.heading('#0', text='文件')
        self.test_tree.heading('name', text='用例名称')
        self.test_tree.heading('status', text='状态')
        self.test_tree.heading('duration', text='耗时(s)')
        
        self.test_tree.column('#0', width=200)
        self.test_tree.column('name', width=250)
        self.test_tree.column('status', width=80)
        self.test_tree.column('duration', width=80)
        
        # 布局
        tree_scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        tree_scroll_x.pack(side=tk.BOTTOM, fill=tk.X)
        self.test_tree.pack(fill=tk.BOTH, expand=True)
        
        # 右侧面板
        right_paned = ttk.PanedWindow(main_paned, orient=tk.VERTICAL)
        main_paned.add(right_paned, weight=2)
        
        # 执行控制面板
        control_frame = tk.Frame(right_paned, bg=self.colors['bg'], height=120)
        right_paned.add(control_frame, weight=0)
        
        self._create_control_panel(control_frame)
        
        # 日志显示面板（使用Notebook整合普通日志和语音日志）
        log_notebook = ttk.Notebook(right_paned)
        right_paned.add(log_notebook, weight=1)
        
        # 普通日志标签页
        normal_log_frame = tk.Frame(log_notebook, bg=self.colors['bg'])
        log_notebook.add(normal_log_frame, text="执行日志")
        
        self.log_text = scrolledtext.ScrolledText(normal_log_frame, wrap=tk.WORD,
                                                   bg='#1e1e1e', fg='#d4d4d4',
                                                   font=("Consolas", 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        # 配置日志标签
        self.log_text.tag_config('INFO', foreground='#4a90d9')
        self.log_text.tag_config('SUCCESS', foreground='#6b9c3e')
        self.log_text.tag_config('ERROR', foreground='#cc4b4b')
        self.log_text.tag_config('WARNING', foreground='#f0a030')
        
        # 清空日志按钮
        log_btn_frame = tk.Frame(normal_log_frame, bg=self.colors['bg'])
        log_btn_frame.pack(fill=tk.X, pady=5)
        tk.Button(log_btn_frame, text="清空日志", command=self._clear_log,
                 bg=self.colors['info'], fg='white').pack(side=tk.RIGHT, padx=5)
        
        # 增强版语音日志标签页
        self.voice_log_panel = VoiceLogPanel(log_notebook)
        log_notebook.add(self.voice_log_panel.parent, text="语音日志")
        
        # 结果详情面板
        detail_frame = tk.Frame(right_paned, bg=self.colors['bg'])
        right_paned.add(detail_frame, weight=1)
        
        self._create_detail_panel(detail_frame)
        
        # 状态栏
        self.status_bar = tk.Label(self.root, text="就绪", 
                                   bd=1, relief=tk.SUNKEN, anchor=tk.W,
                                   bg='#3c3c3c', fg=self.colors['fg'])
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)
    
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
        
        # 状态显示栏 - 显示AI和语音状态
        status_frame = tk.Frame(parent, bg=self.colors['bg'])
        status_frame.pack(fill=tk.X, padx=10, pady=5)
        
        self.ai_status_label = tk.Label(status_frame, text="🤖 AI: 禁用", 
                                        bg=self.colors['bg'], fg=self.colors['error'],
                                        font=("微软雅黑", 9))
        self.ai_status_label.pack(side=tk.LEFT, padx=10)
        
        self.voice_status_label = tk.Label(status_frame, text="🎤 语音: 禁用",
                                           bg=self.colors['bg'], fg=self.colors['error'],
                                           font=("微软雅黑", 9))
        self.voice_status_label.pack(side=tk.LEFT, padx=10)
        
        self.learning_status_label = tk.Label(status_frame, text="📚 学习: 禁用",
                                              bg=self.colors['bg'], fg=self.colors['error'],
                                              font=("微软雅黑", 9))
        self.learning_status_label.pack(side=tk.LEFT, padx=10)
        
        # 阿里云配置状态
        aliyun_status = "✅ 阿里云: 已配置" if ALIYUN_CONFIGURED else "❌ 阿里云: 未配置"
        aliyun_color = self.colors['success'] if ALIYUN_CONFIGURED else self.colors['error']
        self.aliyun_status_label = tk.Label(status_frame, text=aliyun_status,
                                            bg=self.colors['bg'], fg=aliyun_color,
                                            font=("微软雅黑", 9))
        self.aliyun_status_label.pack(side=tk.LEFT, padx=10)
        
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
    
    def _create_detail_panel(self, parent):
        """创建详情面板"""
        # 详情标签页
        notebook = ttk.Notebook(parent)
        notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # 测试结果详情
        result_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(result_frame, text="测试结果详情")
        
        self.result_text = scrolledtext.ScrolledText(result_frame, wrap=tk.WORD,
                                                      bg='#1e1e1e', fg='#d4d4d4',
                                                      font=("Consolas", 9))
        self.result_text.pack(fill=tk.BOTH, expand=True)
        
        # 统计信息
        stats_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(stats_frame, text="统计信息")
        
        self.stats_text = scrolledtext.ScrolledText(stats_frame, wrap=tk.WORD,
                                                     bg='#1e1e1e', fg='#d4d4d4',
                                                     font=("Consolas", 9))
        self.stats_text.pack(fill=tk.BOTH, expand=True)
        
        # 规则审核
        review_frame = tk.Frame(notebook, bg=self.colors['bg'])
        notebook.add(review_frame, text="规则审核")
        
        self.review_text = scrolledtext.ScrolledText(review_frame, wrap=tk.WORD,
                                                      bg='#1e1e1e', fg='#d4d4d4',
                                                      font=("Consolas", 9))
        self.review_text.pack(fill=tk.BOTH, expand=True)
        
        review_btn_frame = tk.Frame(review_frame, bg=self.colors['bg'])
        review_btn_frame.pack(fill=tk.X, pady=5)
        tk.Button(review_btn_frame, text="刷新待审核规则", command=self._refresh_pending_rules,
                 bg=self.colors['info'], fg='white').pack(side=tk.LEFT, padx=5)
        tk.Button(review_btn_frame, text="审核所有规则", command=self._review_all_rules,
                 bg=self.colors['success'], fg='white').pack(side=tk.LEFT, padx=5)
    
    def _init_framework(self):
        """初始化测试框架"""
        def on_init_complete(result):
            if result:
                self.log("测试框架初始化完成", "SUCCESS")
                self._update_status_display()
                self.status_bar.config(text="就绪 - 测试框架已初始化")
            else:
                self.log("测试框架初始化失败", "ERROR")
                self.status_bar.config(text="错误 - 测试框架初始化失败")
        
        async def init():
            self.framework = CompleteTestFramework()
            await self.framework.initialize(
                enable_voice=self.config.get('voice_enabled', False),
                enable_ai=self.config.get('ai_enabled', False)
            )
            if self.framework and self.framework.executor:
                self.framework.executor.configure(
                    enable_learning=self.config.get('learning_enabled', True),
                    asr_confidence_threshold=self.config.get('asr_threshold', 0.7)
                )
                
                # 注册语音回调函数，用于实时显示语音日志
                self._register_voice_callbacks()
            return True
        
        self.async_helper.run_coro(init(), on_init_complete)
    
    def _register_voice_callbacks(self):
        """注册语音回调函数，实现实时语音日志显示"""
        if not self.framework or not self.framework.executor:
            return
        
        # 注册ASR回调
        async def on_asr_result(result):
            text = result.get('text', '')
            confidence = result.get('confidence', 0)
            duration = result.get('duration', None)
            self.voice_log_panel.log_asr(text, confidence, duration)
        
        # 注册TTS回调
        async def on_tts_result(result):
            text = result.get('text', '')
            voice = result.get('voice', None)
            duration = result.get('duration', None)
            self.voice_log_panel.log_tts(text, voice, duration)
        
        # 注册语音命令回调
        async def on_voice_command(command, mapping, result):
            self.voice_log_panel.log_voice_command(command, mapping, result)
        
        # 注册语音输入开始回调
        async def on_voice_input_start(duration):
            self.voice_log_panel.log_voice_input_start(duration)
        
        # 注册语音输入结束回调
        async def on_voice_input_end():
            self.voice_log_panel.log_voice_input_end()
        
        # 注册到执行器
        if hasattr(self.framework.executor, 'register_hook'):
            self.framework.executor.register_hook('on_asr_result', on_asr_result)
            self.framework.executor.register_hook('on_tts_result', on_tts_result)
            self.framework.executor.register_hook('on_voice_command', on_voice_command)
            self.framework.executor.register_hook('on_voice_input_start', on_voice_input_start)
            self.framework.executor.register_hook('on_voice_input_end', on_voice_input_end)
    
    def _reinit_framework(self):
        """重新初始化框架（配置更改后）"""
        def on_reinit_complete(result):
            if result:
                self.log("框架已重新初始化", "SUCCESS")
                self._update_status_display()
                
                # 显示当前配置状态
                voice_status = "已启用" if self.config.get('voice_enabled', False) else "禁用"
                ai_status = "已启用" if self.config.get('ai_enabled', False) else "禁用"
                self.log(f"当前配置 - AI: {ai_status}, 语音: {voice_status}", "INFO")
                
                # 检查阿里云配置
                if self.config.get('voice_enabled', False) and not ALIYUN_CONFIGURED:
                    self.log("警告: 阿里云语音服务未配置，请编辑 config/settings.py 或设置环境变量", "WARNING")
                    self.voice_log_panel.log_voice_warning("阿里云语音服务未配置，语音功能将使用模拟模式")
            else:
                self.log("框架重新初始化失败", "ERROR")
        
        async def reinit():
            if self.framework:
                await self.framework.shutdown()
            
            self.framework = CompleteTestFramework()
            await self.framework.initialize(
                enable_voice=self.config.get('voice_enabled', False),
                enable_ai=self.config.get('ai_enabled', False)
            )
            if self.framework and self.framework.executor:
                self.framework.executor.configure(
                    enable_learning=self.config.get('learning_enabled', True),
                    asr_confidence_threshold=self.config.get('asr_threshold', 0.7)
                )
                self._register_voice_callbacks()
            return True
        
        self.async_helper.run_coro(reinit(), on_reinit_complete)
    
    def _update_status_display(self):
        """更新状态显示"""
        # AI状态
        if self.config.get('ai_enabled', False):
            self.ai_status_label.config(text="🤖 AI: 已启用", fg=self.colors['success'])
        else:
            self.ai_status_label.config(text="🤖 AI: 禁用", fg=self.colors['error'])
        
        # 语音状态
        if self.config.get('voice_enabled', False):
            self.voice_status_label.config(text="🎤 语音: 已启用", fg=self.colors['success'])
        else:
            self.voice_status_label.config(text="🎤 语音: 禁用", fg=self.colors['error'])
        
        # 学习状态
        if self.config.get('learning_enabled', False):
            self.learning_status_label.config(text="📚 学习: 已启用", fg=self.colors['success'])
        else:
            self.learning_status_label.config(text="📚 学习: 禁用", fg=self.colors['error'])
        
        # 阿里云状态
        if ALIYUN_CONFIGURED:
            self.aliyun_status_label.config(text="✅ 阿里云: 已配置", fg=self.colors['success'])
        else:
            self.aliyun_status_label.config(text="❌ 阿里云: 未配置", fg=self.colors['error'])
    
    def _toggle_ai(self):
        """切换AI功能"""
        self.config['ai_enabled'] = self.ai_var.get()
        self._save_config()
        
        if self.config['ai_enabled']:
            self.log("正在启用AI模型...", "INFO")
        else:
            self.log("正在禁用AI模型...", "INFO")
        
        self._reinit_framework()
    
    def _toggle_voice(self):
        """切换语音功能"""
        self.config['voice_enabled'] = self.voice_var.get()
        self._save_config()
        
        if self.config['voice_enabled']:
            self.log("正在启用语音功能...", "INFO")
            self.voice_log_panel.log_voice_info("语音功能已启用")
            if not ALIYUN_CONFIGURED:
                self.log("警告: 阿里云语音服务未配置，语音功能将使用模拟模式", "WARNING")
                self.voice_log_panel.log_voice_warning("阿里云语音服务未配置，将使用模拟模式")
                messagebox.showwarning("配置不完整", 
                    "阿里云语音服务未配置，语音功能将使用模拟模式。\n"
                    "请编辑 config/settings.py 或设置环境变量:\n"
                    "  ALIYUN_ACCESS_KEY_ID\n"
                    "  ALIYUN_ACCESS_KEY_SECRET\n"
                    "  ALIYUN_ASR_APP_KEY\n"
                    "  ALIYUN_TTS_APP_KEY")
        else:
            self.log("正在禁用语音功能...", "INFO")
            self.voice_log_panel.log_voice_info("语音功能已禁用")
        
        self._reinit_framework()
    
    def _toggle_learning(self):
        """切换学习功能"""
        self.config['learning_enabled'] = self.learning_var.get()
        self._save_config()
        
        if self.framework and self.framework.executor:
            self.framework.executor.configure(enable_learning=self.config['learning_enabled'])
        
        self.log(f"规则学习已{'启用' if self.config['learning_enabled'] else '禁用'}", "INFO")
        self._update_status_display()
    
    def _show_full_config(self):
        """显示完整配置对话框"""
        dialog = ConfigDialog(self.root, self.config)
        result = dialog.show()
        
        if result:
            # 更新配置
            old_voice = self.config.get('voice_enabled', False)
            old_ai = self.config.get('ai_enabled', False)
            
            self.config.update(result)
            self._save_config()
            
            # 更新菜单中的变量
            self.ai_var.set(self.config.get('ai_enabled', False))
            self.voice_var.set(self.config.get('voice_enabled', False))
            self.learning_var.set(self.config.get('learning_enabled', True))
            
            # 检查是否需要重新初始化
            need_reinit = (old_voice != self.config.get('voice_enabled', False) or
                          old_ai != self.config.get('ai_enabled', False))
            
            if need_reinit:
                self._reinit_framework()
            else:
                # 仅更新学习配置和阈值
                if self.framework and self.framework.executor:
                    self.framework.executor.configure(
                        enable_learning=self.config.get('learning_enabled', True),
                        asr_confidence_threshold=self.config.get('asr_threshold', 0.7)
                    )
            
            self._update_status_display()
            self.log("配置已保存", "SUCCESS")
            self.voice_log_panel.log_voice_info("配置已更新")
    
    def log(self, message, level="INFO"):
        """添加日志"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_line = f"[{timestamp}] [{level}] {message}\n"
        
        # 添加到日志文本框
        self.log_text.insert(tk.END, log_line, level)
        self.log_text.see(tk.END)
        
        # 如果是语音相关日志，也添加到语音日志面板
        if any(keyword in message for keyword in ["语音", "ASR", "TTS", "🎤", "🔊", "识别", "播报"]):
            if "识别" in message:
                # 尝试解析ASR结果
                import re
                match = re.search(r"'([^']+)'", message)
                if match:
                    text = match.group(1)
                    self.voice_log_panel.log_asr(text)
            elif "播报" in message:
                match = re.search(r"'([^']+)'", message)
                if match:
                    text = match.group(1)
                    self.voice_log_panel.log_tts(text)
        
        # 刷新界面
        self.root.update_idletasks()
    
    def _refresh_test_list(self):
        """刷新测试用例列表"""
        # 清空现有列表
        for item in self.test_tree.get_children():
            self.test_tree.delete(item)
        
        test_dir = self.test_dir_var.get()
        if not os.path.exists(test_dir):
            self.log(f"测试目录不存在: {test_dir}", "WARNING")
            return
        
        # 查找所有JSON文件
        test_files = []
        for root, dirs, files in os.walk(test_dir):
            for file in files:
                if file.endswith('.json'):
                    rel_path = os.path.relpath(os.path.join(root, file), test_dir)
                    test_files.append((rel_path, os.path.join(root, file)))
        
        self.current_test_files = test_files
        
        # 添加到树形列表
        for rel_path, full_path in test_files:
            # 解析路径创建树形结构
            parts = rel_path.split(os.sep)
            parent = ""
            
            for i, part in enumerate(parts[:-1]):
                item_id = f"dir_{'_'.join(parts[:i+1])}"
                if not self.test_tree.exists(item_id):
                    self.test_tree.insert("", "end", item_id, text=part, open=True)
                parent = item_id
            
            # 添加文件节点
            file_id = f"file_{rel_path.replace(os.sep, '_')}"
            self.test_tree.insert(parent, "end", file_id, text=parts[-1], 
                                 values=(self._get_case_name(full_path), "待执行", ""))
        
        self.log(f"刷新测试列表完成，共 {len(test_files)} 个测试用例", "INFO")
        self.status_bar.config(text=f"找到 {len(test_files)} 个测试用例")
    
    def _get_case_name(self, file_path):
        """获取用例名称"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('name', data.get('case_id', Path(file_path).stem))
        except:
            return Path(file_path).stem
    
    def _filter_test_list(self):
        """过滤测试列表"""
        search_text = self.search_var.get().lower()
        
        for item in self.test_tree.get_children():
            # 简单过滤：隐藏不匹配的项
            text = self.test_tree.item(item, 'text').lower()
            if search_text in text:
                # 重新附加到父节点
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
    
    def _run_all_tests(self):
        """执行所有测试"""
        if self.is_running:
            messagebox.showwarning("提示", "测试正在执行中，请稍后")
            return
        
        if not self.framework:
            messagebox.showerror("错误", "测试框架未初始化")
            return
        
        test_dir = self.test_dir_var.get()
        if not os.path.exists(test_dir):
            messagebox.showerror("错误", f"测试目录不存在: {test_dir}")
            return
        
        self.is_running = True
        self.run_all_btn.config(state=tk.DISABLED)
        self.run_selected_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)
        
        self.log("=" * 60, "INFO")
        self.log("开始执行所有测试用例", "INFO")
        self.log(f"AI状态: {'已启用' if self.config.get('ai_enabled') else '禁用'}", "INFO")
        self.log(f"语音状态: {'已启用' if self.config.get('voice_enabled') else '禁用'}", "INFO")
        self.log(f"阿里云配置: {'已配置' if ALIYUN_CONFIGURED else '未配置'}", "INFO")
        self.log("=" * 60, "INFO")
        
        self.voice_log_panel.log_voice_info("=" * 50)
        self.voice_log_panel.log_voice_info("开始执行测试套件")
        self.voice_log_panel.log_voice_info("=" * 50)
        
        def on_complete(results):
            self.is_running = False
            self.run_all_btn.config(state=tk.NORMAL)
            self.run_selected_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.progress_var.set(0)
            
            if results:
                passed = sum(1 for r in results if r and r.is_success())
                failed = len(results) - passed
                self.log(f"测试执行完成: 通过={passed}, 失败={failed}", "SUCCESS")
                self.status_bar.config(text=f"测试完成 - 通过:{passed} 失败:{failed}")
                
                self.voice_log_panel.log_voice_info(f"测试执行完成: 通过={passed}, 失败={failed}")
                
                # 显示详细结果
                self.result_text.delete(1.0, tk.END)
                for i, (result, (rel_path, _)) in enumerate(zip(results, self.current_test_files[:len(results)])):
                    if result:
                        status = "✅ 通过" if result.is_success() else "❌ 失败"
                        self.result_text.insert(tk.END, f"{status} - {rel_path}\n")
                        self.result_text.insert(tk.END, f"   耗时: {result.duration:.2f}s\n")
                        self.result_text.insert(tk.END, f"   步骤: {result.success_steps}/{result.total_steps}\n")
                        if hasattr(result, 'voice_stats') and result.voice_stats:
                            self.result_text.insert(tk.END, f"   语音: {result.voice_stats.get('total', 0)}步骤, "
                                                       f"{result.voice_stats.get('success', 0)}成功\n")
                        if result.errors:
                            for error in result.errors:
                                self.result_text.insert(tk.END, f"   错误: {error.get('message', '未知')}\n")
                        self.result_text.insert(tk.END, "\n")
            else:
                self.log("没有有效的测试结果", "WARNING")
            
            self._refresh_test_list()
        
        async def run():
            results = await self.framework.run_test_directory(test_dir, max_concurrent=3)
            
            # 更新树形列表状态
            for i, (rel_path, _) in enumerate(self.current_test_files):
                if i < len(results) and results[i]:
                    status = "通过" if results[i].is_success() else "失败"
                    duration = f"{results[i].duration:.2f}"
                    for item in self.test_tree.get_children():
                        if self.test_tree.item(item, 'text') == Path(rel_path).name:
                            self.test_tree.set(item, 'status', status)
                            self.test_tree.set(item, 'duration', duration)
                            break
            
            # 显示统计信息
            if self.framework.test_results:
                stats = self.framework.generate_report()
                self.stats_text.delete(1.0, tk.END)
                
                summary = stats.get('summary', {})
                voice = stats.get('voice_summary', {})
                executor_stats = stats.get('executor_stats', {})
                
                stats_info = f"""
========== 测试统计 ==========

总用例数: {summary.get('total_cases', 0)}
通过: {summary.get('passed', 0)}
失败: {summary.get('failed', 0)}
通过率: {summary.get('pass_rate', 0):.1%}
总耗时: {summary.get('total_duration', 0):.2f}s

========== 语音统计 ==========

语音步骤总数: {voice.get('total_steps', 0)}
语音成功: {voice.get('success', 0)}
语音成功率: {voice.get('success_rate', 0):.1%}

========== 执行器统计 ==========

总用例数: {executor_stats.get('total_cases', 0)}
成功率: {executor_stats.get('success_rate', 0):.1%}
语音步骤: {executor_stats.get('voice_steps', 0)}
语音成功率: {executor_stats.get('voice_success_rate', 0):.1%}
ASR平均置信度: {executor_stats.get('asr_avg_confidence', 0):.2f}

========== 配置状态 ==========

AI模型: {'已启用' if self.config.get('ai_enabled') else '禁用'}
语音功能: {'已启用' if self.config.get('voice_enabled') else '禁用'}
规则学习: {'已启用' if self.config.get('learning_enabled') else '禁用'}
阿里云服务: {'已配置' if ALIYUN_CONFIGURED else '未配置'}
                """
                self.stats_text.insert(tk.END, stats_info)
                
                # 语音统计日志
                self.voice_log_panel.log_voice_info(f"语音步骤总数: {voice.get('total_steps', 0)}")
                self.voice_log_panel.log_voice_info(f"语音成功率: {voice.get('success_rate', 0):.1%}")
            
            return results
        
        self.async_helper.run_coro(run(), on_complete)
        
        # 模拟进度更新
        self._update_progress()
    
    def _update_progress(self):
        """更新进度"""
        if not self.is_running:
            return
        
        # 简单模拟进度
        current = self.progress_var.get()
        if current < 95:
            self.progress_var.set(current + 5)
            self.progress_label.config(text=f"{int(current)}%")
            self.root.after(500, self._update_progress)
        else:
            self.progress_var.set(100)
            self.progress_label.config(text="100%")
    
    def _run_selected_tests(self):
        """执行选中的测试"""
        selected = self.test_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选择要执行的测试用例")
            return
        
        if not self.framework:
            messagebox.showerror("错误", "测试框架未初始化")
            return
        
        # 获取选中的文件
        selected_files = []
        for item in selected:
            # 获取文件路径
            file_text = self.test_tree.item(item, 'text')
            for rel_path, full_path in self.current_test_files:
                if Path(rel_path).name == file_text:
                    selected_files.append(full_path)
                    break
        
        if not selected_files:
            messagebox.showwarning("提示", "未找到选中的测试文件")
            return
        
        self.log(f"开始执行 {len(selected_files)} 个选中的测试用例", "INFO")
        self.voice_log_panel.log_voice_info(f"开始执行 {len(selected_files)} 个选中的测试用例")
        
        def on_complete(results):
            self.log(f"选中测试执行完成", "SUCCESS")
            self.voice_log_panel.log_voice_info("选中测试执行完成")
            self._refresh_test_list()
        
        async def run():
            results = []
            for file_path in selected_files:
                result = await self.framework.run_single_file(file_path)
                results.append(result)
            return results
        
        self.async_helper.run_coro(run(), on_complete)
    
    def _stop_tests(self):
        """停止测试"""
        self.is_running = False
        self.log("正在停止测试...", "WARNING")
        self.voice_log_panel.log_voice_warning("正在停止测试...")
        self.status_bar.config(text="正在停止测试...")
        
        # 停止框架
        if self.framework and self.framework.executor:
            for exec_id in list(self.framework.executor.active_executions.keys()):
                self.framework.executor.stop_execution(exec_id)
    
    def _clear_results(self):
        """清空结果"""
        self.result_text.delete(1.0, tk.END)
        self.stats_text.delete(1.0, tk.END)
        self._refresh_test_list()
        self.log("测试结果已清空", "INFO")
    
    def _clear_log(self):
        """清空日志"""
        self.log_text.delete(1.0, tk.END)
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
            # 设置目录为文件所在目录
            self.test_dir_var.set(os.path.dirname(file_path))
            self._refresh_test_list()
            
            # 自动执行
            if messagebox.askyesno("确认", "是否立即执行此测试用例？"):
                if self.framework:
                    self.async_helper.run_coro(
                        self.framework.run_single_file(file_path),
                        lambda r: self.log(f"测试完成: {'通过' if r and r.is_success() else '失败'}", 
                                          "SUCCESS" if r and r.is_success() else "ERROR")
                    )
    
    def _generate_samples(self):
        """生成示例测试用例"""
        if messagebox.askyesno("确认", "将在当前目录创建示例测试用例，是否继续？"):
            create_sample_test_cases("test_cases")
            self.log("示例测试用例已创建到 test_cases/ 目录", "SUCCESS")
            self._refresh_test_list()
    
    def _show_pending_rules(self):
        """显示待审核规则"""
        if not self.framework:
            self.review_text.delete(1.0, tk.END)
            self.review_text.insert(tk.END, "测试框架未初始化", "ERROR")
            return
        
        async def get_rules():
            if self.framework and self.framework.pending_rules:
                return self.framework.pending_rules
            return []
        
        def on_rules(rules):
            self.review_text.delete(1.0, tk.END)
            if rules:
                self.review_text.insert(tk.END, f"待审核规则 ({len(rules)} 条):\n\n", "INFO")
                for i, rule in enumerate(rules):
                    self.review_text.insert(tk.END, f"{i+1}. 关键词: {rule.keyword}\n", "WARNING")
                    self.review_text.insert(tk.END, f"   命令: {rule.command}\n")
                    self.review_text.insert(tk.END, f"   类型: {rule.execute_type}\n")
                    self.review_text.insert(tk.END, f"   置信度: {getattr(rule, 'confidence', 1.0):.2%}\n\n")
            else:
                self.review_text.insert(tk.END, "暂无待审核规则", "INFO")
        
        self.async_helper.run_coro(get_rules(), on_rules)
    
    def _refresh_pending_rules(self):
        """刷新待审核规则"""
        self._show_pending_rules()
    
    def _review_all_rules(self):
        """审核所有规则"""
        if not self.framework or not self.framework.pending_rules:
            messagebox.showinfo("提示", "没有待审核的规则")
            return
        
        if messagebox.askyesno("确认", f"将自动审核 {len(self.framework.pending_rules)} 条规则，是否继续？"):
            def on_complete(result):
                self.log(f"规则审核完成", "SUCCESS")
                self._show_pending_rules()
            
            self.async_helper.run_coro(
                self.framework.review_pending_rules(auto_approve=True),
                on_complete
            )
    
    def _export_rules(self):
        """导出规则"""
        if not self.framework or not self.framework.controller:
            messagebox.showwarning("提示", "规则引擎未初始化")
            return
        
        file_path = filedialog.asksaveasfilename(
            title="导出规则",
            defaultextension=".json",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")]
        )
        if file_path:
            try:
                if hasattr(self.framework.controller, 'rule_engine') and self.framework.controller.rule_engine:
                    rules = self.framework.controller.rule_engine.get_all_rules()
                    with open(file_path, 'w', encoding='utf-8') as f:
                        json.dump([r.to_dict() for r in rules], f, ensure_ascii=False, indent=2)
                    self.log(f"规则已导出到: {file_path}", "SUCCESS")
                else:
                    self.log("规则引擎不可用", "WARNING")
            except Exception as e:
                self.log(f"导出规则失败: {e}", "ERROR")
    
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
            
            # 显示统计信息
            self.stats_text.delete(1.0, tk.END)
            self.stats_text.insert(tk.END, json.dumps(report, indent=2, ensure_ascii=False))
    
    def _view_reports(self):
        """查看历史报告"""
        reports_dir = Path("reports")
        if not reports_dir.exists():
            messagebox.showinfo("提示", "没有历史报告")
            return
        
        # 打开文件管理器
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

3. 启用/禁用功能
   - 在【设置】菜单中可以直接勾选启用AI、语音或规则学习
   - 状态栏会显示当前功能状态和阿里云配置状态

4. 测试用例管理
   - 点击"刷新"加载测试目录下的所有JSON文件
   - 支持目录结构，自动识别子目录
   - 支持搜索过滤测试用例

5. 执行测试
   - "执行所有测试": 运行目录下所有测试用例
   - "执行选中测试": 仅运行选中的测试用例
   - 支持并发执行，提高测试效率

6. 语音日志
   - "语音日志"标签页专门显示语音相关的日志
   - 支持ASR识别结果（带置信度显示）
   - 支持TTS播报记录
   - 支持语音命令和对话轮次记录
   - 可筛选显示ASR、TTS或命令日志
   - 语音波形可视化（可选）

7. 测试用例格式
   - 使用JSON格式编写测试用例
   - 支持语音输入、语音输出、语音命令等类型
   - 可通过"生成示例"创建模板

8. 规则学习
   - 测试通过后自动学习规则（需启用学习功能）
   - 新规则需要人工审核
   - 可在"规则审核"标签页查看和管理

9. 报告生成
   - 支持导出JSON格式报告
   - 包含详细的测试统计和结果

更多信息请查看项目文档。
        """
        messagebox.showinfo("帮助", help_text)
    
    def _show_about(self):
        """显示关于"""
        about_text = """
语音测试框架 v1.1

智能测试执行平台

功能特性:
- 统一测试执行器
- 语音识别与合成 (阿里云)
- AI辅助决策 (DeepSeek)
- 规则自动学习
- 图形化操作界面
- 增强版语音日志显示
- 语音波形可视化

配置方式:
- 阿里云: config/settings.py 或环境变量
- DeepSeek: GUI配置或环境变量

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
        self._update_status_display()
        self.root.mainloop()


def main():
    """主函数"""
    app = TestGUI()
    app.run()


if __name__ == "__main__":
    main()