# core/context_manager.py
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import json
import copy
from core.model.models import ExecutionContext

class ContextManager:
    """上下文管理 - 维护执行状态"""
    
    def __init__(self):
        self.contexts = {}           # 所有上下文
        self.current_context_id = None
        self.global_context = {
            'system_start_time': datetime.now(),
            'environment': {},
            'statistics': {
                'total_cases': 0,
                'success_cases': 0,
                'failed_cases': 0
            }
        }
        self.snapshots = {}           # 快照存储
        self.hooks = {}                # 钩子函数
    
    def create_context(self, case_id: str, initial_data: Dict = None) -> str:
        """创建新上下文"""
        
        context = ExecutionContext(
            case_id=case_id,
            status='pending',
            current_step=0,
            start_time=datetime.now(),
            variables=initial_data or {},
            environment=self.global_context['environment'].copy()
        )
        
        context_id = context.execution_id
        self.contexts[context_id] = context
        self.current_context_id = context_id
        
        # 更新全局统计
        self.global_context['statistics']['total_cases'] += 1
        
        # 触发钩子
        self._trigger_hook('on_context_created', context_id, context)
        
        return context_id
    
    def get_context(self, context_id: str = None) -> Optional[Dict]:
        """获取上下文"""
        if context_id is None:
            context_id = self.current_context_id
        
        if context_id and context_id in self.contexts:
            context = self.contexts[context_id]
            return self._context_to_dict(context)
        
        return None
    
    def update_context(self, context_id: str, updates: Dict) -> bool:
        """更新上下文"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        
        # 更新各个字段
        for key, value in updates.items():
            if hasattr(context, key):
                setattr(context, key, value)
            elif key in context.variables:
                context.variables[key] = value
            elif key == 'device_state':
                context.device_state.update(value)
            elif key == 'vehicle_data':
                context.vehicle_data.update(value)
        
        # 触发钩子
        self._trigger_hook('on_context_updated', context_id, updates)
        
        return True
    
    def append_step_result(self, context_id: str, step_result: Dict) -> bool:
        """添加步骤结果"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        context.step_results.append(step_result)
        context.current_step += 1
        
        return True
    
    def add_error(self, context_id: str, error: Dict) -> bool:
        """添加错误信息"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        context.errors.append({
            **error,
            'timestamp': datetime.now(),
            'step': context.current_step
        })
        context.status = 'failed'
        
        # 更新全局统计
        self.global_context['statistics']['failed_cases'] += 1
        
        return True
    
    def set_status(self, context_id: str, status: str) -> bool:
        """设置状态"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        context.status = status
        
        if status == 'completed':
            context.end_time = datetime.now()
            self.global_context['statistics']['success_cases'] += 1
        elif status in ['failed', 'timeout']:
            context.end_time = datetime.now()
        
        return True
    
    def get_variable(self, context_id: str, var_name: str, default=None):
        """获取变量值"""
        if context_id not in self.contexts:
            return default
        
        context = self.contexts[context_id]
        return context.variables.get(var_name, default)
    
    def set_variable(self, context_id: str, var_name: str, value: Any) -> bool:
        """设置变量值"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        context.variables[var_name] = value
        return True
    
    def clear_context(self, context_id: str) -> bool:
        """清理上下文"""
        if context_id not in self.contexts:
            return False
        
        # 创建最终快照
        self.create_snapshot(context_id)
        
        # 触发钩子
        self._trigger_hook('on_context_cleared', context_id, self.contexts[context_id])
        
        # 删除上下文
        del self.contexts[context_id]
        
        if self.current_context_id == context_id:
            self.current_context_id = None
        
        return True
    
    def create_snapshot(self, context_id: str) -> Optional[str]:
        """创建快照"""
        if context_id not in self.contexts:
            return None
        
        snapshot_id = f"{context_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # 深拷贝上下文
        context = self.contexts[context_id]
        self.snapshots[snapshot_id] = {
            'context_id': context_id,
            'timestamp': datetime.now(),
            'data': self._context_to_dict(context)
        }
        
        return snapshot_id
    
    def restore_snapshot(self, snapshot_id: str) -> bool:
        """恢复快照"""
        if snapshot_id not in self.snapshots:
            return False
        
        snapshot = self.snapshots[snapshot_id]
        context_id = snapshot['context_id']
        
        # 恢复上下文
        if context_id in self.contexts:
            self.contexts[context_id] = self._dict_to_context(snapshot['data'])
        else:
            # 创建新上下文
            self.contexts[context_id] = self._dict_to_context(snapshot['data'])
        
        self.current_context_id = context_id
        return True
    
    def register_hook(self, hook_name: str, hook_func: callable) -> None:
        """注册钩子"""
        if hook_name not in self.hooks:
            self.hooks[hook_name] = []
        self.hooks[hook_name].append(hook_func)
    
    def _trigger_hook(self, hook_name: str, *args, **kwargs) -> None:
        """触发钩子"""
        if hook_name in self.hooks:
            for hook in self.hooks[hook_name]:
                try:
                    hook(*args, **kwargs)
                except Exception as e:
                    print(f"钩子执行失败: {e}")
    
    def get_execution_history(self, context_id: str = None) -> List[Dict]:
        """获取执行历史"""
        if context_id:
            context = self.get_context(context_id)
            if context:
                return context.get('step_results', [])
            return []
        
        # 返回所有历史
        history = []
        for ctx_id, ctx in self.contexts.items():
            history.extend(ctx.step_results)
        return history
    
    def get_statistics(self) -> Dict:
        """获取统计信息"""
        stats = self.global_context['statistics'].copy()
        
        # 计算成功率
        if stats['total_cases'] > 0:
            stats['success_rate'] = stats['success_cases'] / stats['total_cases']
        else:
            stats['success_rate'] = 0
        
        # 活跃上下文数
        stats['active_contexts'] = len(self.contexts)
        
        return stats
    
    def _context_to_dict(self, context) -> Dict:
        """将Context对象转换为字典"""
        return {
            'case_id': context.case_id,
            'execution_id': context.execution_id,
            'status': context.status.value if hasattr(context.status, 'value') else context.status,
            'current_step': context.current_step,
            'start_time': context.start_time.isoformat() if context.start_time else None,
            'end_time': context.end_time.isoformat() if context.end_time else None,
            'device_state': context.device_state,
            'vehicle_data': context.vehicle_data,
            'step_results': context.step_results,
            'errors': context.errors,
            'variables': context.variables,
            'environment': context.environment
        }
    
    def _dict_to_context(self, data: Dict):
        """将字典转换为Context对象"""
        
        context = ExecutionContext(
            case_id=data['case_id'],
            execution_id=data['execution_id'],
            status=data['status'],
            current_step=data['current_step'],
            device_state=data['device_state'],
            vehicle_data=data['vehicle_data'],
            variables=data['variables'],
            environment=data['environment']
        )
        
        if data.get('start_time'):
            context.start_time = datetime.fromisoformat(data['start_time'])
        if data.get('end_time'):
            context.end_time = datetime.fromisoformat(data['end_time'])
        
        context.step_results = data.get('step_results', [])
        context.errors = data.get('errors', [])
        
        return context