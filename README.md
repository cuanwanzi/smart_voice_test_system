smart_voice_test_system/
│
├── config/                           # 配置层
│   ├── __init__.py
│   ├── settings.py                    # 全局配置（数据库连接、服务地址、超时设置）
│   ├── logging_config.py               # 日志配置（级别、格式、轮转策略）
│   └── model_config.yaml               # 模型配置（ASR/TTS模型参数、阈值设置）
│
├── core/                              # 核心控制层 - 控制器与规则/模型集成
│   ├── __init__.py
│   ├── deepseek_ai/                   # DeepSeek AI 集成（轻量AI模型与客户端封装）
│   │   ├── deepseek_ai_model.py       # DeepSeek AI 封装（预测、验证、语义等）
│   │   └── deepseek_client.py         # DeepSeek API 客户端
│   │
│   ├── model/                         # AI/模型相关封装
│   │   ├── context_manager.py         # 执行上下文管理
│   │   ├── light_ai_model.py          # 轻量AI模型适配（内部/本地替代）
│   │   └── models.py                  # 数据模型定义（TestCase 等）
│   │
│   ├── rule_engine.py                 # 规则引擎（Excel/SQLite 缓存、规则匹配）
│   ├── enhanced/                      # 增强版规则学习与人工审核
│   │   ├── enhanced_rule_engine.py    # 规则学习引擎、候选规则、审核流程
│   │   └── enhanced_test_controller.py# 基于规则学习的增强控制器（人工审核集成）
│   │
│   ├── test_controller.py             # 测试主控制器（Hybrid 混合控制器）
│   │   ├── RuleEngine                  # 规则引擎
│   │   ├── LightAIModel                # 轻量AI模型
│   │   ├── DecisionRouter              # 决策路由
│   │   └── ContextManager              # 上下文管理
│   │
│   ├── test_manager.py                  # 测试管理器（确定性执行层）
│   │   ├── StateMachine                 # 状态机
│   │   ├── ExecutionRuleEngine          # 执行规则引擎
│   │   ├── AssertionLibrary             # 断言库
│   │   └── ScriptExecutor               # 脚本执行器
│   │
│   └── result_analyzer.py             # 结果分析器（增强分析层）
│       ├── PatternRecognizer             # 模式识别
│       ├── AnomalyDetector               # 异常检测
│       ├── RootCauseAnalyzer             # 根因分析
│       └── PredictiveAnalyzer            # 预测分析
│
├── modules/                            # 模块层 - 功能模块与适配器
│   ├── __init__.py
│   │
│   ├── test_generation/                # 测试生成模块（智能用例生成）
│   │   ├── __init__.py
│   │   ├── generator.py                  # 测试用例生成器（规划智能体）
│   │   ├── prompt_engineer.py            # 提示词工程器
│   │   ├── model_manager.py              # 大模型管理器（推理智能体）
│   │   ├── local_model_loader.py         # 本地模型加载器
│   │   ├── case_parser.py                # 用例解析器
│   │   ├── case_validator.py             # 用例验证器
│   │   └── templates/                     # 模板库
│   │       ├── base_templates.yaml        # 基础模板
│   │       └── domain_templates.yaml      # 领域模板
│   │
│   ├── speech/                         # 语音模块（ASR/TTS/质量评估）
│   │   ├── __init__.py
│   │   ├── speech_controller.py          # 语音控制器（统一接口）
│   │   ├── asr/                          # ASR适配器
│   │   │   ├── __init__.py
│   │   │   ├── base_asr.py                # ASR基类
│   │   │   ├── aliyun_asr.py              # 阿里云ASR适配器
│   │   │   ├── local_asr.py               # 本地ASR适配器
│   │   │   └── audio_processor.py         # 音频处理器
│   │   ├── tts/                          # TTS适配器
│   │   │   ├── __init__.py
│   │   │   ├── base_tts.py                # TTS基类
│   │   │   ├── aliyun_tts.py              # 阿里云TTS适配器
│   │   │   ├── local_tts.py               # 本地TTS适配器
│   │   │   └── text_processor.py          # 文本处理器
│   │   └── quality/                       # 语音质量评估
│   │       ├── __init__.py
│   │       ├── speech_quality.py          # 语音质量评估器
│   │       └── metrics.py                 # 评估指标
│   │
│   ├── vehicle/                        # 车辆模块 - 硬件接口层
│   │   ├── __init__.py
│   │   ├── vehicle_controller.py          # 车辆控制器（统一接口）
│   │   ├── protocols/                      # 通讯协议适配器
│   │   │   ├── __init__.py
│   │   │   ├── adb_protocol.py             # ADB协议适配器
│   │   │   ├── canoe_protocol.py           # CANoe协议适配器
│   │   │   ├── uds_protocol.py             # UDS诊断适配器
│   │   │   └── doip_protocol.py            # DoIP通讯适配器
│   │   ├── commands/                       # 命令执行层
│   │   │   ├── __init__.py
│   │   │   ├── command_parser.py           # 命令解析器
│   │   │   ├── command_executor.py         # 命令执行器
│   │   │   └── command_queue.py            # 命令队列
│   │   ├── data/                           # 数据采集层
│   │   │   ├── __init__.py
│   │   │   ├── signal_collector.py         # 信号采集器（监控代理）
│   │   │   ├── status_monitor.py           # 状态监控器
│   │   │   ├── diagnostic.py                # 故障诊断器
│   │   │   └── logger.py                    # 日志记录器
│   │   └── security/                        # 安全层
│   │       ├── __init__.py
│   │       ├── access_control.py            # 访问控制器
│   │       ├── command_validator.py         # 命令验证器
│   │       ├── exception_handler.py         # 异常处理器
│   │       └── security_policy.py           # 安全策略
│   │
│   └── common/                              # 公共模块
│       ├── __init__.py
│       ├── utils.py                          # 通用工具函数
│       ├── exceptions.py                     # 自定义异常类
│       └── constants.py                      # 常量定义
│
├── data/                                # 数据存储层
│   ├── test_cases/                           # 测试用例存储
│   │   ├── voice_test/                        # 语音测试用例
│   │   ├── function_test/                     # 功能测试用例
│   │   └── stress_test/                       # 压力测试用例
│   ├── audio_files/                           # 音频文件
│   │   ├── input/                              # 输入音频
│   │   ├── output/                             # 输出音频
│   │   └── reference/                          # 参考音频
│   ├── logs/                                   # 日志文件
│   │   ├── execution/                          # 执行日志
│   │   ├── debug/                              # 调试日志
│   │   └── error/                              # 错误日志
│   ├── reports/                                # 测试报告
│   │   ├── html/                               # HTML报告
│   │   ├── json/                               # JSON报告
│   │   └── pdf/                                # PDF报告
│   └── models/                                 # 本地模型文件
│       ├── asr_models/                         # ASR模型
│       ├── tts_models/                         # TTS模型
│       └── nlp_models/                         # NLP模型
│
├── tests/                               # 测试层
│   ├── __init__.py
│   ├── test_generation/                        # 生成模块测试
│   │   ├── test_generator.py
│   │   └── test_model_manager.py
│   ├── test_speech/                            # 语音模块测试
│   │   ├── test_asr.py
│   │   └── test_tts.py
│   ├── test_vehicle/                           # 车辆模块测试
│   │   ├── test_adb_protocol.py
│   │   └── test_canoe_protocol.py
│   └── integration/                            # 集成测试
│       ├── test_voice_control.py
│       └── test_end_to_end.py
│
├── scripts/                             # 脚本层
│   ├── start_test.py                           # 启动测试脚本
│   │   ├── 单用例执行
│   │   ├── 批量执行
│   │   └── 定时执行
│   ├── train_model.py                          # 模型训练脚本
│   │   ├── ASR模型训练
│   │   ├── TTS模型训练
│   │   └── 轻量AI模型训练
│   └── analyze_results.py                      # 结果分析脚本
│       ├── 统计分析
│       ├── 趋势分析
│       └── 报告生成
│
├── docs/                                # 文档层
│   ├── api_reference.md                        # API参考文档
│   │   ├── 核心API
│   │   ├── 模块API
│   │   └── 工具API
│   └── user_guide.md                           # 用户指南
│       ├── 快速开始
│       ├── 配置说明
│       └── 最佳实践
│
├── requirements.txt                       # 依赖管理
│   ├── 核心依赖
│   ├── AI/ML依赖
│   ├── 硬件驱动依赖
│   └── 开发测试依赖
│
├── setup.py                              # 安装配置
├── run.py                                # 启动入口（示例：GUI/服务启动）
└── README.md                             # 项目说明（本文件）

运行与示例
 - 本仓库包含一个混合测试控制器（`core/test_controller.py`）和一个增强版学习控制器（`core/enhanced/enhanced_test_controller.py`）。
 - 若要本地运行 GUI 或演示程序，请使用项目根目录下的 `run.py`（根据实际环境调整 Python 路径）。
 - 常用命令示例：

```powershell
# 进入项目目录
cd E:\smart_voice_test_system

# 安装依赖
pip install -r requirements.txt

# 运行演示/GUI（Windows）
python run.py

# 运行测试套件
pytest -q
```

测试说明
 - 单元测试位于 `tests/`，包含生成模块、语音模块、车辆协议和集成测试。
 - 建议添加针对 DeepSeek AI 的单元测试（`tests/test_deepseek_rule_generator.py`），通过模拟 `DeepSeekClient` 响应验证 `DeepSeekAIModel` 与路由决策行为。

目录与职责速览
 - `core/`：系统核心，负责控制流、规则引擎与 AI 集成。
 - `core/enhanced/`：规则学习与人工审核，包含候选规则与审核流程。
 - `modules/`：功能模块（语音、车辆、测试生成等），提供可替换适配器。
 - `data/`：测试用例、音频、模型与报告存储。
 - `tests/`：单元与集成测试，用于持续验证。

如果你希望我为 `tests/` 添加针对 DeepSeek 规则生成器的具体测试用例，我可以现在创建 `tests/test_deepseek_rule_generator.py` 并实现模拟客户端与断言。